"""Creates the database, the tables and sample data.

Run once:   python init_db.py
WARNING: running it again resets all data.
"""
from pathlib import Path

import pymysql
from werkzeug.security import generate_password_hash

from config import Config

RESTAURANTS = [
    ("Spice Route", "North Indian, Mughlai", "Slow-cooked curries and fresh tandoor breads.", "12 Indiranagar Main Rd, Bengaluru", "🍛", 4.5, 30, 600, [
        ("Paneer Butter Masala", "Main Course", 280, 1, "Creamy tomato gravy with soft paneer."),
        ("Dal Makhani", "Main Course", 240, 1, "Black lentils simmered overnight."),
        ("Butter Chicken", "Main Course", 340, 0, "Classic tandoori chicken in buttery gravy."),
        ("Chicken Tikka", "Starters", 290, 0, "Smoky grilled chicken pieces."),
        ("Paneer Tikka", "Starters", 260, 1, "Charred paneer with peppers."),
        ("Butter Naan", "Breads", 55, 1, "Fresh from the tandoor."),
        ("Garlic Naan", "Breads", 65, 1, "Topped with garlic and coriander."),
        ("Sweet Lassi", "Drinks", 90, 1, "Thick chilled yogurt drink."),
    ]),
    ("Dragon Wok", "Chinese, Asian", "Wok-tossed noodles, rice and street-style starters.", "45 Koramangala 5th Block, Bengaluru", "🥡", 4.2, 35, 500, [
        ("Veg Hakka Noodles", "Noodles & Rice", 180, 1, "Stir-fried noodles with crunchy veggies."),
        ("Chicken Fried Rice", "Noodles & Rice", 220, 0, "Egg and chicken wok-fried rice."),
        ("Veg Manchurian", "Starters", 190, 1, "Crispy veg balls in spicy garlic sauce."),
        ("Chilli Chicken", "Starters", 250, 0, "Indo-Chinese dry chilli chicken."),
        ("Veg Spring Rolls", "Starters", 160, 1, "Crispy rolls with sweet chilli dip."),
        ("Hot & Sour Soup", "Soups", 140, 1, "Peppery, tangy and warming."),
        ("Schezwan Chicken Noodles", "Noodles & Rice", 240, 0, "Fiery schezwan sauce."),
    ]),
    ("Pizza Palazzo", "Pizza, Italian", "Hand-stretched pizzas baked in a stone oven.", "7 Church Street, Bengaluru", "🍕", 4.3, 28, 700, [
        ("Margherita Pizza", "Pizzas", 299, 1, "Tomato, mozzarella and basil."),
        ("Farmhouse Pizza", "Pizzas", 399, 1, "Mushroom, capsicum, onion and olives."),
        ("Pepperoni Pizza", "Pizzas", 449, 0, "Loaded with spicy pepperoni."),
        ("BBQ Chicken Pizza", "Pizzas", 429, 0, "Smoky BBQ sauce with chicken."),
        ("Penne Arrabbiata", "Pasta", 280, 1, "Penne in a spicy tomato sauce."),
        ("Chicken Alfredo Pasta", "Pasta", 340, 0, "Creamy white sauce pasta."),
        ("Garlic Bread", "Sides", 150, 1, "Toasted with herb butter."),
    ]),
    ("Biryani Junction", "Biryani, Hyderabadi", "Dum-cooked biryani served with raita and salan.", "88 HSR Layout Sector 2, Bengaluru", "🍚", 4.6, 40, 550, [
        ("Hyderabadi Chicken Biryani", "Biryani", 290, 0, "Aromatic basmati layered with chicken."),
        ("Mutton Biryani", "Biryani", 380, 0, "Slow-cooked mutton dum biryani."),
        ("Egg Biryani", "Biryani", 220, 0, "Spiced eggs on fragrant rice."),
        ("Veg Dum Biryani", "Biryani", 230, 1, "Seasonal vegetables and saffron rice."),
        ("Chicken 65", "Starters", 230, 0, "Crispy, spicy and curry-leaf tossed."),
        ("Mirchi Ka Salan", "Sides", 90, 1, "Peanut-sesame chilli curry."),
        ("Double Ka Meetha", "Desserts", 110, 1, "Hyderabadi bread pudding."),
    ]),
    ("Dosa Corner", "South Indian, Breakfast", "Crisp dosas, fluffy idlis and filter coffee.", "3 Jayanagar 4th Block, Bengaluru", "🥞", 4.4, 25, 300, [
        ("Masala Dosa", "Dosas", 110, 1, "Crisp dosa with potato masala."),
        ("Mysore Masala Dosa", "Dosas", 130, 1, "Spicy red chutney spread inside."),
        ("Ghee Podi Dosa", "Dosas", 120, 1, "Gunpowder and ghee."),
        ("Idli Sambar (2 pcs)", "Idli & Vada", 70, 1, "Soft idlis with sambar and chutney."),
        ("Medu Vada (2 pcs)", "Idli & Vada", 80, 1, "Crispy outside, fluffy inside."),
        ("Pongal", "Rice", 100, 1, "Peppery rice and lentil comfort food."),
        ("Filter Coffee", "Drinks", 40, 1, "Strong South Indian decoction coffee."),
    ]),
    ("Burger Barn", "Burgers, Fast Food", "Juicy burgers, crispy fries and thick shakes.", "21 MG Road, Bengaluru", "🍔", 4.1, 22, 400, [
        ("Classic Veg Burger", "Burgers", 149, 1, "Crisp patty, lettuce and house sauce."),
        ("Cheese Chicken Burger", "Burgers", 199, 0, "Grilled chicken with melted cheese."),
        ("Double Smash Burger", "Burgers", 279, 0, "Two smashed patties, extra cheese."),
        ("Peri Peri Fries", "Sides", 119, 1, "Hot and crunchy."),
        ("Onion Rings", "Sides", 109, 1, "Golden and crispy."),
        ("Chocolate Shake", "Drinks", 159, 1, "Thick chocolate milkshake."),
    ]),
    ("Sweet Tooth", "Desserts, Bakery", "Cakes, brownies and ice cream sundaes.", "9 Whitefield Main Rd, Bengaluru", "🍰", 4.7, 30, 350, [
        ("Chocolate Truffle Pastry", "Cakes", 120, 1, "Rich dark chocolate layers."),
        ("Red Velvet Slice", "Cakes", 140, 1, "Cream cheese frosting."),
        ("Walnut Brownie", "Brownies", 110, 1, "Fudgy with toasted walnuts."),
        ("Brownie Sundae", "Ice Cream", 190, 1, "Warm brownie, vanilla ice cream, fudge."),
        ("Gulab Jamun (2 pcs)", "Indian Sweets", 80, 1, "Soft and syrupy."),
        ("Cold Coffee", "Drinks", 120, 1, "Creamy blended coffee."),
    ]),
]


