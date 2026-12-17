"""Lapisan data (SQLite) Baefee POS: pengguna, produk, penjualan, laporan."""
import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta

from core.config import DB_PATH

DEFAULT_SETTINGS = {
    "store_name": "baefee",
    "tagline": "Angkringan Kopi",
    "address": "Jl. Contoh No. 1, Medan",
    "phone": "0812-3456-7890",
    "tax_percent": "0",
    "footer": "Terima kasih, sampai jumpa lagi!",
    "low_stock": "10",
}

# (nama, kategori, harga jual, harga modal, stok)
SEED_PRODUCTS = [
    ("Kopi Hitam", "Kopi", 5000, 2000, 60),
    ("Kopi Tubruk", "Kopi", 6000, 2500, 50),
    ("Kopi Susu", "Kopi", 8000, 3500, 50),
    ("Kopi Joss Arang", "Kopi", 8000, 3500, 40),
    ("Es Kopi Susu Gula Aren", "Kopi", 12000, 5500, 45),
    ("Americano", "Kopi", 10000, 4000, 40),
    ("Teh Manis Panas", "Minuman", 3000, 1000, 60),
    ("Es Teh Manis", "Minuman", 4000, 1500, 60),
    ("Wedang Jahe", "Minuman", 6000, 2500, 40),
    ("Susu Jahe", "Minuman", 8000, 3500, 35),
    ("Nasi Kucing Teri", "Makanan", 4000, 2200, 40),
    ("Nasi Kucing Oseng Tempe", "Makanan", 4000, 2200, 40),
    ("Mie Instan Telur", "Makanan", 12000, 6500, 30),
    ("Roti Bakar Cokelat", "Makanan", 10000, 5000, 30),
    ("Sate Usus", "Camilan", 2000, 1000, 80),
    ("Sate Telur Puyuh", "Camilan", 3000, 1500, 60),
    ("Tahu Isi", "Camilan", 2000, 800, 60),
    ("Tempe Mendoan", "Camilan", 2000, 800, 60),
    ("Pisang Goreng", "Camilan", 3000, 1200, 50),
]


def ean13_check_digit(code12: str) -> str:
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(code12))
    return str((10 - total % 10) % 10)


