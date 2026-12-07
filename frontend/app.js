const API_BASE = "";

const state = {
  token: localStorage.getItem("canteen_token") || null,
  user: JSON.parse(localStorage.getItem("canteen_user") || "null"),
  menu: [],
  activeCategory: "all",
  searchQuery: "",
  cart: {}, // { menu_item_id: quantity }
  lastEstimate: null,
};

function showToast(msg, duration = 3200) {
  const el = document.getElementById("globalToast") || document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), duration);
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

async function checkHealth() {
  try {
    const data = await apiFetch("/api/health");
    if (!data.ml_service || data.ml_service.status !== "ok") {
      showToast("Wait-time prediction service is currently offline.");
    }
  } catch {
    showToast("Unable to connect to canteen server.");
  }
}

function setSession(token, user) {
  state.token = token;
  state.user = user;
  if (token && user) {
    localStorage.setItem("canteen_token", token);
    localStorage.setItem("canteen_user", JSON.stringify(user));
  } else {
    localStorage.removeItem("canteen_token");
    localStorage.removeItem("canteen_user");
    state.cart = {};
    state.lastEstimate = null;
  }
  renderApp();
}

function openAuthModal(tab = "login") {
  const modal = document.getElementById("authModal");
  modal.classList.remove("hidden");
  if (tab === "register") {
    document.getElementById("tabRegister").click();
  } else {
    document.getElementById("tabLogin").click();
  }
}

function closeAuthModal() {
  document.getElementById("authModal").classList.add("hidden");
}

function renderApp() {
  const authSec = document.getElementById("authSection");
  const portalShell = document.getElementById("portalShell");
  const landingNav = document.getElementById("landingNav");
  const guestActions = document.getElementById("guestActions");
  const studentSec = document.getElementById("studentSection");
  const staffSec = document.getElementById("staffSection");
  const managerSec = document.getElementById("managerSection");
  const userControls = document.getElementById("userControls");
  const userBadge = document.getElementById("userBadge");

  if (!state.token || !state.user) {
    authSec.classList.remove("hidden");
    portalShell.classList.add("hidden");
    landingNav.classList.remove("hidden");
    guestActions.classList.remove("hidden");
    studentSec.classList.add("hidden");
    staffSec.classList.add("hidden");
    managerSec.classList.add("hidden");
    userControls.classList.add("hidden");
    return;
  }

  closeAuthModal();
  authSec.classList.add("hidden");
  portalShell.classList.remove("hidden");
  landingNav.classList.add("hidden");
  guestActions.classList.add("hidden");
  userControls.classList.remove("hidden");
  userBadge.textContent = `${state.user.full_name} (${state.user.role.toUpperCase()})`;

  if (state.user.role === "staff") {
    studentSec.classList.add("hidden");
    managerSec.classList.add("hidden");
    staffSec.classList.remove("hidden");
    loadStaffOrders();
  } else if (state.user.role === "manager") {
    studentSec.classList.add("hidden");
    staffSec.classList.add("hidden");
    managerSec.classList.remove("hidden");
    loadManagerInsights();
  } else {
    staffSec.classList.add("hidden");
    managerSec.classList.add("hidden");
    studentSec.classList.remove("hidden");
    loadMenu();
    renderCart();
  }
}

// ---- MODAL & AUTH EVENTS ----
document.getElementById("openSignInBtn").onclick = () => openAuthModal("login");
document.getElementById("openGetStartedBtn").onclick = () => openAuthModal("register");
document.getElementById("heroGetStartedBtn").onclick = () => openAuthModal("login");
document.getElementById("closeModalBtn").onclick = closeAuthModal;
document.getElementById("authModal").addEventListener("click", (e) => {
  if (e.target.id === "authModal") closeAuthModal();
});
document.getElementById("tabLogin").onclick = () => {
  document.getElementById("tabLogin").classList.add("active");
  document.getElementById("tabRegister").classList.remove("active");
  document.getElementById("loginForm").classList.remove("hidden");
  document.getElementById("registerForm").classList.add("hidden");
};

document.getElementById("tabRegister").onclick = () => {
  document.getElementById("tabRegister").classList.add("active");
  document.getElementById("tabLogin").classList.remove("active");
  document.getElementById("registerForm").classList.remove("hidden");
  document.getElementById("loginForm").classList.add("hidden");
};

let activeLoginRole = "student";

