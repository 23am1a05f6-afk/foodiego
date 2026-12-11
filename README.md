# FoodieGo - Flask + MySQL food delivery app

See the steps below, or the chat explanation.

1. Install Python 3.10+ and MySQL 8 (Workbench optional).
2. `python -m venv venv`, then activate it:
   - Windows: `venv\Scripts\activate`
   - Mac/Linux: `source venv/bin/activate`
3. `pip install -r requirements.txt`
4. Open `config.py` and set `DB_PASSWORD` to your MySQL root password.
5. `python init_db.py` (creates the database, tables and sample data)
6. `python app.py`, then open http://127.0.0.1:5000

Logins: admin@foodiego.com / admin123  ·  demo@foodiego.com / demo123