def main():
    conn = pymysql.connect(
        host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
        password=Config.DB_PASSWORD, charset="utf8mb4", autocommit=True,
    )
    cur = conn.cursor()
    cur.execute(
        f"CREATE DATABASE IF NOT EXISTS `{Config.DB_NAME}` "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cur.execute(f"USE `{Config.DB_NAME}`")

    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    for statement in schema.split(";"):
        if statement.strip():
            cur.execute(statement)
    print("Tables created.")

    cur.execute(
        "INSERT INTO users (name, email, phone, password_hash, role) VALUES (%s,%s,%s,%s,'admin')",
        ("Admin", "admin@foodiego.com", "9999999999", generate_password_hash("admin123")),
    )
    cur.execute(
        "INSERT INTO users (name, email, phone, password_hash, role) VALUES (%s,%s,%s,%s,'user')",
        ("Demo User", "demo@foodiego.com", "8888888888", generate_password_hash("demo123")),
    )

    for name, cuisine, desc, addr, emoji, rating, mins, cost, items in RESTAURANTS:
        cur.execute(
            "INSERT INTO restaurants (name, cuisine, description, address, emoji, rating, delivery_time, cost_for_two) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (name, cuisine, desc, addr, emoji, rating, mins, cost),
        )
        rid = cur.lastrowid
        for iname, cat, price, veg, idesc in items:
            cur.execute(
                "INSERT INTO menu_items (restaurant_id, name, category, price, is_veg, description) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (rid, iname, cat, price, veg, idesc),
            )
    conn.close()
    print("Sample data added.")
    print("Admin login : admin@foodiego.com / admin123")
    print("User login  : demo@foodiego.com  / demo123")


if __name__ == "__main__":
    main()