function applyLoginRoleUI(role) {
  activeLoginRole = role;
  document.querySelectorAll("#loginRoleSwitch .role-btn").forEach((b) =>
    b.classList.toggle("active", b.dataset.role === role)
  );
  const lbl = document.getElementById("loginIdLabel");
  const inp = document.getElementById("loginEmail");
  inp.value = "";
  if (role === "student") {
    lbl.textContent = "College Email ID";
    inp.type = "email";
    inp.placeholder = "Enter college mail ID";
  } else if (role === "staff") {
    lbl.textContent = "Email ID";
    inp.type = "email";
    inp.placeholder = "Enter staff email ID";
  } else {
    lbl.textContent = "Email ID";
    inp.type = "email";
    inp.placeholder = "Enter manager email ID";
  }
}

function applyRegisterRoleUI(role) {
  document.getElementById("regRole").value = role;
  document.querySelectorAll("#regRoleSwitch .role-btn").forEach((b) =>
    b.classList.toggle("active", b.dataset.role === role)
  );
  const idLbl = document.getElementById("regIdLabel");
  const idInp = document.getElementById("regEmail");
  const codeLbl = document.getElementById("regCampusIdLabel");
  const codeInp = document.getElementById("regCampusId");
  idInp.value = "";
  codeInp.value = "";

  if (role === "student") {
    idLbl.textContent = "College Email ID";
    idInp.type = "email";
    idInp.placeholder = "Enter college mail ID";
    codeLbl.textContent = "USN";
    codeInp.type = "text";
    codeInp.removeAttribute("pattern");
    codeInp.removeAttribute("maxlength");
    codeInp.placeholder = "Enter your USN (e.g., 1RV22CS042)";
  } else if (role === "staff") {
    idLbl.textContent = "Email ID";
    idInp.type = "email";
    idInp.placeholder = "Enter staff email ID";
    codeLbl.textContent = "Phone Number";
    codeInp.type = "tel";
    codeInp.setAttribute("pattern", "[0-9]{10}");
    codeInp.setAttribute("maxlength", "10");
    codeInp.placeholder = "Enter 10-digit phone number";
  } else {
    idLbl.textContent = "Email ID";
    idInp.type = "email";
    idInp.placeholder = "Enter manager email ID";
    codeLbl.textContent = "Phone Number";
    codeInp.type = "tel";
    codeInp.setAttribute("pattern", "[0-9]{10}");
    codeInp.setAttribute("maxlength", "10");
    codeInp.placeholder = "Enter 10-digit phone number";
  }
}

document.querySelectorAll("#loginRoleSwitch .role-btn").forEach((btn) => {
  btn.addEventListener("click", () => applyLoginRoleUI(btn.dataset.role));
});
document.querySelectorAll("#regRoleSwitch .role-btn").forEach((btn) => {
  btn.addEventListener("click", () => applyRegisterRoleUI(btn.dataset.role));
});

// Show / hide password eye toggle
document.querySelectorAll(".eye-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const input = document.getElementById(btn.dataset.target);
    const openIcon = btn.querySelector(".eye-open");
    const closedIcon = btn.querySelector(".eye-closed");
    if (!input) return;
    const isHidden = input.type === "password";
    input.type = isHidden ? "text" : "password";
    openIcon.classList.toggle("hidden", isHidden);
    closedIcon.classList.toggle("hidden", !isHidden);
  });
});

document.getElementById("loginForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("loginEmail").value,
        password: document.getElementById("loginPassword").value,
        role: activeLoginRole,
      }),
    });
    setSession(data.access_token, data.user);
    showToast(`Welcome back, ${data.user.full_name}!`);
  } catch (err) {
    showToast(err.message);
  }
};

document.getElementById("registerForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: document.getElementById("regName").value,
        email: document.getElementById("regEmail").value,
        campus_id: document.getElementById("regCampusId").value,
        role: document.getElementById("regRole").value,
        password: document.getElementById("regPassword").value,
      }),
    });
    setSession(data.access_token, data.user);
    showToast("Account created successfully!");
  } catch (err) {
    showToast(err.message);
  }
};

document.getElementById("logoutBtn").onclick = () => {
  setSession(null, null);
  showToast("Logged out.");
};

// ---- STUDENT PORTAL ----
document.getElementById("navMenuTab").onclick = () => {
  document.getElementById("navMenuTab").classList.add("active");
  document.getElementById("navMyOrdersTab").classList.remove("active");
  document.getElementById("studentOrderView").classList.remove("hidden");
  document.getElementById("studentTrackingView").classList.add("hidden");
};