class Database:
    def __init__(self, path: str = DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_schema()
        self._seed()

    # ------------------------------------------------------------------ setup
    def _create_schema(self):
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'kasir',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                barcode TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Umum',
                price INTEGER NOT NULL DEFAULT 0,
                cost INTEGER NOT NULL DEFAULT 0,
                stock INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_no TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL,
                cashier TEXT NOT NULL,
                subtotal INTEGER NOT NULL,
                discount INTEGER NOT NULL DEFAULT 0,
                tax INTEGER NOT NULL DEFAULT 0,
                total INTEGER NOT NULL,
                paid INTEGER NOT NULL,
                change_amount INTEGER NOT NULL DEFAULT 0,
                method TEXT NOT NULL DEFAULT 'Tunai'
            );
            CREATE TABLE IF NOT EXISTS sale_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                product_id INTEGER,
                name TEXT NOT NULL,
                barcode TEXT,
                price INTEGER NOT NULL,
                cost INTEGER NOT NULL DEFAULT 0,
                qty INTEGER NOT NULL,
                subtotal INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def _seed(self):
        for k, v in DEFAULT_SETTINGS.items():
            self.conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
        if self.conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            now = self._now()
            for i, (name, cat, price, cost, stock) in enumerate(SEED_PRODUCTS, start=1):
                code12 = f"8991000{i:05d}"
                self.conn.execute(
                    "INSERT INTO products(barcode, name, category, price, cost, stock, created_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (code12 + ean13_check_digit(code12), name, cat, price, cost, stock, now),
                )
        self.conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # --------------------------------------------------------------- settings
    def get_settings(self) -> dict:
        rows = self.conn.execute("SELECT key, value FROM settings").fetchall()
        data = dict(DEFAULT_SETTINGS)
        data.update({r["key"]: r["value"] for r in rows})
        return data

    def save_settings(self, values: dict):
        for k, v in values.items():
            self.conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
        self.conn.commit()

    # ------------------------------------------------------------------ users
    @staticmethod
    def _hash(password: str, salt_hex: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000).hex()

    def count_users(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def create_user(self, username: str, full_name: str, password: str) -> dict:
        """Pengguna pertama otomatis menjadi admin, berikutnya kasir."""
        username = username.strip().lower()
        role = "admin" if self.count_users() == 0 else "kasir"
        salt = secrets.token_hex(16)
        try:
            self.conn.execute(
                "INSERT INTO users(username, full_name, password_hash, salt, role, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (username, full_name.strip(), self._hash(password, salt), salt, role, self._now()))
        except sqlite3.IntegrityError:
            raise ValueError("Username sudah digunakan.")
        self.conn.commit()
        return self.get_user_by_username(username)

    def get_user_by_username(self, username: str):
        r = self.conn.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        return dict(r) if r else None

    def authenticate(self, username: str, password: str):
        user = self.get_user_by_username(username)
        if not user:
            return None
        candidate = self._hash(password, user["salt"])
        return user if hmac.compare_digest(candidate, user["password_hash"]) else None

    def change_password(self, user_id: int, old: str, new: str) -> bool:
        r = self.conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not r or not hmac.compare_digest(self._hash(old, r["salt"]), r["password_hash"]):
            return False
        salt = secrets.token_hex(16)
        self.conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?",
                          (self._hash(new, salt), salt, user_id))
        self.conn.commit()
        return True

    def list_users(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT id, username, full_name, role, created_at FROM users ORDER BY id")]

    def set_role(self, user_id: int, role: str):
        self.conn.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
        self.conn.commit()

    def delete_user(self, user_id: int):
        self.conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        self.conn.commit()

    def count_admins(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]

    # --------------------------------------------------------------- products
    def categories(self):
        return [r[0] for r in self.conn.execute(
            "SELECT category FROM products GROUP BY category ORDER BY MIN(id)")]

    def list_products(self, search: str = "", category: str = None):
        sql, params = "SELECT * FROM products WHERE 1=1", []
        if search:
            sql += " AND (name LIKE ? OR barcode LIKE ?)"
            params += [f"%{search}%", f"%{search}%"]
        if category and category != "Semua":
            sql += " AND category=?"
            params.append(category)
        sql += " ORDER BY id"
        return [dict(r) for r in self.conn.execute(sql, params)]

    def get_product(self, product_id: int):
        r = self.conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
        return dict(r) if r else None

    def get_by_barcode(self, barcode: str):
        r = self.conn.execute("SELECT * FROM products WHERE barcode=?", (barcode.strip(),)).fetchone()
        return dict(r) if r else None

    def generate_barcode(self) -> str:
        while True:
            code12 = "899" + "".join(secrets.choice("0123456789") for _ in range(9))
            code = code12 + ean13_check_digit(code12)
            if not self.get_by_barcode(code):
                return code

    def add_product(self, barcode, name, category, price, cost, stock):
        try:
            self.conn.execute(
                "INSERT INTO products(barcode, name, category, price, cost, stock, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (barcode.strip(), name.strip(), category.strip() or "Umum",
                 int(price), int(cost), int(stock), self._now()))
        except sqlite3.IntegrityError:
            raise ValueError("Barcode sudah digunakan produk lain.")
        self.conn.commit()

    def update_product(self, product_id, barcode, name, category, price, cost, stock):
        try:
            self.conn.execute(
                "UPDATE products SET barcode=?, name=?, category=?, price=?, cost=?, stock=? WHERE id=?",
                (barcode.strip(), name.strip(), category.strip() or "Umum",
                 int(price), int(cost), int(stock), product_id))
        except sqlite3.IntegrityError:
            raise ValueError("Barcode sudah digunakan produk lain.")
        self.conn.commit()

    def delete_product(self, product_id: int):
        self.conn.execute("DELETE FROM products WHERE id=?", (product_id,))
        self.conn.commit()

    def low_stock(self, threshold: int = None, limit: int = 8):
        if threshold is None:
            threshold = int(self.get_settings().get("low_stock", 10))
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM products WHERE stock <= ? ORDER BY stock, name LIMIT ?", (threshold, limit))]

    # ------------------------------------------------------------------ sales
    @staticmethod
    def calc_totals(items, discount: int, tax_percent: float) -> dict:
        subtotal = sum(i["price"] * i["qty"] for i in items)
        discount = max(0, min(int(discount), subtotal))
        tax = round((subtotal - discount) * float(tax_percent) / 100)
        return {"subtotal": subtotal, "discount": discount, "tax": tax,
                "total": subtotal - discount + tax}

    def _next_invoice(self, cur, now: datetime) -> str:
        prefix = "BF-" + now.strftime("%y%m%d") + "-"
        n = cur.execute("SELECT COUNT(*) FROM sales WHERE invoice_no LIKE ?", (prefix + "%",)).fetchone()[0]
        return f"{prefix}{n + 1:04d}"

    def create_sale(self, cashier: str, items, discount: int, tax_percent: float,
                    paid: int, method: str) -> dict:
        if not items:
            raise ValueError("Keranjang masih kosong.")
        t = self.calc_totals(items, discount, tax_percent)
        if paid < t["total"]:
            raise ValueError("Uang yang dibayarkan kurang.")
        cur = self.conn.cursor()
        try:
            for it in items:
                row = cur.execute("SELECT name, stock FROM products WHERE id=?", (it["id"],)).fetchone()
                if row is None:
                    raise ValueError(f"Produk '{it['name']}' sudah tidak tersedia.")
                if row["stock"] < it["qty"]:
                    raise ValueError(f"Stok '{row['name']}' tidak cukup (sisa {row['stock']}).")
            now = datetime.now()
            invoice = self._next_invoice(cur, now)
            cur.execute(
                "INSERT INTO sales(invoice_no, created_at, cashier, subtotal, discount, tax, total, "
                "paid, change_amount, method) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (invoice, now.strftime("%Y-%m-%d %H:%M:%S"), cashier, t["subtotal"], t["discount"],
                 t["tax"], t["total"], paid, paid - t["total"], method))
            sale_id = cur.lastrowid
            for it in items:
                cur.execute(
                    "INSERT INTO sale_items(sale_id, product_id, name, barcode, price, cost, qty, subtotal) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (sale_id, it["id"], it["name"], it.get("barcode", ""), it["price"],
                     it.get("cost", 0), it["qty"], it["price"] * it["qty"]))
                cur.execute("UPDATE products SET stock = stock - ? WHERE id=?", (it["qty"], it["id"]))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return self.get_sale(sale_id)

    def get_sale(self, sale_id: int):
        r = self.conn.execute("SELECT * FROM sales WHERE id=?", (sale_id,)).fetchone()
        if not r:
            return None
        sale = dict(r)
        sale["items"] = [dict(i) for i in self.conn.execute(
            "SELECT * FROM sale_items WHERE sale_id=? ORDER BY id", (sale_id,))]
        return sale

    def list_sales(self, start: str, end: str, search: str = ""):
        sql = ("SELECT * FROM sales WHERE date(created_at) BETWEEN ? AND ?")
        params = [start, end]
        if search:
            sql += " AND (invoice_no LIKE ? OR cashier LIKE ?)"
            params += [f"%{search}%", f"%{search}%"]
        sql += " ORDER BY id DESC"
        return [dict(r) for r in self.conn.execute(sql, params)]

    def recent_sales(self, limit: int = 6):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM sales ORDER BY id DESC LIMIT ?", (limit,))]

    # ---------------------------------------------------------------- reports
    def summary(self, start: str, end: str) -> dict:
        r = self.conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(total),0) revenue, COALESCE(SUM(discount),0) disc "
            "FROM sales WHERE date(created_at) BETWEEN ? AND ?", (start, end)).fetchone()
        r2 = self.conn.execute(
            "SELECT COALESCE(SUM(si.qty),0) qty, COALESCE(SUM((si.price - si.cost) * si.qty),0) gp "
            "FROM sale_items si JOIN sales s ON s.id = si.sale_id "
            "WHERE date(s.created_at) BETWEEN ? AND ?", (start, end)).fetchone()
        return {"transactions": r["n"], "revenue": r["revenue"], "items": r2["qty"],
                "profit": r2["gp"] - r["disc"]}

    def daily_totals(self, days: int = 7):
        today = datetime.now().date()
        start = today - timedelta(days=days - 1)
        rows = self.conn.execute(
            "SELECT date(created_at) d, SUM(total) t FROM sales WHERE date(created_at) >= ? GROUP BY d",
            (start.isoformat(),)).fetchall()
        lookup = {r["d"]: r["t"] for r in rows}
        out = []
        for i in range(days):
            d = start + timedelta(days=i)
            out.append((d, lookup.get(d.isoformat(), 0)))
        return out

    def product_report(self, start: str, end: str, limit: int = None):
        sql = ("SELECT si.name, SUM(si.qty) qty, SUM(si.subtotal) revenue, "
               "SUM((si.price - si.cost) * si.qty) profit "
               "FROM sale_items si JOIN sales s ON s.id = si.sale_id "
               "WHERE date(s.created_at) BETWEEN ? AND ? GROUP BY si.name ORDER BY qty DESC, revenue DESC")
        params = [start, end]
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return [dict(r) for r in self.conn.execute(sql, params)]

    def close(self):
        self.conn.close()
