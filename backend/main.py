"""Smart Canteen Web Application Backend (FastAPI + SQLite + ML API integration)."""

import base64
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
from typing import Dict, List, Optional
import urllib.request
import uuid

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from auth import create_access_token, get_current_user, require_manager, require_staff
from database import get_connection, hash_password, init_db, verify_password
from ml_client import (
    check_ml_health,
    predict_crowd_batch,
    predict_food_demand_batch,
    predict_wait_time,
)
from schemas import (
    CartItemInput,
    LoginRequest,
    PlaceOrderRequest,
    RazorpayOrderCreateRequest,
    RegisterRequest,
    UpdateMenuItemRequest,
    UpdateOrderStatusRequest,
    WaitEstimateRequest,
)

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Smart Canteen Web Application Backend",
    description="Handles authentication, menu, pre-ordering, simulated payments, pickup slots, order tracking, and ML API integration.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _current_canteen_hour_and_dow(order_hour: Optional[int], dow: Optional[int]):
    """Resolve hour (clamped to college canteen operating hours 8..16, i.e., 8 AM - 4 PM) and dataset dow (0=Sun..6=Sat)."""
    now = datetime.now()
    if order_hour is None:
        resolved_hour = max(8, min(16, now.hour))
    else:
        resolved_hour = order_hour
    if dow is None:
        # Python weekday(): Mon=0..Sun=6 -> Dataset dow: Sun=0, Mon=1..Sat=6
        resolved_dow = (now.weekday() + 1) % 7
    else:
        resolved_dow = dow
    return resolved_hour, resolved_dow


def _compute_order_features(conn, cart_items: List[CartItemInput], order_hour: Optional[int], dow: Optional[int]):
    """Fetch authoritative menu rows from SQLite and derive ML features + order total."""
    resolved_items = []
    total_amount = 0.0
    total_qty = 0
    max_prep_min = 1

    # Collapse duplicate menu_item_id entries cleanly
    qty_by_id: Dict[int, int] = {}
    for entry in cart_items:
        qty_by_id[entry.menu_item_id] = qty_by_id.get(entry.menu_item_id, 0) + entry.quantity

    placeholders = ",".join("?" for _ in qty_by_id)
    rows = conn.execute(
        f"SELECT id, item_name, category_slug, price, is_veg, prep_time, available FROM menu_items WHERE id IN ({placeholders})",
        list(qty_by_id.keys()),
    ).fetchall()
    row_map = {r["id"]: r for r in rows}

    for item_id, qty in qty_by_id.items():
        item = row_map.get(item_id)
        if item is None or item["available"] != 1:
            raise HTTPException(status_code=400, detail=f"Menu item id {item_id} is unavailable.")
        total_amount += float(item["price"]) * qty
        total_qty += qty
        max_prep_min = max(max_prep_min, int(item["prep_time"]))
        resolved_items.append({
            "menu_item_id": item["id"],
            "item_name": item["item_name"],
            "quantity": qty,
            "unit_price": float(item["price"]),
            "prep_time": int(item["prep_time"]),
        })

    orders_ahead = conn.execute(
        "SELECT COUNT(*) FROM orders WHERE status IN ('Placed', 'Preparing')"
    ).fetchone()[0]

    hour, dataset_dow = _current_canteen_hour_and_dow(order_hour, dow)
    ml_payload = {
        "orders_ahead": int(orders_ahead),
        "items_count": len(resolved_items),
        "total_qty": int(total_qty),
        "max_prep_min": int(max_prep_min),
        "hour": int(hour),
        "dow": int(dataset_dow),
    }
    return resolved_items, round(total_amount, 2), ml_payload


def _generate_pickup_slots(predicted_wait_minutes: float) -> List[str]:
    """Generate practical pickup time windows starting after predicted ready time."""
    now = datetime.now()
    earliest_min = max(5, int(math.ceil(predicted_wait_minutes / 5.0) * 5))
    slots = []
    for offset in (earliest_min, earliest_min + 10, earliest_min + 20, earliest_min + 30):
        start_dt = now + timedelta(minutes=offset)
        end_dt = start_dt + timedelta(minutes=10)
        slots.append(f"{start_dt.strftime('%I:%M %p')} - {end_dt.strftime('%I:%M %p')}")
    return slots