document.getElementById("navMyOrdersTab").onclick = () => {
  document.getElementById("navMyOrdersTab").classList.add("active");
  document.getElementById("navMenuTab").classList.remove("active");
  document.getElementById("studentOrderView").classList.add("hidden");
  document.getElementById("studentTrackingView").classList.remove("hidden");
  loadMyOrders();
};

async function loadMenu() {
  try {
    const data = await apiFetch("/api/menu");
    state.menu = data.items;
    renderMenu();
  } catch (err) {
    showToast(err.message);
  }
}

function renderMenu() {
  const grid = document.getElementById("menuGrid");
  const filtered = state.menu.filter((item) => {
    const matchCat = state.activeCategory === "all" || item.category_slug === state.activeCategory;
    const matchQuery = item.item_name.toLowerCase().includes(state.searchQuery.toLowerCase());
    return matchCat && matchQuery;
  });

  if (filtered.length === 0) {
    grid.innerHTML = `<div class="card"><p class="muted">No matching menu items found.</p></div>`;
    return;
  }

  grid.innerHTML = filtered
    .map(
      (item) => `
      <div class="menu-card">
        <div>
          <div class="menu-meta">
            <span><span class="veg-dot ${item.is_veg ? "veg" : "nonveg"}"></span>${item.is_veg ? "Veg" : "Non-Veg"}</span>
            <span>${item.category_slug}</span>
          </div>
          <h4>${item.item_name}</h4>
          <span class="muted small">Prep: ~${item.prep_time} min</span>
        </div>
        <div class="menu-meta">
          <span class="price">₹${item.price}</span>
          <button class="btn btn-primary btn-sm" onclick="addToCart(${item.id})">+ Add</button>
        </div>
      </div>`
    )
    .join("");
}

document.getElementById("menuSearch").oninput = (e) => {
  state.searchQuery = e.target.value;
  renderMenu();
};

document.getElementById("categoryPills").onclick = (e) => {
  if (!e.target.classList.contains("cat-pill")) return;
  document.querySelectorAll(".cat-pill").forEach((b) => b.classList.remove("active"));
  e.target.classList.add("active");
  state.activeCategory = e.target.dataset.cat;
  renderMenu();
};

window.addToCart = (id) => {
  state.cart[id] = (state.cart[id] || 0) + 1;
  renderCart();
};

window.changeQty = (id, delta) => {
  const next = (state.cart[id] || 0) + delta;
  if (next <= 0) delete state.cart[id];
  else state.cart[id] = next;
  renderCart();
};

async function renderCart() {
  const container = document.getElementById("cartItems");
  const badge = document.getElementById("cartCountBadge");
  const mlBox = document.getElementById("mlEstimateBox");
  const checkoutBox = document.getElementById("checkoutControls");

  const entries = Object.entries(state.cart);
  const totalQty = entries.reduce((acc, [, q]) => acc + q, 0);
  badge.textContent = `${totalQty} item${totalQty === 1 ? "" : "s"}`;

  if (entries.length === 0) {
    container.innerHTML = `<p class="muted small">Add food items from the menu to get a live ML waiting-time prediction.</p>`;
    mlBox.classList.add("hidden");
    checkoutBox.classList.add("hidden");
    state.lastEstimate = null;
    return;
  }

  let total = 0;
  container.innerHTML = entries
    .map(([idStr, qty]) => {
      const item = state.menu.find((m) => m.id === Number(idStr));
      if (!item) return "";
      total += item.price * qty;
      return `
        <div class="cart-row">
          <div>
            <strong>${item.item_name}</strong>
            <div class="muted small">₹${item.price} × ${qty}</div>
          </div>
          <div class="qty-ctrl">
            <button type="button" onclick="changeQty(${item.id}, -1)">-</button>
            <span>${qty}</span>
            <button type="button" onclick="changeQty(${item.id}, 1)">+</button>
          </div>
        </div>`;
    })
    .join("");

  document.getElementById("cartTotal").textContent = `₹${total.toFixed(0)}`;
  mlBox.classList.remove("hidden");
  checkoutBox.classList.remove("hidden");

  await fetchWaitEstimate();
}

