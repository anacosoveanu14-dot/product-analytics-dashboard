import requests
import sqlite3

from flask import Flask, render_template, redirect, url_for
from pathlib import Path
from datetime import datetime
from contextlib import closing

app = Flask(__name__)

DATABASE = Path(__file__).resolve().with_name("products.db")
URL = "https://dummyjson.com/products?limit=0"


# Crearea bazei de date
def init_db():

    with closing(sqlite3.connect(DATABASE)) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY,
                title TEXT,
                price REAL,
                stock INTEGER,
                category TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        conn.commit()


# Preluarea datelor din API
def sync_products():

    response = requests.get(URL, timeout=15)
    response.raise_for_status()

    data = response.json()
    produse = data["products"]

    if not produse:
        raise ValueError("No products received")

    records = []

    for produs in produse:

        records.append((
            produs["id"],
            produs["title"],
            produs["price"],
            produs["stock"],
            produs["category"]
        ))

    with closing(sqlite3.connect(DATABASE)) as conn:

        with conn:

            conn.execute("DELETE FROM products")

            conn.executemany("""
                INSERT INTO products
                VALUES (?, ?, ?, ?, ?)
            """, records)

            conn.execute("""
                INSERT OR REPLACE INTO metadata
                VALUES (?, ?)
            """, (
                "last_sync",
                datetime.now().strftime("%d.%m.%Y %H:%M")
            ))


# Pagina principala
@app.route("/")
def index():

    with closing(sqlite3.connect(DATABASE)) as conn:

        cursor = conn.cursor()

        cursor.execute("SELECT * FROM products")
        produse = cursor.fetchall()

        # Numarul de produse
        total = len(produse)

        # Pretul mediu
        cursor.execute("""
            SELECT COALESCE(AVG(price), 0)
            FROM products
        """)

        average = round(cursor.fetchone()[0], 2)

        # Stocul total
        cursor.execute("""
            SELECT COALESCE(SUM(stock), 0)
            FROM products
        """)

        stock = cursor.fetchone()[0]

        # Numarul de categorii
        cursor.execute("""
            SELECT COUNT(DISTINCT category)
            FROM products
        """)

        categories = cursor.fetchone()[0]

        # Produse din fiecare categorie
        cursor.execute("""
            SELECT category, COUNT(*)
            FROM products
            GROUP BY category
            ORDER BY COUNT(*) DESC
        """)

        category_data = cursor.fetchall()

        # Ultima sincronizare
        cursor.execute("""
            SELECT value FROM metadata
            WHERE key = 'last_sync'
        """)

        result = cursor.fetchone()

        last_sync = result[0] if result else "Not recorded"

    max_count = max(
        (item[1] for item in category_data),
        default=1
    )

    return render_template(
        "index.html",
        produse=produse,
        total=total,
        average=average,
        stock=stock,
        categories=categories,
        category_data=category_data,
        max_count=max_count,
        last_sync=last_sync
    )


# Butonul pentru actualizarea API-ului
@app.route("/sync", methods=["POST"])
def sync():

    try:
        sync_products()
        return redirect(url_for("index", status="success"))

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error
    ):
        return redirect(url_for("index", status="error"))


if __name__ == "__main__":

    init_db()

    try:
        sync_products()

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error
    ):
        print("API unavailable. Using saved data.")

    app.run(debug=False)