def _serialize_orders(conn, order_rows) -> List[Dict]:
    if not order_rows:
        return []
    order_ids = [r["id"] for r in order_rows]
    placeholders = ",".join("?" for _ in order_ids)
    item_rows = conn.execute(
        f"SELECT order_id, menu_item_id, item_name, quantity, unit_price, prep_time FROM order_items WHERE order_id IN ({placeholders})",
        order_ids,
    ).fetchall()
    items_by_order: Dict[int, List[Dict]] = {oid: [] for oid in order_ids}
    for ir in item_rows:
        items_by_order[ir["order_id"]].append(dict(ir))

    result = []
    for r in order_rows:
        d = dict(r)
        d["items"] = items_by_order.get(r["id"], [])
        result.append(d)
    return result


@app.get("/api/health")
def api_health():
    """Verify database readiness and ML API connectivity."""
    conn = get_connection()
    try:
        menu_count = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
        active_queue = conn.execute("SELECT COUNT(*) FROM orders WHERE status IN ('Placed', 'Preparing')").fetchone()[0]
    finally:
        conn.close()

    ml_status = {"status": "unavailable"}
    try:
        ml_status = check_ml_health()
    except HTTPException as exc:
        ml_status = {"status": "unavailable", "detail": exc.detail}

    return {
        "status": "ok",
        "menu_items_count": menu_count,
        "active_queue_orders": active_queue,
        "ml_service": ml_status,
    }


@app.post("/api/auth/register")
def register_user(payload: RegisterRequest):
    login_key = payload.email.lower().strip()
    contact_val = payload.campus_id.strip()
    if "@" not in login_key:
        raise HTTPException(status_code=422, detail="Please enter a valid email ID.")
    if payload.role in ("staff", "manager") and not (contact_val.isdigit() and len(contact_val) == 10):
        raise HTTPException(status_code=422, detail="Staff and Manager must enter a valid 10-digit phone number.")

    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (login_key,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        cur = conn.execute(
            "INSERT INTO users (full_name, email, campus_id, role, password_hash) VALUES (?, ?, ?, ?, ?)",
            (
                payload.full_name.strip(),
                login_key,
                payload.campus_id.strip().upper() if payload.role == "student" else payload.campus_id.strip(),
                payload.role,
                hash_password(payload.password),
            ),
        )
        conn.commit()
        user_id = cur.lastrowid
        token = create_access_token(user_id, login_key, payload.role, payload.full_name.strip())
        return {
            "access_token": token,
            "user": {
                "id": user_id,
                "full_name": payload.full_name.strip(),
                "email": login_key,
                "campus_id": payload.campus_id.strip().upper() if payload.role == "student" else payload.campus_id.strip(),
                "role": payload.role,
            },
        }
    finally:
        conn.close()


@app.post("/api/auth/login")
def login_user(payload: LoginRequest):
    login_key = payload.email.lower().strip()
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, full_name, email, campus_id, role, password_hash FROM users WHERE LOWER(email) = ? OR LOWER(campus_id) = ?",
            (login_key, login_key),
        ).fetchone()
        if row is None or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials.")
        if payload.role is not None and row["role"] != payload.role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This account belongs to '{row['role']}', not '{payload.role}'.",
            )
        token = create_access_token(row["id"], row["email"], row["role"], row["full_name"])
        return {
            "access_token": token,
            "user": {
                "id": row["id"],
                "full_name": row["full_name"],
                "email": row["email"],
                "campus_id": row["campus_id"],
                "role": row["role"],
            },
        }
    finally:
        conn.close()


@app.get("/api/auth/me")
def get_me(user: Dict = Depends(get_current_user)):
    return {"user": user}


@app.get("/api/menu")
def get_menu(category: Optional[str] = Query(default=None)):
    conn = get_connection()
    try:
        if category and category != "all":
            rows = conn.execute(
                "SELECT id, item_name, category_slug, price, is_veg, prep_time, available FROM menu_items WHERE available = 1 AND category_slug = ? ORDER BY item_name",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, item_name, category_slug, price, is_veg, prep_time, available FROM menu_items WHERE available = 1 ORDER BY category_slug, item_name"
            ).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/orders/estimate-wait")