async function fetchWaitEstimate() {
  const items = Object.entries(state.cart).map(([menu_item_id, quantity]) => ({
    menu_item_id: Number(menu_item_id),
    quantity,
  }));
  if (items.length === 0) return;

  const waitEl = document.getElementById("mlWaitMinutes");
  const levelEl = document.getElementById("mlQueueLevel");
  const detEl = document.getElementById("mlWaitDetails");
  const slotSel = document.getElementById("pickupSlotSelect");

  waitEl.textContent = "...";
  try {
    const est = await apiFetch("/api/orders/estimate-wait", {
      method: "POST",
      body: JSON.stringify({ items }),
    });
    state.lastEstimate = est;
    waitEl.textContent = est.predicted_wait_minutes.toFixed(1);
    levelEl.textContent = `${est.queue_level} Queue`;
    levelEl.className = `pill ${
      est.queue_level === "Low" ? "pill-ok" : est.queue_level === "Moderate" ? "pill-warn" : "pill-danger"
    }`;
    detEl.textContent = `Orders ahead: ${est.ml_input.orders_ahead} | Max prep: ${est.ml_input.max_prep_min} min | Model: ${est.model_used}`;
    slotSel.innerHTML = est.suggested_pickup_slots
      .map((s) => `<option value="${s}">${s}</option>`)
      .join("");
  } catch (err) {
    waitEl.textContent = "N/A";
    levelEl.textContent = "ML Offline";
    levelEl.className = "pill pill-danger";
    detEl.textContent = err.message;
  }
}

let paymentGatewayConfig = { gateway: "sandbox", razorpay_enabled: false, razorpay_key_id: null };
let currentReceiptOrder = null;
let myOrdersCache = [];

async function loadPaymentConfig() {
  try {
    paymentGatewayConfig = await apiFetch("/api/payments/config");
  } catch {
    paymentGatewayConfig = { gateway: "sandbox", razorpay_enabled: false, razorpay_key_id: null };
  }
}

document.getElementById("closePayModalBtn").onclick = () => {
  document.getElementById("paymentModal").classList.add("hidden");
};
document.getElementById("paymentModal").addEventListener("click", (e) => {
  if (e.target.id === "paymentModal") {
    document.getElementById("paymentModal").classList.add("hidden");
  }
});

document.getElementById("closeReceiptModalBtn").onclick = () => {
  document.getElementById("receiptModal").classList.add("hidden");
};
document.getElementById("receiptModal").addEventListener("click", (e) => {
  if (e.target.id === "receiptModal") {
    document.getElementById("receiptModal").classList.add("hidden");
  }
});
document.getElementById("goToTrackingBtn").onclick = () => {
  document.getElementById("receiptModal").classList.add("hidden");
  document.getElementById("navMyOrdersTab").click();
};
document.getElementById("downloadReceiptBtn").onclick = () => {
  if (currentReceiptOrder) downloadReceiptImage(currentReceiptOrder);
};

function openReceiptModal(order) {
  currentReceiptOrder = order;
  const itemsHtml = order.items
    .map(
      (it) => `
      <div class="receipt-row">
        <span>${it.item_name} &times; ${it.quantity}</span>
        <strong>&#8377;${(it.unit_price * it.quantity).toFixed(0)}</strong>
      </div>`
    )
    .join("");

  document.getElementById("receiptPreview").innerHTML = `
    <div class="receipt-header">
      <h4>SMART CANTEEN RECEIPT</h4>
      <p>College Campus Pre-Ordering System</p>
    </div>
    <div class="receipt-meta">
      <div class="receipt-row"><span>Token Number</span><strong>${order.token_number}</strong></div>
      <div class="receipt-row"><span>Customer</span><span>${order.customer_name} (${order.campus_id})</span></div>
      <div class="receipt-row"><span>Date &amp; Time</span><span>${order.created_at}</span></div>
      <div class="receipt-row"><span>Pickup Slot</span><strong>${order.pickup_slot}</strong></div>
      <div class="receipt-row"><span>Est. Wait Time</span><span>${order.predicted_wait_minutes} min</span></div>
    </div>
    <div class="receipt-items">${itemsHtml}</div>
    <div class="receipt-row receipt-total">
      <span>Total Paid</span>
      <span>&#8377;${order.total_amount}</span>
    </div>
    <div class="receipt-meta" style="margin-top:8px;">
      <div class="receipt-row"><span>Payment Mode</span><span>${order.payment_method} (${order.payment_status})</span></div>
      <div class="receipt-row"><span>Transaction Ref</span><span>${order.payment_reference || "N/A"}</span></div>
    </div>
    <div class="receipt-foot">Show Token ${order.token_number} at Counter for Pickup</div>
  `;
  document.getElementById("receiptModal").classList.remove("hidden");
}

