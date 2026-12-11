"""FoodieGo - a Zomato-style food delivery app (Flask + MySQL)."""
import re
from functools import wraps

from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import close_db, execute, get_db, query

app = Flask(__name__)
app.config.from_object(Config)
app.teardown_appcontext(close_db)

DELIVERY_FEE = 40
TAX_RATE = 0.05
ORDER_STATUSES = ["Placed", "Preparing", "Out for Delivery", "Delivered", "Cancelled"]
PAYMENT_METHODS = ["Cash on Delivery", "UPI (demo)", "Card (demo)"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
@app.template_filter("inr")
def inr(value):
    value = float(value or 0)
    return f"₹{value:,.0f}" if value == int(value) else f"₹{value:,.2f}"


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in as admin.", "warning")
            return redirect(url_for("login", next=request.path))
        if session.get("role") != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def start_session(user):
    cart = session.get("cart")          # keep the cart across login
    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"].split()[0]
    session["role"] = user["role"]
    if cart:
        session["cart"] = cart


def safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


# --------------------------------------------------------------------------
# Cart helpers (cart lives in the session: {"restaurant_id": 3, "items": {"12": 2}})
# --------------------------------------------------------------------------
def get_cart():
    return session.get("cart") or {"restaurant_id": None, "items": {}}


def cart_details():
    """Returns (restaurant, items, subtotal) using fresh prices from the database."""
    cart = get_cart()
    if not cart["items"]:
        return None, [], 0.0
    ids = [int(k) for k in cart["items"]]
    marks = ",".join(["%s"] * len(ids))
    rows = query(
        "SELECT m.*, r.name AS restaurant_name FROM menu_items m "
        "JOIN restaurants r ON r.id = m.restaurant_id "
        f"WHERE m.id IN ({marks}) AND m.is_available = 1 AND r.is_active = 1",
        ids,
    )
    items, subtotal = [], 0.0
    for row in rows:
        qty = cart["items"][str(row["id"])]
        row["price"] = float(row["price"])
        row["qty"] = qty
        row["line_total"] = row["price"] * qty
        subtotal += row["line_total"]
        items.append(row)
    valid = {str(r["id"]): cart["items"][str(r["id"])] for r in rows}
    if valid != cart["items"]:          # some items disappeared; clean up
        cart["items"] = valid
        if not valid:
            cart["restaurant_id"] = None
        session["cart"] = cart
    restaurant = {"id": rows[0]["restaurant_id"], "name": rows[0]["restaurant_name"]} if rows else None
    return restaurant, items, subtotal


def calc_bill(subtotal):
    if subtotal <= 0:
        return {"subtotal": 0, "delivery": 0, "tax": 0, "total": 0}
    tax = round(subtotal * TAX_RATE)
    return {"subtotal": subtotal, "delivery": DELIVERY_FEE, "tax": tax,
            "total": subtotal + DELIVERY_FEE + tax}


def cart_summary(item_id=None):
    _, items, subtotal = cart_details()
    summary = {"count": sum(i["qty"] for i in items), "subtotal": subtotal}
    if item_id is not None:
        summary["qty"] = next((i["qty"] for i in items if i["id"] == item_id), 0)
    return summary


@app.context_processor
def inject_globals():
    return {"cart_count": sum(get_cart()["items"].values())}


# --------------------------------------------------------------------------
# Public pages: home / search / restaurant menu
# --------------------------------------------------------------------------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    cuisine = request.args.get("cuisine", "").strip()
    sort = request.args.get("sort", "rating")
    order_by = {"rating": "r.rating DESC", "time": "r.delivery_time ASC",
                "cost": "r.cost_for_two ASC"}.get(sort, "r.rating DESC")

    sql = "SELECT r.* FROM restaurants r WHERE r.is_active = 1"
    args = []
    if q:
        like = f"%{q}%"
        sql += (" AND (r.name LIKE %s OR r.cuisine LIKE %s OR r.id IN "
                "(SELECT restaurant_id FROM menu_items WHERE name LIKE %s AND is_available = 1))")
        args += [like, like, like]
    if cuisine:
        sql += " AND r.cuisine LIKE %s"
        args.append(f"%{cuisine}%")
    sql += f" ORDER BY {order_by}"
    restaurants = query(sql, args)

    dishes = []
    if q:
        dishes = query(
            "SELECT m.*, r.name AS restaurant_name FROM menu_items m "
            "JOIN restaurants r ON r.id = m.restaurant_id "
            "WHERE m.name LIKE %s AND m.is_available = 1 AND r.is_active = 1 "
            "ORDER BY m.name LIMIT 12", (f"%{q}%",))

    rows = query("SELECT cuisine FROM restaurants WHERE is_active = 1")
    cuisines = sorted({c.strip() for r in rows for c in r["cuisine"].split(",")})
    return render_template("index.html", restaurants=restaurants, dishes=dishes,
                           cuisines=cuisines, q=q, cuisine=cuisine, sort=sort)


@app.route("/restaurant/<int:rid>")
def restaurant(rid):
    r = query("SELECT * FROM restaurants WHERE id = %s AND is_active = 1", (rid,), one=True)
    if not r:
        abort(404)
    items = query("SELECT * FROM menu_items WHERE restaurant_id = %s AND is_available = 1 "
                  "ORDER BY category, id", (rid,))
    menu = {}
    for item in items:
        menu.setdefault(item["category"], []).append(item)
    qtys = {int(k): v for k, v in get_cart()["items"].items()}
    return render_template("restaurant.html", r=r, menu=menu, qtys=qtys)


# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        error = None
        if len(name) < 2:
            error = "Please enter your full name."
        elif not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif password != confirm:
            error = "Passwords do not match."
        elif query("SELECT id FROM users WHERE email = %s", (email,), one=True):
            error = "An account with this email already exists. Try logging in."

        if error:
            flash(error, "error")
            return render_template("register.html", form=request.form)

        uid = execute("INSERT INTO users (name, email, phone, password_hash) VALUES (%s,%s,%s,%s)",
                      (name, email, phone, generate_password_hash(password)))
        start_session({"id": uid, "name": name, "role": "user"})
        flash(f"Welcome to FoodieGo, {name.split()[0]}!", "success")
        return redirect(url_for("index"))
    return render_template("register.html", form={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query("SELECT * FROM users WHERE email = %s", (email,), one=True)
        if user and check_password_hash(user["password_hash"], password):
            start_session(user)
            flash("Logged in successfully.", "success")
            if user["role"] == "admin":
                return redirect(safe_next(request.args.get("next")) or url_for("admin_dashboard"))
            return redirect(safe_next(request.args.get("next")) or url_for("index"))
        flash("Incorrect email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# --------------------------------------------------------------------------
# Cart API (called by JavaScript) and cart page
# --------------------------------------------------------------------------
@app.get("/api/cart")
def api_cart():
    return jsonify(cart_summary())


@app.post("/api/cart/add")
def api_cart_add():
    data = request.get_json(silent=True) or {}
    try:
        item_id = int(data.get("item_id"))
    except (TypeError, ValueError):
        return jsonify(error="Invalid item."), 400
    item = query("SELECT m.id, m.restaurant_id FROM menu_items m JOIN restaurants r "
                 "ON r.id = m.restaurant_id WHERE m.id = %s AND m.is_available = 1 AND r.is_active = 1",
                 (item_id,), one=True)
    if not item:
        return jsonify(error="This item is not available."), 404

    cart = get_cart()
    if cart["items"] and cart["restaurant_id"] != item["restaurant_id"]:
        if not data.get("replace"):
            return jsonify(conflict=True,
                           message="Your cart has items from another restaurant. "
                                   "Clear it and add this item instead?"), 409
        cart = {"restaurant_id": None, "items": {}}

    cart["restaurant_id"] = item["restaurant_id"]
    key = str(item_id)
    cart["items"][key] = cart["items"].get(key, 0) + 1
    session["cart"] = cart
    return jsonify(cart_summary(item_id))


@app.post("/api/cart/update")
def api_cart_update():
    data = request.get_json(silent=True) or {}
    try:
        item_id = int(data.get("item_id"))
        delta = int(data.get("delta"))
    except (TypeError, ValueError):
        return jsonify(error="Invalid request."), 400
    cart = get_cart()
    key = str(item_id)
    if key not in cart["items"]:
        return jsonify(error="Item is not in your cart."), 404
    cart["items"][key] += 1 if delta > 0 else -1
    if cart["items"][key] <= 0:
        del cart["items"][key]
    if not cart["items"]:
        cart["restaurant_id"] = None
    session["cart"] = cart
    return jsonify(cart_summary(item_id))


@app.post("/cart/clear")
def cart_clear():
    session.pop("cart", None)
    return redirect(url_for("cart"))


@app.route("/cart")
def cart():
    restaurant_info, items, subtotal = cart_details()
    user = None
    if "user_id" in session:
        user = query("SELECT * FROM users WHERE id = %s", (session["user_id"],), one=True)
    return render_template("cart.html", restaurant=restaurant_info, items=items,
                           bill=calc_bill(subtotal), user=user, payments=PAYMENT_METHODS)


# --------------------------------------------------------------------------
# Checkout and order history
# --------------------------------------------------------------------------
@app.post("/checkout")
@login_required
def checkout():
    address = request.form.get("address", "").strip()
    payment = request.form.get("payment", PAYMENT_METHODS[0])
    if payment not in PAYMENT_METHODS:
        payment = PAYMENT_METHODS[0]
    if len(address) < 8:
        flash("Please enter a complete delivery address.", "error")
        return redirect(url_for("cart"))

    restaurant_info, items, subtotal = cart_details()
    if not items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("index"))
    bill = calc_bill(subtotal)

    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute(
                "INSERT INTO orders (user_id, restaurant_id, subtotal, delivery_fee, tax, total, "
                "delivery_address, payment_method) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (session["user_id"], restaurant_info["id"], bill["subtotal"], bill["delivery"],
                 bill["tax"], bill["total"], address, payment))
            order_id = cur.lastrowid
            cur.executemany(
                "INSERT INTO order_items (order_id, menu_item_id, item_name, price, quantity) "
                "VALUES (%s,%s,%s,%s,%s)",
                [(order_id, i["id"], i["name"], i["price"], i["qty"]) for i in items])
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception("Order failed")
        flash("Sorry, we could not place your order. Please try again.", "error")
        return redirect(url_for("cart"))

    session.pop("cart", None)
    flash(f"Order #{order_id} placed! The restaurant is getting started.", "success")
    return redirect(url_for("orders"))


@app.route("/orders")
@login_required
def orders():
    rows = query("SELECT o.*, r.name AS restaurant_name, r.emoji FROM orders o "
                 "JOIN restaurants r ON r.id = o.restaurant_id "
                 "WHERE o.user_id = %s ORDER BY o.created_at DESC, o.id DESC", (session["user_id"],))
    for o in rows:
        o["items"] = query("SELECT * FROM order_items WHERE order_id = %s", (o["id"],))
    return render_template("orders.html", orders=rows)


@app.post("/orders/<int:order_id>/cancel")
@login_required
def cancel_order(order_id):
    order = query("SELECT * FROM orders WHERE id = %s AND user_id = %s",
                  (order_id, session["user_id"]), one=True)
    if not order:
        abort(404)
    if order["status"] != "Placed":
        flash("This order can no longer be cancelled.", "warning")
    else:
        execute("UPDATE orders SET status = 'Cancelled' WHERE id = %s", (order_id,))
        flash(f"Order #{order_id} cancelled.", "success")
    return redirect(url_for("orders"))


# --------------------------------------------------------------------------
# Admin
# --------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin_dashboard():
    stats = {
        "users": query("SELECT COUNT(*) AS c FROM users WHERE role = 'user'", one=True)["c"],
        "restaurants": query("SELECT COUNT(*) AS c FROM restaurants", one=True)["c"],
        "orders": query("SELECT COUNT(*) AS c FROM orders", one=True)["c"],
        "revenue": query("SELECT COALESCE(SUM(total), 0) AS s FROM orders "
                         "WHERE status <> 'Cancelled'", one=True)["s"],
    }
    rows = query("SELECT o.*, u.name AS customer, r.name AS restaurant_name FROM orders o "
                 "JOIN users u ON u.id = o.user_id JOIN restaurants r ON r.id = o.restaurant_id "
                 "ORDER BY o.created_at DESC, o.id DESC LIMIT 50")
    for o in rows:
        o["items"] = query("SELECT * FROM order_items WHERE order_id = %s", (o["id"],))
    return render_template("admin/dashboard.html", stats=stats, orders=rows, statuses=ORDER_STATUSES)


@app.post("/admin/orders/<int:order_id>/status")
@admin_required
def admin_order_status(order_id):
    status = request.form.get("status")
    if status in ORDER_STATUSES:
        execute("UPDATE orders SET status = %s WHERE id = %s", (status, order_id))
        flash(f"Order #{order_id} marked as {status}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/restaurants", methods=["GET", "POST"])
@admin_required
def admin_restaurants():
    if request.method == "POST":
        f = request.form
        name, cuisine = f.get("name", "").strip(), f.get("cuisine", "").strip()
        if not name or not cuisine:
            flash("Name and cuisine are required.", "error")
        else:
            try:
                rating = min(max(float(f.get("rating") or 4.0), 1), 5)
                minutes = max(int(f.get("delivery_time") or 30), 5)
                cost = max(int(f.get("cost_for_two") or 400), 0)
            except ValueError:
                flash("Rating, delivery time and cost must be numbers.", "error")
                return redirect(url_for("admin_restaurants"))
            execute("INSERT INTO restaurants (name, cuisine, description, address, emoji, rating, "
                    "delivery_time, cost_for_two) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (name, cuisine, f.get("description", "").strip(), f.get("address", "").strip(),
                     f.get("emoji", "").strip() or "🍽️", rating, minutes, cost))
            flash(f"{name} added.", "success")
        return redirect(url_for("admin_restaurants"))
    rows = query("SELECT r.*, (SELECT COUNT(*) FROM menu_items WHERE restaurant_id = r.id) AS item_count "
                 "FROM restaurants r ORDER BY r.id DESC")
    return render_template("admin/restaurants.html", restaurants=rows)


@app.post("/admin/restaurants/<int:rid>/toggle")
@admin_required
def admin_toggle_restaurant(rid):
    execute("UPDATE restaurants SET is_active = 1 - is_active WHERE id = %s", (rid,))
    return redirect(url_for("admin_restaurants"))


@app.route("/admin/restaurants/<int:rid>/menu", methods=["GET", "POST"])
@admin_required
def admin_menu(rid):
    r = query("SELECT * FROM restaurants WHERE id = %s", (rid,), one=True)
    if not r:
        abort(404)
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        try:
            price = float(f.get("price", ""))
            if price <= 0:
                raise ValueError
        except ValueError:
            flash("Enter a valid price greater than 0.", "error")
            return redirect(url_for("admin_menu", rid=rid))
        if not name:
            flash("Item name is required.", "error")
            return redirect(url_for("admin_menu", rid=rid))
        execute("INSERT INTO menu_items (restaurant_id, name, category, description, price, is_veg) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (rid, name, f.get("category", "").strip() or "Main Course",
                 f.get("description", "").strip(), price, 1 if f.get("is_veg") == "1" else 0))
        flash(f"{name} added to the menu.", "success")
        return redirect(url_for("admin_menu", rid=rid))
    items = query("SELECT * FROM menu_items WHERE restaurant_id = %s ORDER BY category, id", (rid,))
    return render_template("admin/menu.html", r=r, items=items)


@app.post("/admin/menu/<int:item_id>/toggle")
@admin_required
def admin_toggle_item(item_id):
    item = query("SELECT restaurant_id FROM menu_items WHERE id = %s", (item_id,), one=True)
    if not item:
        abort(404)
    execute("UPDATE menu_items SET is_available = 1 - is_available WHERE id = %s", (item_id,))
    return redirect(url_for("admin_menu", rid=item["restaurant_id"]))


@app.post("/admin/menu/<int:item_id>/delete")
@admin_required
def admin_delete_item(item_id):
    item = query("SELECT restaurant_id FROM menu_items WHERE id = %s", (item_id,), one=True)
    if not item:
        abort(404)
    execute("DELETE FROM menu_items WHERE id = %s", (item_id,))
    flash("Item deleted.", "success")
    return redirect(url_for("admin_menu", rid=item["restaurant_id"]))


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message="You don't have access to this page."), 403


if __name__ == "__main__":
    app.run(debug=True)
