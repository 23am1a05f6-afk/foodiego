"""Small helper functions for talking to MySQL."""
import pymysql
from flask import g
from config import Config


def get_db():
    """One database connection per request (stored on Flask's `g`)."""
    if "db" not in g:
        g.db = pymysql.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=None, one=False):
    """Run a SELECT. Returns a list of dicts, or a single dict if one=True."""
    with get_db().cursor() as cur:
        cur.execute(sql, args or None)
        return cur.fetchone() if one else cur.fetchall()


def execute(sql, args=None):
    """Run INSERT / UPDATE / DELETE, commit, and return the new row id."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, args or None)
        new_id = cur.lastrowid
    db.commit()
    return new_id