function downloadReceiptImage(order) {
  const rowHeight = 28;
  const height = 430 + order.items.length * rowHeight;
  const width = 640;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");

  // Background
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, width, height);

  // Header banner
  ctx.fillStyle = "#0b162c";
  ctx.fillRect(0, 0, width, 92);
  ctx.fillStyle = "#38bdf8";
  ctx.font = "bold 24px Segoe UI, Arial, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText("SMART CANTEEN - PAYMENT RECEIPT", width / 2, 42);
  ctx.fillStyle = "#cbd5e1";
  ctx.font = "14px Segoe UI, Arial, sans-serif";
  ctx.fillText("Campus Food Pre-Ordering & Express Pickup", width / 2, 68);

  let y = 128;
  ctx.textAlign = "left";
  const drawPair = (label, value, boldVal = false) => {
    ctx.fillStyle = "#64748b";
    ctx.font = "15px Segoe UI, Arial, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(label, 36, y);
    ctx.fillStyle = "#0f172a";
    ctx.font = boldVal ? "bold 15px Segoe UI, Arial, sans-serif" : "15px Segoe UI, Arial, sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(String(value), width - 36, y);
    y += 26;
  };

  drawPair("Order Token", order.token_number, true);
  drawPair("Customer", `${order.customer_name} (${order.campus_id})`);
  drawPair("Date & Time", order.created_at);
  drawPair("Pickup Slot", order.pickup_slot, true);
  drawPair("ML Est. Wait", `${order.predicted_wait_minutes} min`);

  // Divider
  y += 4;
  ctx.strokeStyle = "#cbd5e1";
  ctx.setLineDash([6, 4]);
  ctx.beginPath();
  ctx.moveTo(36, y);
  ctx.lineTo(width - 36, y);
  ctx.stroke();
  ctx.setLineDash([]);
  y += 26;

  ctx.fillStyle = "#334155";
  ctx.font = "bold 14px Segoe UI, Arial, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("ITEM", 36, y);
  ctx.textAlign = "right";
  ctx.fillText("AMOUNT", width - 36, y);
  y += 24;

  order.items.forEach((it) => {
    ctx.fillStyle = "#0f172a";
    ctx.font = "15px Segoe UI, Arial, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`${it.item_name} x ${it.quantity}`, 36, y);
    ctx.textAlign = "right";
    ctx.fillText(`Rs. ${(it.unit_price * it.quantity).toFixed(0)}`, width - 36, y);
    y += rowHeight;
  });

  // Divider
  ctx.strokeStyle = "#cbd5e1";
  ctx.setLineDash([6, 4]);
  ctx.beginPath();
  ctx.moveTo(36, y);
  ctx.lineTo(width - 36, y);
  ctx.stroke();
  ctx.setLineDash([]);
  y += 30;

  ctx.fillStyle = "#0f172a";
  ctx.font = "bold 20px Segoe UI, Arial, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("TOTAL PAID", 36, y);
  ctx.fillStyle = "#16a34a";
  ctx.textAlign = "right";
  ctx.fillText(`Rs. ${order.total_amount}`, width - 36, y);
  y += 32;

  drawPair("Payment Method", `${order.payment_method} (${order.payment_status})`);
  drawPair("Transaction Ref", order.payment_reference || "N/A");

  y += 14;
  ctx.textAlign = "center";
  ctx.fillStyle = "#64748b";
  ctx.font = "13px Segoe UI, Arial, sans-serif";
  ctx.fillText(`Smart Canteen Receipt • Show Token ${order.token_number} at Pickup Counter`, width / 2, y);

  const link = document.createElement("a");
  link.download = `SmartCanteen_Receipt_${order.token_number}.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
  showToast(`Downloaded receipt for ${order.token_number}`);
}

window.viewOrderReceiptById = (orderId) => {
  const order = myOrdersCache.find((o) => o.id === orderId);
  if (order) openReceiptModal(order);
};

window.downloadOrderReceiptById = (orderId) => {
  const order = myOrdersCache.find((o) => o.id === orderId);
  if (order) downloadReceiptImage(order);
};

document.getElementById("placeOrderBtn").onclick = async () => {
  const items = Object.entries(state.cart).map(([menu_item_id, quantity]) => ({
    menu_item_id: Number(menu_item_id),
    quantity,
  }));
  if (items.length === 0) return;

  const pickup_slot = document.getElementById("pickupSlotSelect").value;
  if (!pickup_slot) {
    showToast("Wait for pickup slot estimation first.");
    return;
  }

  await loadPaymentConfig();
  const totalText = document.getElementById("cartTotal").textContent;
  document.getElementById("payUpiId").value = "";
  document.getElementById("payModalSub").textContent = `Pay ${totalText} • Pickup: ${pickup_slot}`;
  document.getElementById("confirmPayBtn").textContent = `Pay ${totalText} Now`;
  document.getElementById("paymentModal").classList.remove("hidden");
};

async function finalizeOrder(extraPayload = {}) {
  const items = Object.entries(state.cart).map(([menu_item_id, quantity]) => ({
    menu_item_id: Number(menu_item_id),
    quantity,
  }));
  const pickup_slot = document.getElementById("pickupSlotSelect").value;

  const data = await apiFetch("/api/orders", {
    method: "POST",
    body: JSON.stringify({
      items,
      pickup_slot,
      payment_method: "UPI",
      ...extraPayload,
    }),
  });
  document.getElementById("paymentModal").classList.add("hidden");
  state.cart = {};
  renderCart();
  showToast(`Payment completed! Receipt generated for ${data.order.token_number}.`);
  openReceiptModal(data.order);
}

document.getElementById("confirmPayBtn").onclick = async () => {
  const items = Object.entries(state.cart).map(([menu_item_id, quantity]) => ({
    menu_item_id: Number(menu_item_id),
    quantity,
  }));
  if (items.length === 0) return;

  const upiId = document.getElementById("payUpiId").value.trim();
  if (!/^[a-zA-Z0-9._-]{2,}@[a-zA-Z]{2,}$/.test(upiId)) {
    showToast("Please enter a valid UPI ID (e.g., name@okicici).");
    return;
  }

  if (paymentGatewayConfig.razorpay_enabled && typeof window.Razorpay === "function") {
    try {
      const rzpOrder = await apiFetch("/api/payments/razorpay/create-order", {
        method: "POST",
        body: JSON.stringify({ items }),
      });
      const rzp = new window.Razorpay({
        key: rzpOrder.key_id,
        amount: rzpOrder.amount,
        currency: rzpOrder.currency,
        name: "Smart Canteen",
        description: "Campus Food Pre-Order (UPI)",
        order_id: rzpOrder.razorpay_order_id,
        handler: async (response) => {
          try {
            await finalizeOrder({
              upi_id: upiId,
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
          } catch (err) {
            showToast(err.message);
          }
        },
        prefill: {
          name: state.user.full_name,
          email: state.user.email,
        },
      });
      rzp.open();
    } catch (err) {
      showToast(err.message);
    }
    return;
  }

  const btn = document.getElementById("confirmPayBtn");
  const prevLabel = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Processing UPI Payment...";
  try {
    await finalizeOrder({ upi_id: upiId });
  } catch (err) {
    showToast(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = prevLabel;
  }
};

function renderStepper(status) {
  const steps = ["Placed", "Preparing", "Ready for Pickup", "Collected"];
  const idx = steps.indexOf(status);
  if (idx === -1) return `<span class="pill pill-danger">${status}</span>`;
  return `
    <div class="stepper">
      ${steps
        .map((st, i) => {
          const cls = i < idx ? "done" : i === idx ? "active" : "";
          return `<div class="step ${cls}">${st}</div>`;
        })
        .join("")}
    </div>`;
}

async function loadMyOrders() {
  const list = document.getElementById("myOrdersList");
  try {
    const data = await apiFetch("/api/orders/my");
    myOrdersCache = data.orders;
    if (data.orders.length === 0) {
      list.innerHTML = `<div class="card"><p class="muted">You have not placed any pre-orders yet.</p></div>`;
      return;
    }
    list.innerHTML = data.orders
      .map(
        (o) => `
      <div class="order-card">
        <div class="order-top">
          <div>
            <strong>Token ${o.token_number}</strong>
            <span class="muted small"> • Placed ${o.created_at}</span>
          </div>
          <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
            <span class="pill ${o.status === "Ready for Pickup" ? "pill-ok" : "pill-neutral"}">${o.status}</span>
            <button class="btn btn-outline btn-sm" type="button" onclick="viewOrderReceiptById(${o.id})">View Receipt</button>
            <button class="btn btn-primary btn-sm" type="button" onclick="downloadOrderReceiptById(${o.id})">Download Receipt</button>
          </div>
        </div>
        ${renderStepper(o.status)}
        <p class="small">
          <strong>Items:</strong> ${o.items.map((it) => `${it.item_name} × ${it.quantity}`).join(", ")}
        </p>
        <p class="muted small">
          <strong>Pickup Slot:</strong> ${o.pickup_slot} |
          <strong>Est. Wait:</strong> ${o.predicted_wait_minutes} min |
          <strong>Total:</strong> &#8377;${o.total_amount} (${o.payment_method} &bull; ${o.payment_status}${o.payment_reference ? ` • Ref: ${o.payment_reference}` : ""})
        </p>
      </div>`
      )
      .join("");
  } catch (err) {
    showToast(err.message);
  }
}

document.getElementById("refreshMyOrdersBtn").onclick = loadMyOrders;

// ---- STAFF PORTAL (KITCHEN QUEUE ONLY) ----
async function loadStaffOrders() {
  const list = document.getElementById("staffOrdersList");
  try {
    const data = await apiFetch("/api/staff/orders");
    if (data.orders.length === 0) {
      list.innerHTML = `<div class="card"><p class="muted">No orders in the queue yet. Orders placed by students appear here live.</p></div>`;
      return;
    }
    const nextAction = {
      Placed: "Preparing",
      Preparing: "Ready for Pickup",
      "Ready for Pickup": "Collected",
    };

    list.innerHTML = data.orders
      .map(
        (o) => `
      <div class="order-card">
        <div class="order-top">
          <div>
            <strong>${o.token_number}</strong> — ${o.customer_name} (${o.campus_id})
            <div class="muted small">Pickup: ${o.pickup_slot} • Est. Wait: ${o.predicted_wait_minutes} min • ₹${o.total_amount} • ${o.payment_method}${o.payment_reference ? ` (${o.payment_reference})` : ""}</div>
          </div>
          <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
            <span class="pill pill-ok">${o.payment_status}</span>
            <span class="pill ${o.status === "Ready for Pickup" ? "pill-ok" : "pill-warn"}">${o.status}</span>
            ${
              nextAction[o.status]
                ? `<button class="btn btn-primary btn-sm" onclick="updateOrderStatus(${o.id}, '${nextAction[o.status]}')">Mark ${nextAction[o.status]}</button>`
                : ""
            }
          </div>
        </div>
        <p class="small" style="margin:0;">
          <strong>Items:</strong> ${o.items.map((it) => `${it.item_name} × ${it.quantity}`).join(", ")}
        </p>
      </div>`
      )
      .join("");
  } catch (err) {
    showToast(err.message);
  }
}

window.updateOrderStatus = async (orderId, nextStatus) => {
  try {
    await apiFetch(`/api/staff/orders/${orderId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: nextStatus }),
    });
    showToast(`Order updated to ${nextStatus}`);
    loadStaffOrders();
  } catch (err) {
    showToast(err.message);
  }
};

