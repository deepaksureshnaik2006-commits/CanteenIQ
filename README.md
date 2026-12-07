# Smart Canteen Pre-Ordering and Queue Management System

## Project Description
The **Smart Canteen Pre-Ordering and Queue Management System** is a Machine Learning-powered web application designed to reduce long waiting queues and streamline food ordering in a college canteen (`8:00 AM – 4:00 PM`). It allows students to browse the `36`-item menu, pre-order meals before reaching the canteen, view real-time ML-predicted waiting times, choose convenient pickup time slots, complete UPI checkout with downloadable digital receipts, and track preparation status live.

### Role of Machine Learning
Each prediction task compares **Linear Regression**, **Decision Tree Regressor**, and **Random Forest Regressor** (with `RandomForestRegressor` achieving the best accuracy on all three tasks):
1. **Waiting-Time Prediction (Primary — `best_wait_time_model.pkl`):** Uses `RandomForestRegressor` (trained on `order_wait_times.csv`) to estimate order preparation time in minutes from live active orders ahead, item count, total quantity, longest prep time, hour, and weekday—helping students choose accurate pickup slots.
2. **Food Demand Prediction (`best_food_demand_model.pkl`):** Uses `RandomForestRegressor` (trained on `daily_item_sales.csv`) to forecast daily item quantities across all `36` dishes using calendar, price, and weather features—helping staff prepare the right amounts and reduce food waste or shortages.
3. **Crowd Prediction (`best_crowd_prediction_model.pkl`):** Uses `RandomForestRegressor` (trained on `hourly_orders.csv`) to forecast expected hourly order volume (`8:00 AM – 4:00 PM`)—identifying peak rush hours (such as `1:00 PM`) so managers can schedule staffing proactively.

## Key Features
- **Student:** `36`-item menu, live ML wait-time estimate, pickup slot selection, UPI payment with receipt download, and live order tracking.
- **Staff:** Live kitchen queue (`Placed → Preparing → Ready for Pickup → Collected`) with payment status.
- **Manager:** ML hourly crowd & daily food demand forecasts, menu availability control, and order/revenue overview.

## ML Models (`RandomForestRegressor`)
- **Waiting-Time Prediction** (`order_wait_times.csv`): `MAE = 1.84 min`, `R² = 0.83`
- **Food Demand Prediction** (`daily_item_sales.csv`): `MAE = 4.51 units`, `R² = 0.86`
- **Crowd Prediction** (`hourly_orders.csv`): `MAE = 4.30 orders`, `R² = 0.90`

## Structure & Stack
**Stack:** Python, Scikit-learn, Pandas, Joblib, FastAPI, SQLite, HTML/CSS/JS

```text
├── frontend/   # Student, Staff & Manager UI
├── backend/    # FastAPI backend & SQLite DB (port 8000)
├── ml/         # Saved Random Forest models (.pkl)
└── ml_api/     # FastAPI ML prediction service (port 8001)
```

## Run Locally

**Terminal 1 – ML API:**
```powershell
cd ml_api
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8001
```

**Terminal 2 – Web App:**
```powershell
cd backend
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

Open **`http://127.0.0.1:8000`**.

> *Models are trained on simulator-generated CampusBite datasets (`Chicken Biryani` excluded); checkout uses local UPI test mode unless Razorpay env keys are configured.*