def estimate_wait(payload: WaitEstimateRequest, user: Dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        _, total_amount, ml_payload = _compute_order_features(conn, payload.items, payload.order_hour, payload.dow)
    finally:
        conn.close()

    ml_result = predict_wait_time(ml_payload)
    slots = _generate_pickup_slots(ml_result["predicted_wait_minutes"])
    return {
        "total_amount": total_amount,
        "ml_input": ml_payload,
        "predicted_wait_minutes": ml_result["predicted_wait_minutes"],
        "queue_level": ml_result["queue_level"],
        "model_used": ml_result["model_used"],
        "suggested_pickup_slots": slots,
    }


RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "").strip()


@app.get("/api/payments/config")
def payment_config():
    """Indicate whether live Razorpay gateway keys are configured or sandbox checkout is active."""
    enabled = bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)
    return {
        "gateway": "razorpay" if enabled else "sandbox",
        "razorpay_enabled": enabled,
        "razorpay_key_id": RAZORPAY_KEY_ID if enabled else None,
    }


@app.post("/api/payments/razorpay/create-order")
def create_razorpay_order(payload: RazorpayOrderCreateRequest, user: Dict = Depends(get_current_user)):
    """Create a real Razorpay order when RAZORPAY_KEY_ID & RAZORPAY_KEY_SECRET are configured."""
    if not (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET):
        raise HTTPException(status_code=400, detail="Razorpay keys are not configured on server.")

    conn = get_connection()
    try:
        _, total_amount, _ = _compute_order_features(conn, payload.items, payload.order_hour, payload.dow)
    finally:
        conn.close()

    amount_paise = int(round(total_amount * 100))
    auth_raw = base64.b64encode(f"{RAZORPAY_KEY_ID}:{RAZORPAY_KEY_SECRET}".encode("utf-8")).decode("utf-8")
    req_body = json.dumps({
        "amount": amount_paise,
        "currency": "INR",
        "receipt": f"sc_{uuid.uuid4().hex[:10]}",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.razorpay.com/v1/orders",
        data=req_body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Basic {auth_raw}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            rzp_order = json.loads(resp.read().decode("utf-8"))
        return {
            "razorpay_order_id": rzp_order["id"],
            "amount": amount_paise,
            "currency": "INR",
            "key_id": RAZORPAY_KEY_ID,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Razorpay order creation failed: {exc}") from exc


@app.post("/api/orders", status_code=201)
def place_order(payload: PlaceOrderRequest, user: Dict = Depends(get_current_user)):
    if payload.upi_id is not None and "@" not in payload.upi_id:
        raise HTTPException(status_code=422, detail="Please enter a valid UPI ID (e.g., name@okicici).")

    conn = get_connection()
    try:
        resolved_items, total_amount, ml_payload = _compute_order_features(
            conn, payload.items, payload.order_hour, payload.dow
        )
        ml_result = predict_wait_time(ml_payload)

        # Verify Razorpay signature if gateway payment IDs are provided
        if payload.razorpay_payment_id or payload.razorpay_order_id or payload.razorpay_signature:
            if not (RAZORPAY_KEY_SECRET and payload.razorpay_order_id and payload.razorpay_payment_id and payload.razorpay_signature):
                raise HTTPException(status_code=400, detail="Incomplete Razorpay payment verification fields.")
            msg = f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}".encode("utf-8")
            expected = hmac.new(RAZORPAY_KEY_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, payload.razorpay_signature):
                raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")
            pay_status = "Paid (Razorpay)"
            pay_ref = payload.razorpay_payment_id
        else:
            pay_status = "Paid"
            pay_ref = (payload.payment_reference or "").strip() or f"TXN{datetime.now().strftime('%y%m%d')}{uuid.uuid4().hex[:6].upper()}"
            if payload.upi_id:
                pay_ref = f"{payload.upi_id.strip()} • {pay_ref}"

        next_num = conn.execute("SELECT COALESCE(MAX(id), 0) + 1001 FROM orders").fetchone()[0]
        token_number = f"SC-{next_num}"

        cur = conn.execute(
            """
            INSERT INTO orders (
                token_number, user_id, status, total_amount,
                payment_method, payment_status, payment_reference, pickup_slot,
                predicted_wait_minutes, orders_ahead_at_order, ml_model_used
            ) VALUES (?, ?, 'Placed', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                token_number,
                user["sub"],
                total_amount,
                payload.payment_method,
                pay_status,
                pay_ref,
                payload.pickup_slot,
                ml_result["predicted_wait_minutes"],
                ml_payload["orders_ahead"],
                ml_result["model_used"],
            ),
        )
        order_id = cur.lastrowid

        conn.executemany(
            "INSERT INTO order_items (order_id, menu_item_id, item_name, quantity, unit_price, prep_time) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (order_id, it["menu_item_id"], it["item_name"], it["quantity"], it["unit_price"], it["prep_time"])
                for it in resolved_items
            ],
        )
        conn.commit()

        created = conn.execute(
            """
            SELECT o.*, u.full_name AS customer_name, u.campus_id
            FROM orders o JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (order_id,),
        ).fetchall()
        return {"order": _serialize_orders(conn, created)[0]}
    finally:
        conn.close()


@app.get("/api/orders/my")
def my_orders(user: Dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT o.*, u.full_name AS customer_name, u.campus_id
            FROM orders o JOIN users u ON u.id = o.user_id
            WHERE o.user_id = ?
            ORDER BY o.id DESC
            """,
            (user["sub"],),
        ).fetchall()
        return {"orders": _serialize_orders(conn, rows)}
    finally:
        conn.close()


@app.get("/api/staff/orders")
def staff_orders(staff: Dict = Depends(require_staff)):
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT o.*, u.full_name AS customer_name, u.campus_id, u.role AS customer_role
            FROM orders o JOIN users u ON u.id = o.user_id
            ORDER BY
                CASE o.status
                    WHEN 'Placed' THEN 1
                    WHEN 'Preparing' THEN 2
                    WHEN 'Ready for Pickup' THEN 3
                    WHEN 'Collected' THEN 4
                    ELSE 5
                END,
                o.id DESC
            """
        ).fetchall()
        return {"orders": _serialize_orders(conn, rows)}
    finally:
        conn.close()


@app.patch("/api/staff/orders/{order_id}/status")
def update_order_status(order_id: int, payload: UpdateOrderStatusRequest, staff: Dict = Depends(require_staff)):
    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM orders WHERE id = ?", (order_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (payload.status, order_id))
        conn.commit()
        updated = conn.execute(
            """
            SELECT o.*, u.full_name AS customer_name, u.campus_id, u.role AS customer_role
            FROM orders o JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (order_id,),
        ).fetchall()
        return {"order": _serialize_orders(conn, updated)[0]}
    finally:
        conn.close()


@app.get("/api/manager/insights")
def manager_ml_insights(
    dow: Optional[int] = Query(default=None, ge=0, le=6),
    month: Optional[int] = Query(default=None, ge=1, le=12),
    is_holiday: int = Query(default=0, ge=0, le=1),
    is_exam: int = Query(default=0, ge=0, le=1),
    rain: int = Query(default=0, ge=0, le=1),
    temp_c: float = Query(default=26.0, ge=-10.0, le=60.0),
    manager: Dict = Depends(require_manager),
):
    """Aggregate live ML Crowd + Food Demand predictions from ml_api alongside live SQLite queue metrics."""
    now = datetime.now()
    resolved_dow = (now.weekday() + 1) % 7 if dow is None else dow
    resolved_month = now.month if month is None else month
    is_weekend = 1 if resolved_dow in (0, 6) else 0

    conn = get_connection()
    try:
        menu_rows = conn.execute(
            "SELECT id, item_name, category_slug, price, is_veg, prep_time FROM menu_items WHERE available = 1 ORDER BY item_name"
        ).fetchall()
        active_queue = conn.execute("SELECT COUNT(*) FROM orders WHERE status IN ('Placed', 'Preparing')").fetchone()[0]
        ready_orders = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'Ready for Pickup'").fetchone()[0]
        total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    finally:
        conn.close()

    # 1. Hourly Crowd Forecast across college canteen hours 8..16 (8 AM - 4 PM) via ML API batch endpoint
    crowd_requests = [
        {
            "hour": hr,
            "dow": resolved_dow,
            "is_weekend": is_weekend,
            "is_holiday": is_holiday,
            "is_exam": is_exam,
            "rain": rain,
            "month": resolved_month,
        }
        for hr in range(8, 17)
    ]
    hourly_crowd = predict_crowd_batch(crowd_requests)["predictions"]
    peak_entry = max(hourly_crowd, key=lambda x: x["predicted_orders"])

    # 2. Daily Food Demand Forecast across all 36 menu items via ML API batch endpoint
    demand_requests = [
        {
            "item_name": item["item_name"],
            "category_slug": item["category_slug"],
            "dow": resolved_dow,
            "price": float(item["price"]),
            "is_veg": int(item["is_veg"]),
            "prep_time": int(item["prep_time"]),
            "is_holiday": is_holiday,
            "is_exam": is_exam,
            "rain": rain,
            "temp_c": temp_c,
            "month": resolved_month,
        }
        for item in menu_rows
    ]
    demand_preds = predict_food_demand_batch(demand_requests)["predictions"]

    food_demand = [
        {
            "item_name": item["item_name"],
            "category_slug": item["category_slug"],
            "price": item["price"],
            "is_veg": item["is_veg"],
            "prep_time": item["prep_time"],
            "predicted_quantity": res["predicted_quantity"],
            "model_used": res["model_used"],
        }
        for item, res in zip(menu_rows, demand_preds)
    ]

    food_demand.sort(key=lambda x: x["predicted_quantity"], reverse=True)

    # 3. Current estimated wait for a typical 2-item order right now (within 8 AM - 4 PM)
    current_hour = max(8, min(16, now.hour))
    current_wait = predict_wait_time({
        "orders_ahead": int(active_queue),
        "items_count": 2,
        "total_qty": 3,
        "max_prep_min": 5,
        "hour": current_hour,
        "dow": resolved_dow,
    })

    return {
        "context": {
            "dow": resolved_dow,
            "is_weekend": is_weekend,
            "month": resolved_month,
            "is_holiday": is_holiday,
            "is_exam": is_exam,
            "rain": rain,
            "temp_c": temp_c,
        },
        "live_queue_stats": {
            "active_queue_orders": active_queue,
            "ready_for_pickup": ready_orders,
            "total_orders_recorded": total_orders,
        },
        "current_typical_wait": current_wait,
        "peak_hour": peak_entry,
        "hourly_crowd": hourly_crowd,
        "food_demand": food_demand,
    }


@app.get("/api/manager/orders")
def manager_orders_overview(manager: Dict = Depends(require_manager)):
    """Read-only order summary for Manager oversight."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT o.*, u.full_name AS customer_name, u.campus_id, u.role AS customer_role
            FROM orders o JOIN users u ON u.id = o.user_id
            ORDER BY o.id DESC
            """
        ).fetchall()
        total_revenue = conn.execute(
            "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE status != 'Cancelled'"
        ).fetchone()[0]
        return {
            "total_revenue": round(float(total_revenue), 2),
            "orders": _serialize_orders(conn, rows),
        }
    finally:
        conn.close()


@app.get("/api/manager/menu")
def manager_get_menu(manager: Dict = Depends(require_manager)):
    """Return all menu items (including out-of-stock) for Manager administration."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, item_name, category_slug, price, is_veg, prep_time, available FROM menu_items ORDER BY category_slug, item_name"
        ).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.patch("/api/manager/menu/{item_id}")
def manager_update_menu_item(item_id: int, payload: UpdateMenuItemRequest, manager: Dict = Depends(require_manager)):
    """Allow Manager to update menu item availability, price, or prep time."""
    conn = get_connection()
    try:
        existing = conn.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Menu item not found.")
        new_available = payload.available if payload.available is not None else existing["available"]
        new_price = payload.price if payload.price is not None else existing["price"]
        new_prep = payload.prep_time if payload.prep_time is not None else existing["prep_time"]
        conn.execute(
            "UPDATE menu_items SET available = ?, price = ?, prep_time = ? WHERE id = ?",
            (new_available, new_price, new_prep, item_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT id, item_name, category_slug, price, is_veg, prep_time, available FROM menu_items WHERE id = ?",
            (item_id,),
        ).fetchone()
        return {"item": dict(updated)}
    finally:
        conn.close()


# Serve frontend assets cleanly while keeping frontend/ logically separate
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(FRONTEND_DIR / "index.html")