document.getElementById("refreshStaffOrdersBtn").onclick = loadStaffOrders;

// ---- MANAGER PORTAL (ML FORECASTS, MENU CONTROL & REVENUE OVERVIEW) ----
function switchManagerTab(activeTabId, activeViewId) {
  ["navMgrInsightsTab", "navMgrMenuTab", "navMgrOrdersTab"].forEach((id) =>
    document.getElementById(id).classList.toggle("active", id === activeTabId)
  );
  ["managerInsightsView", "managerMenuView", "managerOrdersView"].forEach((id) =>
    document.getElementById(id).classList.toggle("hidden", id !== activeViewId)
  );
}

document.getElementById("navMgrInsightsTab").onclick = () => {
  switchManagerTab("navMgrInsightsTab", "managerInsightsView");
  loadManagerInsights();
};
document.getElementById("navMgrMenuTab").onclick = () => {
  switchManagerTab("navMgrMenuTab", "managerMenuView");
  loadManagerMenu();
};
document.getElementById("navMgrOrdersTab").onclick = () => {
  switchManagerTab("navMgrOrdersTab", "managerOrdersView");
  loadManagerOrders();
};

document.getElementById("loadInsightsBtn").onclick = loadManagerInsights;
document.getElementById("refreshMgrMenuBtn").onclick = loadManagerMenu;
document.getElementById("refreshMgrOrdersBtn").onclick = loadManagerOrders;

