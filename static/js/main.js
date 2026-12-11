/* FoodieGo front-end: cart buttons, toast messages, veg filter. */

function inr(n) {
  return "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

function toast(message) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.hidden = true), 3000);
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data = {};
  try { data = await res.json(); } catch (e) { /* ignore */ }
  return { status: res.status, data };
}

/* ---- update the page after the cart changes ---- */
function updateCartUI(summary) {
  const badge = document.getElementById("cartCount");
  if (badge) {
    badge.textContent = summary.count;
    badge.hidden = summary.count === 0;
  }
  const bar = document.getElementById("cartBar");
  if (bar) {
    bar.hidden = summary.count === 0;
    document.getElementById("cartBarText").textContent =
      summary.count + (summary.count === 1 ? " item" : " items") + " · " + inr(summary.subtotal);
  }
}

function applyQty(itemId, qty) {
  document.querySelectorAll('.mi-action[data-item="' + itemId + '"]').forEach((box) => {
    const addBtn = box.querySelector(".btn-add");
    const stepper = box.querySelector(".stepper");
    const label = box.querySelector(".qty");
    if (label) label.textContent = qty;
    if (addBtn) addBtn.hidden = qty > 0;
    if (stepper) stepper.hidden = qty === 0;
  });
}

function afterCartChange(itemId, summary) {
  updateCartUI(summary);
  applyQty(itemId, summary.qty);
  // On the cart page the totals change too, so reload it.
  if (document.querySelector("[data-reload]")) window.location.reload();
}

/* ---- cart actions ---- */
async function addItem(itemId, replace) {
  const { status, data } = await postJSON("/api/cart/add", { item_id: itemId, replace: !!replace });
  if (status === 409) {
    if (confirm(data.message)) return addItem(itemId, true);
    return;
  }
  if (status >= 400) return toast(data.error || "Something went wrong.");
  afterCartChange(itemId, data);
}

async function changeQty(itemId, delta) {
  const { status, data } = await postJSON("/api/cart/update", { item_id: itemId, delta: delta });
  if (status >= 400) return toast(data.error || "Something went wrong.");
  afterCartChange(itemId, data);
}

document.addEventListener("click", (e) => {
  const add = e.target.closest("[data-add]");
  const inc = e.target.closest("[data-inc]");
  const dec = e.target.closest("[data-dec]");
  if (add) addItem(parseInt(add.dataset.add, 10));
  else if (inc) changeQty(parseInt(inc.dataset.inc, 10), 1);
  else if (dec) changeQty(parseInt(dec.dataset.dec, 10), -1);
});

/* ---- on load ---- */
document.addEventListener("DOMContentLoaded", () => {
  // Show the floating cart bar on menu pages.
  if (document.getElementById("cartBar")) {
    fetch("/api/cart").then((r) => r.json()).then(updateCartUI).catch(() => {});
  }

  // Veg-only filter.
  const vegOnly = document.getElementById("vegOnly");
  if (vegOnly) {
    vegOnly.addEventListener("change", () => {
      document.querySelectorAll(".menu-item").forEach((el) => {
        el.hidden = vegOnly.checked && el.dataset.veg !== "1";
      });
      document.querySelectorAll(".menu-section").forEach((sec) => {
        sec.hidden = !sec.querySelector(".menu-item:not([hidden])");
      });
    });
  }

  // Fade out flash messages.
  document.querySelectorAll(".flash").forEach((el) => {
    setTimeout(() => (el.hidden = true), 5000);
  });
});