async function loadManagerInsights() {
  const dow = document.getElementById("insightDow").value;
  const month = document.getElementById("insightMonth").value;
  const temp = document.getElementById("insightTemp").value;
  const is_holiday = document.getElementById("insightHoliday").checked ? 1 : 0;
  const is_exam = document.getElementById("insightExam").checked ? 1 : 0;
  const rain = document.getElementById("insightRain").checked ? 1 : 0;

  try {
    const data = await apiFetch(
      `/api/manager/insights?dow=${dow}&month=${month}&temp_c=${temp}&is_holiday=${is_holiday}&is_exam=${is_exam}&rain=${rain}`
    );

    document.getElementById("kpiActiveQueue").textContent = data.live_queue_stats.active_queue_orders;
    document.getElementById("kpiReadyOrders").textContent = data.live_queue_stats.ready_for_pickup;
    document.getElementById("kpiPeakHour").textContent = `${data.peak_hour.hour}:00 (${data.peak_hour.predicted_orders} orders)`;
    document.getElementById("kpiTypicalWait").textContent = `${data.current_typical_wait.predicted_wait_minutes} min`;

    const maxOrders = Math.max(1, ...data.hourly_crowd.map((h) => h.predicted_orders));
    const fmtHour = (hr) => (hr === 12 ? "12 PM" : hr > 12 ? `${hr - 12} PM` : `${hr} AM`);
    document.getElementById("crowdChart").innerHTML = data.hourly_crowd
      .map((h) => {
        const pct = Math.max(6, Math.round((h.predicted_orders / maxOrders) * 100));
        return `
          <div class="bar-col">
            <span class="bar-val">${Math.round(h.predicted_orders)}</span>
            <div class="bar bar-${h.crowd_level}" style="height:${pct}%;" title="${fmtHour(h.hour)} — ${h.predicted_orders} orders (${h.crowd_level})"></div>
            <span class="bar-lbl">${fmtHour(h.hour)}</span>
          </div>`;
      })
      .join("");

    document.getElementById("demandTableBody").innerHTML = data.food_demand
      .map(
        (d) => `
      <tr>
        <td><strong>${d.item_name}</strong></td>
        <td>${d.category_slug}</td>
        <td>${d.is_veg ? "Veg" : "Non-Veg"}</td>
        <td>₹${d.price}</td>
        <td>${d.prep_time} min</td>
        <td><strong>${d.predicted_quantity.toFixed(1)} units</strong></td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message);
  }
}

async function loadManagerMenu() {
  const tbody = document.getElementById("mgrMenuTableBody");
  try {
    const data = await apiFetch("/api/manager/menu");
    tbody.innerHTML = data.items
      .map(
        (item) => `
      <tr>
        <td><strong>${item.item_name}</strong></td>
        <td>${item.category_slug}</td>
        <td>₹${item.price}</td>
        <td>${item.prep_time} min</td>
        <td><span class="pill ${item.available ? "pill-ok" : "pill-danger"}">${item.available ? "Available" : "Out of Stock"}</span></td>
        <td>
          <button class="btn btn-outline btn-sm" onclick="toggleMenuItem(${item.id}, ${item.available ? 0 : 1})">
            ${item.available ? "Mark Out of Stock" : "Mark Available"}
          </button>
        </td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast(err.message);
  }
}

window.toggleMenuItem = async (itemId, nextAvail) => {
  try {
    await apiFetch(`/api/manager/menu/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify({ available: nextAvail }),
    });
    showToast(nextAvail ? "Item marked Available" : "Item marked Out of Stock");
    loadManagerMenu();
  } catch (err) {
    showToast(err.message);
  }
};

async function loadManagerOrders() {
  const list = document.getElementById("mgrOrdersList");
  try {
    const data = await apiFetch("/api/manager/orders");
    document.getElementById("mgrTotalRevenue").textContent = `₹${data.total_revenue.toFixed(2)}`;
    if (data.orders.length === 0) {
      list.innerHTML = `<div class="card"><p class="muted">No orders recorded yet.</p></div>`;
      return;
    }
    list.innerHTML = data.orders
      .map(
        (o) => `
      <div class="order-card">
        <div class="order-top">
          <div>
            <strong>${o.token_number}</strong> — ${o.customer_name} (${o.campus_id})
            <div class="muted small">Pickup: ${o.pickup_slot} • ${o.payment_method} (${o.payment_status}${o.payment_reference ? ` • ${o.payment_reference}` : ""})</div>
          </div>
          <div>
            <strong>₹${o.total_amount}</strong>
            <span class="pill pill-ok" style="margin-left:8px;">${o.payment_status}</span>
            <span class="pill pill-neutral" style="margin-left:6px;">${o.status}</span>
          </div>
        </div>
        <p class="small" style="margin:0;">
          <strong>Items:</strong> ${o.items.map((it) => `${it.item_name} × ${it.quantity}`).join(", ")}
        </p>
      </div>`
      )
      .join("");
  } catch (err) {
    showToast(err.message);
  }
}

// Init
checkHealth();
renderApp();

