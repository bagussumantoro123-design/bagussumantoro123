import sys, os, re, csv, json, sqlite3, hashlib, secrets
from datetime import datetime
from urllib.parse import quote
from PySide6.QtCore import Qt, QTimer, QUrl, QObject
from PySide6.QtGui import QFont, QPixmap, QPainter, QColor, QPainterPath
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QLineEdit, QFrame, QScrollArea, QMessageBox, QDialog,
    QFormLayout, QSpinBox, QComboBox, QTextEdit, QStackedWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QSplitter, QListWidget, QListWidgetItem,
    QCheckBox, QProgressBar, QFileDialog, QSizePolicy
)
from shiboken6 import isValid

# ───────────────────────── Konfigurasi & tema ─────────────────────────
RED, RED_DARK, RED_SOFT = "#D71920", "#B51219", "#FDECEC"
INK, MUTED, BG, WHITE, LINE = "#222831", "#6B7280", "#F4F5F7", "#FFFFFF", "#E7E9EE"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "gramedia_local.db")
CACHE_DIR = os.path.join(BASE_DIR, "cache_foto")

ORDER_STATUSES = ["Pesanan diterima", "Pembayaran diverifikasi", "Sedang diproses", "Sedang dikemas",
                  "Diserahkan ke kurir", "Dalam perjalanan", "Tiba di kota tujuan",
                  "Sedang diantar kurir", "Pesanan selesai", "Dibatalkan"]
COURIER_STATUSES = ("Diserahkan ke kurir", "Dalam perjalanan", "Tiba di kota tujuan", "Sedang diantar kurir")
FINAL_STATUSES = ("Pesanan selesai", "Dibatalkan")
CANCELLABLE = ("Pesanan diterima", "Pembayaran diverifikasi", "Sedang diproses")
NON_BOOK = ("Stationery", "Bags", "Toys")
CATEGORIES = ["Novel", "Pengembangan Diri", "Bisnis", "English Books", "IT", "Stationery", "Bags", "Toys"]
SHIPPING = {"Hemat (3-5 hari)": 9000, "Reguler (2-3 hari)": 15000, "Express (1 hari)": 30000}
PAYMENTS = ["Transfer Bank BCA", "Transfer Bank Mandiri", "GoPay", "OVO", "COD (Bayar di tempat)"]
CHAT_STAFF = {"toko": "admin", "kurir": "courier"}
CHAT_LABEL = {"toko": "Toko Gramedia", "kurir": "Kurir"}
STATUS_COLORS = {"Pesanan diterima": "#2563EB", "Pembayaran diverifikasi": "#0891B2", "Sedang diproses": "#D97706",
                 "Sedang dikemas": "#D97706", "Diserahkan ke kurir": "#7C3AED", "Dalam perjalanan": "#7C3AED",
                 "Tiba di kota tujuan": "#7C3AED", "Sedang diantar kurir": "#7C3AED",
                 "Pesanan selesai": "#16A34A", "Dibatalkan": "#DC2626"}


def rupiah(n):
    return "Rp" + f"{int(n):,}".replace(",", ".")


def order_no(oid):
    return f"ORD-{int(oid):05d}"


def now():
    return datetime.now().strftime("%d-%m-%Y %H:%M")


def status_color(s):
    return STATUS_COLORS.get(s, "#475569")


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
    return salt, digest


def initials(name):
    p = [x for x in (name or "?").split() if x]
    return (p[0][0] + (p[1][0] if len(p) > 1 else "")).upper() if p else "?"


# ───────────────────────── Database ─────────────────────────
class StoreDB:
    def __init__(self):
        self.conn = sqlite3.connect(DB_FILE)
        self.conn.row_factory = sqlite3.Row
        self.setup()

    def q(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.conn.execute(sql, args).fetchone()

    def run(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur

    def add_column(self, table, column, definition):
        cols = [r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")]
        if column not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def setup(self):
        c = self.conn.cursor()
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL, salt TEXT NOT NULL, password_hash TEXT NOT NULL,
            phone TEXT DEFAULT '', address TEXT DEFAULT '', role TEXT DEFAULT 'user', is_active INTEGER DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT NOT NULL,
            price INTEGER NOT NULL, old_price INTEGER DEFAULT 0, stock INTEGER DEFAULT 0,
            cover_color TEXT DEFAULT '#D8E5E7', cover_text TEXT DEFAULT '',
            description TEXT DEFAULT '', author TEXT DEFAULT '', publisher TEXT DEFAULT '', image_url TEXT DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL, total INTEGER NOT NULL, status TEXT NOT NULL,
            tracking TEXT UNIQUE NOT NULL, recipient TEXT NOT NULL, address TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS order_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
            product_id INTEGER, product_name TEXT NOT NULL, price INTEGER NOT NULL, qty INTEGER NOT NULL)""")
        c.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        c.execute("""CREATE TABLE IF NOT EXISTS tracking_events(
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, status TEXT NOT NULL,
            note TEXT DEFAULT '', actor TEXT DEFAULT '', created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS chat_messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL, channel TEXT NOT NULL,
            sender_role TEXT NOT NULL, sender_id INTEGER, message TEXT NOT NULL,
            created_at TEXT NOT NULL, is_read INTEGER DEFAULT 0)""")
        c.execute("CREATE TABLE IF NOT EXISTS wishlist(user_id INTEGER, product_id INTEGER, PRIMARY KEY(user_id,product_id))")
        c.execute("""CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, title TEXT NOT NULL,
            body TEXT DEFAULT '', created_at TEXT NOT NULL, is_read INTEGER DEFAULT 0)""")
        # Upgrade aman untuk database versi lama
        for col, df in [("description", "TEXT DEFAULT ''"), ("author", "TEXT DEFAULT ''"),
                        ("publisher", "TEXT DEFAULT ''"), ("image_url", "TEXT DEFAULT ''")]:
            self.add_column("products", col, df)
        self.add_column("users", "role", "TEXT DEFAULT 'user'")
        self.add_column("users", "is_active", "INTEGER DEFAULT 1")
        for col, df in [("payment", "TEXT DEFAULT ''"), ("shipping_name", "TEXT DEFAULT ''"),
                        ("shipping_cost", "INTEGER DEFAULT 0"), ("note", "TEXT DEFAULT ''"),
                        ("courier_id", "INTEGER")]:
            self.add_column("orders", col, df)
        self.conn.commit()

        if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            samples = [
                ("Laut Bercerita","Novel",98500,139000,24,"#D8E5E7","LAUT\nBERCERITA","Novel tentang kehilangan, ingatan, persahabatan, dan perjuangan sekelompok aktivis. Cerita emosional yang mengajak pembaca melihat sisi kemanusiaan di balik sejarah.","Leila S. Chudori","Kepustakaan Populer Gramedia"),
                ("Atomic Habits","Pengembangan Diri",89000,129000,30,"#D8D2BD","ATOMIC\nHABITS","Panduan praktis membangun kebiasaan baik melalui perubahan kecil yang konsisten. Cocok untuk pembaca yang ingin memperbaiki rutinitas dan produktivitas.","James Clear","Gramedia Pustaka Utama"),
                ("Filosofi Teras","Pengembangan Diri",72000,98000,18,"#E9D9B7","FILOSOFI\nTERAS","Pengantar filsafat Stoa dengan bahasa ringan dan contoh kehidupan sehari-hari untuk membantu mengelola emosi serta fokus pada hal yang bisa dikendalikan.","Henry Manampiring","Kompas"),
                ("Bumi","Novel",79000,109000,15,"#243C50","BUMI","Petualangan fantasi remaja yang memperkenalkan dunia paralel, persahabatan, dan keberanian. Bagian dari serial petualangan yang populer.","Tere Liye","Gramedia Pustaka Utama"),
                ("The Psychology of Money","Bisnis",95000,135000,20,"#E4C9A7","THE\nPSYCHOLOGY\nOF MONEY","Kumpulan cerita tentang cara manusia berpikir mengenai uang, risiko, kesuksesan, dan keputusan finansial.","Morgan Housel","Harriman House"),
                ("Berani Tidak Disukai","Pengembangan Diri",76000,108000,16,"#D9D4C7","BERANI\nTIDAK\nDISUKAI","Dialog tentang psikologi Adler yang membahas kebebasan, penerimaan diri, hubungan sosial, dan keberanian menjalani hidup sendiri.","Ichiro Kishimi & Fumitake Koga","Gramedia Pustaka Utama"),
                ("Daddy Long Legs","English Books",14700,49000,40,"#E8D7C0","DADDY\nLONG LEGS","Classic coming-of-age novel told through letters, following a young woman's education and personal growth.","Jean Webster","Public Domain Classics"),
                ("Dunia Sophie","Novel",118000,155000,14,"#CFE0D6","DUNIA\nSOPHIE","Novel filsafat yang membawa pembaca menjelajahi sejarah pemikiran lewat surat-surat misterius yang diterima seorang remaja.","Jostein Gaarder","Mizan"),
                ("Sapiens","Pengembangan Diri",135000,179000,22,"#E6D3B3","SAPIENS","Sejarah singkat umat manusia, dari zaman batu hingga era modern, dengan sudut pandang yang menantang.","Yuval Noah Harari","KPG"),
                ("Clean Code","IT",420000,520000,9,"#D6DEE8","CLEAN\nCODE","Panduan menulis kode yang bersih, mudah dibaca, dan mudah dirawat oleh seluruh anggota tim.","Robert C. Martin","Prentice Hall"),
                ("Agenda Executive Diary 2027","Stationery",103650,113900,50,"#C7C3B9","2027\nDIARY","Agenda untuk mencatat jadwal, target, dan catatan harian. Cocok untuk kebutuhan sekolah, kuliah, maupun pekerjaan.","-","Gramedia"),
                ("Estudee Origami Paper","Stationery",18800,0,60,"#E7B9C1","ORIGAMI\nPAPER","Kertas warna untuk kegiatan origami, kerajinan tangan, dan proyek kreatif.","-","Estudee"),
                ("Kukiko Keychain Plush","Toys",24500,49000,25,"#E8C8B9","KUKIKO","Gantungan kunci plush dengan desain lucu untuk aksesori tas atau koleksi.","-","Kukiko"),
                ("Eversac Backpack Junio","Bags",171600,429000,12,"#263B36","EVERSAC","Tas ransel untuk aktivitas harian dengan ruang penyimpanan praktis.","-","Eversac"),
            ]
            c.executemany("""INSERT INTO products(name,category,price,old_price,stock,cover_color,cover_text,description,author,publisher)
                VALUES(?,?,?,?,?,?,?,?,?,?)""", samples)
        for name, email, pw, role in [("Administrator", "admin@gramedia.local", "admin123", "admin"),
                                      ("Demo User", "demo@gramedia.local", "demo123", "user"),
                                      ("Kurir Gramedia", "kurir@gramedia.local", "kurir123", "courier")]:
            if c.execute("SELECT COUNT(*) FROM users WHERE email=?", (email,)).fetchone()[0] == 0:
                salt, digest = password_hash(pw)
                c.execute("INSERT INTO users(name,email,salt,password_hash,role) VALUES(?,?,?,?,?)", (name, email, salt, digest, role))
        self.conn.commit()

    # ── settings
    def setting(self, key, default=""):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def set_setting(self, key, value):
        self.run("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, value))

    # ── produk
    def products(self, keyword=""):
        if keyword:
            k = f"%{keyword}%"
            return self.q("SELECT * FROM products WHERE name LIKE ? OR category LIKE ? OR author LIKE ? OR publisher LIKE ? ORDER BY id DESC", (k, k, k, k))
        return self.q("SELECT * FROM products ORDER BY id DESC")

    def product(self, pid):
        return self.one("SELECT * FROM products WHERE id=?", (pid,))

    def save_product(self, data, pid=None):
        if pid:
            self.run("""UPDATE products SET name=?,category=?,price=?,old_price=?,stock=?,cover_color=?,cover_text=?,
                description=?,author=?,publisher=?,image_url=? WHERE id=?""", (*data, pid))
        else:
            self.run("""INSERT INTO products(name,category,price,old_price,stock,cover_color,cover_text,description,author,publisher,image_url)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""", data)

    def delete_product(self, pid):
        self.run("DELETE FROM products WHERE id=?", (pid,))
        self.run("DELETE FROM wishlist WHERE product_id=?", (pid,))

    # ── akun
    def register(self, name, email, password, phone=""):
        salt, digest = password_hash(password)
        try:
            self.run("INSERT INTO users(name,email,salt,password_hash,phone,role) VALUES(?,?,?,?,?,?)",
                     (name, email.lower(), salt, digest, phone, "user"))
            return True, "Akun berhasil dibuat."
        except sqlite3.IntegrityError:
            return False, "Email sudah digunakan. Gunakan email lain."

    def add_staff(self, name, email, password, role="courier", phone=""):
        salt, digest = password_hash(password)
        try:
            self.run("INSERT INTO users(name,email,salt,password_hash,phone,role) VALUES(?,?,?,?,?,?)",
                     (name, email.lower(), salt, digest, phone, role))
            return True, "Akun berhasil dibuat."
        except sqlite3.IntegrityError:
            return False, "Email sudah digunakan."

    def login(self, email, password):
        u = self.one("SELECT * FROM users WHERE email=?", (email.lower(),))
        if not u:
            return None, "Email belum terdaftar."
        _, digest = password_hash(password, u["salt"])
        if not secrets.compare_digest(digest, u["password_hash"]):
            return None, "Password salah."
        if not u["is_active"]:
            return None, "Akun dinonaktifkan. Hubungi admin."
        return u, ""

    def change_password(self, uid, old, new):
        u = self.one("SELECT * FROM users WHERE id=?", (uid,))
        _, d = password_hash(old, u["salt"])
        if not secrets.compare_digest(d, u["password_hash"]):
            return False
        salt, digest = password_hash(new)
        self.run("UPDATE users SET salt=?,password_hash=? WHERE id=?", (salt, digest, uid))
        return True

    def reset_password(self, uid, new):
        salt, digest = password_hash(new)
        self.run("UPDATE users SET salt=?,password_hash=? WHERE id=?", (salt, digest, uid))

    def update_profile(self, uid, name, phone, address):
        self.run("UPDATE users SET name=?,phone=?,address=? WHERE id=?", (name, phone, address, uid))
        return self.one("SELECT * FROM users WHERE id=?", (uid,))

    def couriers(self):
        return self.q("SELECT * FROM users WHERE role='courier' AND is_active=1 ORDER BY name")

    # ── pesanan & pelacakan
    ORDER_SELECT = "SELECT o.*,u.name AS customer,u.email AS email,u.phone AS phone FROM orders o JOIN users u ON u.id=o.user_id"

    def create_order(self, user, cart, address, payment, shipping, note=""):
        sub = sum(self.product(pid)["price"] * qty for pid, qty in cart.items())
        ship = SHIPPING.get(shipping, 0)
        tracking = "GRM" + datetime.now().strftime("%y%m%d") + secrets.token_hex(3).upper()
        cur = self.conn.cursor()
        cur.execute("""INSERT INTO orders(user_id,created_at,total,status,tracking,recipient,address,payment,shipping_name,shipping_cost,note)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (user["id"], now(), sub + ship, "Pesanan diterima", tracking,
                                              user["name"], address, payment, shipping, ship, note))
        oid = cur.lastrowid
        for pid, qty in cart.items():
            p = self.product(pid)
            cur.execute("INSERT INTO order_items(order_id,product_id,product_name,price,qty) VALUES(?,?,?,?,?)", (oid, pid, p["name"], p["price"], qty))
            cur.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, pid))
        cur.execute("INSERT INTO tracking_events(order_id,status,note,actor,created_at) VALUES(?,?,?,?,?)",
                    (oid, "Pesanan diterima", "Pesanan berhasil dibuat dan menunggu konfirmasi toko.", "Sistem", now()))
        self.conn.commit()
        self.notify(user["id"], f"Pesanan {order_no(oid)} dibuat", f"Nomor pelacakan: {tracking}")
        return tracking, oid

    def orders(self, uid=None):
        if uid is None:
            return self.q(self.ORDER_SELECT + " ORDER BY o.id DESC")
        return self.q(self.ORDER_SELECT + " WHERE o.user_id=? ORDER BY o.id DESC", (uid,))

    def order(self, oid):
        return self.one(self.ORDER_SELECT + " WHERE o.id=?", (oid,))

    def order_by_tracking(self, tracking):
        return self.one(self.ORDER_SELECT + " WHERE o.tracking=?", (tracking.strip().upper(),))

    def order_items(self, oid):
        return self.q("SELECT * FROM order_items WHERE order_id=?", (oid,))

    def events(self, oid):
        return self.q("SELECT * FROM tracking_events WHERE order_id=? ORDER BY id DESC", (oid,))

    def update_status(self, oid, status, note="", actor="Admin", courier_id=None):
        o = self.one("SELECT * FROM orders WHERE id=?", (oid,))
        if not o:
            return
        if status == "Dibatalkan" and o["status"] != "Dibatalkan":
            for it in self.order_items(oid):
                self.conn.execute("UPDATE products SET stock=stock+? WHERE id=?", (it["qty"], it["product_id"]))
        elif o["status"] == "Dibatalkan" and status != "Dibatalkan":
            for it in self.order_items(oid):
                self.conn.execute("UPDATE products SET stock=MAX(0,stock-?) WHERE id=?", (it["qty"], it["product_id"]))
        self.conn.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
        if courier_id:
            self.conn.execute("UPDATE orders SET courier_id=? WHERE id=?", (courier_id, oid))
        self.conn.execute("INSERT INTO tracking_events(order_id,status,note,actor,created_at) VALUES(?,?,?,?,?)",
                          (oid, status, note.strip(), actor, now()))
        self.conn.commit()
        self.notify(o["user_id"], f"{order_no(oid)}: {status}", note.strip() or "Status pesanan Anda diperbarui.")

    # ── favorit & notifikasi
    def fav_ids(self, uid):
        return {r["product_id"] for r in self.q("SELECT product_id FROM wishlist WHERE user_id=?", (uid,))}

    def toggle_fav(self, uid, pid):
        if self.one("SELECT 1 FROM wishlist WHERE user_id=? AND product_id=?", (uid, pid)):
            self.run("DELETE FROM wishlist WHERE user_id=? AND product_id=?", (uid, pid)); return False
        self.run("INSERT INTO wishlist(user_id,product_id) VALUES(?,?)", (uid, pid)); return True

    def notify(self, uid, title, body=""):
        self.run("INSERT INTO notifications(user_id,title,body,created_at) VALUES(?,?,?,?)", (uid, title, body, now()))

    def notifications(self, uid):
        return self.q("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 60", (uid,))

    def unread_notifs(self, uid):
        return self.one("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (uid,))["c"]

    def read_notifs(self, uid):
        self.run("UPDATE notifications SET is_read=1 WHERE user_id=?", (uid,))

    # ── chat
    def chat_messages(self, cid, channel):
        return self.q("SELECT * FROM chat_messages WHERE customer_id=? AND channel=? ORDER BY id", (cid, channel))

    def send_chat(self, cid, channel, role, sender_id, text):
        first = role == "user" and not self.one("SELECT 1 FROM chat_messages WHERE customer_id=? AND channel=?", (cid, channel))
        self.run("INSERT INTO chat_messages(customer_id,channel,sender_role,sender_id,message,created_at,is_read) VALUES(?,?,?,?,?,?,0)",
                 (cid, channel, role, sender_id, text, now()))
        if role != "user":
            self.notify(cid, f"Pesan baru dari {CHAT_LABEL[channel]}", text[:90])
        if first:
            self.run("INSERT INTO chat_messages(customer_id,channel,sender_role,sender_id,message,created_at,is_read) VALUES(?,?,?,?,?,?,1)",
                     (cid, channel, CHAT_STAFF[channel], None,
                      f"Halo! Terima kasih sudah menghubungi {CHAT_LABEL[channel]}. Pesan Anda sudah kami terima dan akan segera dibalas. (Balasan otomatis)", now()))

    def mark_chat_read(self, cid, channel, reader_is_customer):
        if reader_is_customer:
            self.run("UPDATE chat_messages SET is_read=1 WHERE customer_id=? AND channel=? AND sender_role!='user'", (cid, channel))
        else:
            self.run("UPDATE chat_messages SET is_read=1 WHERE customer_id=? AND channel=? AND sender_role='user'", (cid, channel))

    def unread_for_customer(self, cid, channel):
        return self.one("SELECT COUNT(*) c FROM chat_messages WHERE customer_id=? AND channel=? AND sender_role!='user' AND is_read=0", (cid, channel))["c"]

    def unread_for_staff(self, channel):
        return self.one("SELECT COUNT(*) c FROM chat_messages WHERE channel=? AND sender_role='user' AND is_read=0", (channel,))["c"]

    def chat_threads(self, channel):
        return self.q("""SELECT * FROM (SELECT u.id,u.name,u.email,
            (SELECT message FROM chat_messages m WHERE m.customer_id=u.id AND m.channel=:c ORDER BY m.id DESC LIMIT 1) AS last_msg,
            (SELECT created_at FROM chat_messages m WHERE m.customer_id=u.id AND m.channel=:c ORDER BY m.id DESC LIMIT 1) AS last_at,
            (SELECT MAX(id) FROM chat_messages m WHERE m.customer_id=u.id AND m.channel=:c) AS last_id,
            (SELECT COUNT(*) FROM chat_messages m WHERE m.customer_id=u.id AND m.channel=:c AND m.sender_role='user' AND m.is_read=0) AS unread
            FROM users u WHERE u.role='user') WHERE last_id IS NOT NULL ORDER BY last_id DESC""", {"c": channel})


# ───────────────────────── Foto produk dari website ─────────────────────────
class ImageService(QObject):
    """Mengunduh foto produk dari URL (atau mencari sampul buku di Open Library) lalu menyimpannya di cache_foto/."""
    def __init__(self):
        super().__init__()
        self.nam = QNetworkAccessManager(self)
        self.mem, self.pending = {}, {}
        os.makedirs(CACHE_DIR, exist_ok=True)

    def _req(self, url):
        r = QNetworkRequest(QUrl(url))
        r.setRawHeader(b"User-Agent", b"GramediaDesktop/2.0")
        r.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        r.setTransferTimeout(15000)
        return self.nam.get(r)

    def fetch_url(self, url, cb):
        if os.path.isfile(url):
            pm = QPixmap(url); cb(pm if not pm.isNull() else None, None); return
        rep = self._req(url)
        def done():
            ok = rep.error() == QNetworkReply.NetworkError.NoError
            data = bytes(rep.readAll()) if ok else b""
            rep.deleteLater()
            pm = QPixmap()
            if data and pm.loadFromData(data): cb(pm, data)
            else: cb(None, None)
        rep.finished.connect(done)

    def lookup_cover_url(self, title, author, cb):
        url = "https://openlibrary.org/search.json?limit=1&fields=cover_i&title=" + quote(title)
        a = (author or "").split("&")[0].strip()
        if a and a != "-": url += "&author=" + quote(a)
        rep = self._req(url)
        def done():
            res = None
            try:
                if rep.error() == QNetworkReply.NetworkError.NoError:
                    docs = json.loads(bytes(rep.readAll()).decode("utf-8", "ignore")).get("docs", [])
                    if docs and docs[0].get("cover_i"):
                        res = f"https://covers.openlibrary.org/b/id/{docs[0]['cover_i']}-L.jpg?default=false"
            except Exception:
                pass
            rep.deleteLater(); cb(res)
        rep.finished.connect(done)

    def get(self, product, cb):
        pid, url = product["id"], (product["image_url"] or "").strip()
        key = (pid, url)
        if key in self.mem: cb(self.mem[key]); return
        path = os.path.join(CACHE_DIR, f"{pid}_{hashlib.md5(url.encode()).hexdigest()[:8]}.img")
        if os.path.isfile(path):
            pm = QPixmap(path)
            if not pm.isNull(): self.mem[key] = pm; cb(pm); return
        if key in self.pending: self.pending[key].append(cb); return
        self.pending[key] = [cb]
        def finish(pm, data=None):
            self.mem[key] = pm
            if pm is not None and data:
                try:
                    with open(path, "wb") as f: f.write(data)
                except OSError: pass
            for f in self.pending.pop(key, []):
                try: f(pm)
                except RuntimeError: pass
        if url: self.fetch_url(url, finish)
        elif product["category"] in NON_BOOK: finish(None)
        else: self.lookup_cover_url(product["name"], product["author"], lambda u: self.fetch_url(u, finish) if u else finish(None))

    def clear(self):
        self.mem.clear()
        for f in os.listdir(CACHE_DIR):
            try: os.remove(os.path.join(CACHE_DIR, f))
            except OSError: pass


_IMAGES = None
def images():
    global _IMAGES
    if _IMAGES is None: _IMAGES = ImageService()
    return _IMAGES


# ───────────────────────── Helper UI ─────────────────────────
from PySide6.QtCore import QSize


def lbl(text="", style="", wrap=False, name=None):
    l = QLabel(text)
    if style: l.setStyleSheet(style)
    if name: l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def tint(color, alpha=0.12):
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{int(alpha*255)})"


def pill(text, color):
    return lbl(text, f"background:{tint(color)};color:{color};border-radius:10px;padding:3px 10px;font-weight:700;font-size:11px;")


def card(name="card"):
    f = QFrame(); f.setObjectName(name); return f


def clear_layout(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout(): clear_layout(it.layout())


def placeholder(p, w, h):
    pm = QPixmap(w, h)
    col = QColor(p["cover_color"] or "#D8E5E7")
    pm.fill(col if col.isValid() else QColor("#D8E5E7"))
    qp = QPainter(pm); qp.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = QFont("Segoe UI", max(9, w // 11)); f.setBold(True); qp.setFont(f)
    c0 = col if col.isValid() else QColor("#D8E5E7")
    qp.setPen(QColor("#FFFFFF") if (0.299 * c0.red() + 0.587 * c0.green() + 0.114 * c0.blue()) < 110 else QColor("#28323a"))
    qp.drawText(pm.rect().adjusted(12, 12, -12, -12), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), p["cover_text"] or p["name"])
    qp.end(); return pm


def fit_pixmap(pm, w, h, radius=8):
    out = QPixmap(w, h); out.fill(QColor("#F3F4F6"))
    sc = pm.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    qp = QPainter(out); qp.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath(); path.addRoundedRect(0, 0, w, h, radius, radius); qp.setClipPath(path)
    qp.drawPixmap((w - sc.width()) // 2, (h - sc.height()) // 2, sc); qp.end(); return out


class ImageLabel(QLabel):
    """Label foto produk: tampil placeholder dulu, lalu foto dari website saat selesai diunduh."""
    def __init__(self, product, w, h):
        super().__init__()
        self.w, self.h = w, h
        self.setFixedSize(w, h); self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setPixmap(fit_pixmap(placeholder(product, w, h), w, h))
        images().get(product, self._loaded)

    def _loaded(self, pm):
        if pm is not None and isValid(self):
            self.setPixmap(fit_pixmap(pm, self.w, self.h))


class ProductCard(QFrame):
    def __init__(self, p, app):
        super().__init__()
        self.p, self.app = p, app
        self.setObjectName("productCard"); self.setFixedWidth(214)
        v = QVBoxLayout(self); v.setContentsMargins(10, 10, 10, 12); v.setSpacing(6)
        img = ImageLabel(p, 192, 230); v.addWidget(img, 0, Qt.AlignmentFlag.AlignHCenter)
        if p["old_price"] > p["price"]:
            d = int(round((1 - p["price"] / p["old_price"]) * 100))
            b = lbl(f"-{d}%", name="discBadge", style=""); b.setParent(img); b.setFixedSize(46, 22)
            b.setAlignment(Qt.AlignmentFlag.AlignCenter); b.move(8, 8)
        self.heart = QPushButton("♥" if app.is_fav(p["id"]) else "♡", img)
        self.heart.setObjectName("heart"); self.heart.setFixedSize(30, 30); self.heart.move(192 - 38, 8)
        self.heart.setCursor(Qt.CursorShape.PointingHandCursor); self.heart.clicked.connect(self.toggle)
        cat = lbl((p["category"] or "").upper(), f"color:{RED};font-size:9px;font-weight:800;letter-spacing:1px;")
        v.addWidget(cat)
        name = lbl(p["name"], "font-size:13px;font-weight:800;", True); name.setMinimumHeight(36)
        name.setAlignment(Qt.AlignmentFlag.AlignTop); v.addWidget(name)
        v.addWidget(lbl(p["author"] if p["author"] not in ("", "-") else (p["publisher"] or ""), f"font-size:11px;color:{MUTED};"))
        v.addWidget(lbl(rupiah(p["price"]), f"font-size:16px;color:{RED};font-weight:900;"))
        if p["old_price"] > p["price"]:
            v.addWidget(lbl(f"<s>{rupiah(p['old_price'])}</s>", "font-size:11px;color:#9CA3AF;"))
        else:
            v.addWidget(lbl(" ", "font-size:11px;"))
        stock = p["stock"]
        v.addWidget(lbl("Stok habis" if stock <= 0 else (f"Sisa {stock} — segera habis" if stock <= 5 else f"Stok {stock}"),
                        f"font-size:10px;color:{'#DC2626' if stock <= 5 else '#16A34A'};font-weight:700;"))
        row = QHBoxLayout(); row.setSpacing(6)
        det = QPushButton("Detail"); det.setObjectName("outline"); det.clicked.connect(lambda: app.product_detail(p["id"]))
        add = QPushButton("+ Keranjang"); add.setObjectName("primary"); add.setEnabled(stock > 0)
        add.clicked.connect(lambda: app.add_cart(p["id"]))
        row.addWidget(det); row.addWidget(add, 1); v.addLayout(row)

    def toggle(self):
        r = self.app.toggle_fav(self.p["id"])
        if r is not None: self.heart.setText("♥" if r else "♡")


class ProductGrid(QWidget):
    """Grid produk responsif: jumlah kolom menyesuaikan lebar jendela."""
    def __init__(self, products, app, cw=214, gap=14):
        super().__init__()
        self.cw, self.gap, self.cols = cw, gap, 0
        self.cards = [ProductCard(p, app) for p in products]
        self.grid = QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(gap)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.relayout(1)

    def relayout(self, cols):
        if cols == self.cols: return
        self.cols = cols
        for c in self.cards: self.grid.removeWidget(c)
        for i, c in enumerate(self.cards): self.grid.addWidget(c, i // cols, i % cols)

    def resizeEvent(self, e):
        self.relayout(max(1, (self.width() + self.gap) // (self.cw + self.gap)))
        super().resizeEvent(e)


# ───────────────────────── Editor produk ─────────────────────────
class ProductEditor(QDialog):
    def __init__(self, product=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ubah Produk" if product else "Tambah Produk"); self.setMinimumWidth(640)
        outer = QHBoxLayout(self); outer.setSpacing(20); outer.setContentsMargins(22, 20, 22, 20)
        left = QVBoxLayout()
        self.preview = lbl("Pratinjau foto", f"background:#F3F4F6;color:{MUTED};border-radius:8px;", name="")
        self.preview.setFixedSize(170, 230); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.preview); left.addStretch(); outer.addLayout(left)
        f = QFormLayout(); f.setVerticalSpacing(9); outer.addLayout(f, 1)
        g = lambda k, d="": (product[k] if product and product[k] is not None else d)
        self.name = QLineEdit(g("name")); self.category = QComboBox(); self.category.setEditable(True); self.category.addItems(CATEGORIES)
        if product: self.category.setCurrentText(product["category"])
        self.price = QSpinBox(); self.price.setMaximum(999999999); self.price.setValue(g("price", 50000))
        self.old = QSpinBox(); self.old.setMaximum(999999999); self.old.setValue(g("old_price", 0))
        self.stock = QSpinBox(); self.stock.setMaximum(999999); self.stock.setValue(g("stock", 10))
        self.author = QLineEdit(g("author")); self.publisher = QLineEdit(g("publisher"))
        self.color = QLineEdit(g("cover_color", "#D8E5E7")); self.cover = QLineEdit(g("cover_text", "NAMA PRODUK"))
        self.url = QLineEdit(g("image_url")); self.url.setPlaceholderText("https://situs-foto.com/gambar.jpg (kosong = otomatis untuk buku)")
        self.description = QTextEdit(); self.description.setMaximumHeight(90); self.description.setPlainText(g("description"))
        for t, w in [("Nama produk", self.name), ("Kategori", self.category), ("Harga jual (Rp)", self.price),
                     ("Harga normal (Rp)", self.old), ("Stok", self.stock), ("Penulis / Merek", self.author),
                     ("Penerbit", self.publisher), ("Warna cover (hex)", self.color), ("Teks cover", self.cover)]:
            f.addRow(t, w)
        f.addRow("URL foto", self.url)
        r = QHBoxLayout(); b1 = QPushButton("Cari otomatis (Open Library)"); b1.setObjectName("outline")
        b2 = QPushButton("Pratinjau foto"); b2.setObjectName("outline"); r.addWidget(b1); r.addWidget(b2); f.addRow("", r)
        b1.clicked.connect(self.auto_find); b2.clicked.connect(self.show_preview)
        f.addRow("Deskripsi", self.description)
        save = QPushButton("SIMPAN PRODUK"); save.setObjectName("primary"); save.setMinimumHeight(40); save.clicked.connect(self.accept)
        f.addRow(save)
        if self.url.text().strip(): self.show_preview()

    def show_preview(self):
        u = self.url.text().strip()
        if not u: self.preview.setText("Belum ada URL foto"); return
        self.preview.setText("Memuat…")
        def cb(pm, _):
            if not isValid(self): return
            if pm is None: self.preview.setPixmap(QPixmap()); self.preview.setText("Foto gagal dimuat.\nPeriksa URL / internet.")
            else: self.preview.setPixmap(fit_pixmap(pm, 170, 230))
        images().fetch_url(u, cb)

    def auto_find(self):
        if not self.name.text().strip(): return
        self.preview.setText("Mencari sampul…")
        def cb(u):
            if not isValid(self): return
            if u: self.url.setText(u); self.show_preview()
            else: self.preview.setText("Sampul tidak ditemukan.\nIsi URL manual.")
        images().lookup_cover_url(self.name.text().strip(), self.author.text().strip(), cb)

    def values(self):
        return (self.name.text().strip(), self.category.currentText().strip(), self.price.value(), self.old.value(),
                self.stock.value(), self.color.text().strip() or "#D8E5E7", self.cover.text().strip(),
                self.description.toPlainText().strip(), self.author.text().strip(), self.publisher.text().strip(),
                self.url.text().strip())


# ───────────────────────── Login & Register ─────────────────────────
AUTH_QSS = f"""
QDialog{{background:white;}}
QFrame#authLeft{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #E8262D,stop:1 #8F0F15);}}
QFrame#authLeft QLabel{{color:white;background:transparent;}}
QFrame#authRight{{background:white;}}
QPushButton#seg{{border:0;border-bottom:3px solid transparent;padding:8px 20px;font-weight:800;color:#9CA3AF;background:transparent;font-size:15px;}}
QPushButton#seg:checked{{color:{RED};border-bottom:3px solid {RED};}}
QLabel#fieldLabel{{font-weight:700;font-size:12px;color:#444;}}
QLabel#err{{color:#B91C1C;background:#FEF2F2;border:1px solid #FECACA;border-radius:6px;padding:8px 10px;}}
QPushButton#chip{{background:#F3F4F6;color:#374151;border:0;border-radius:12px;padding:5px 12px;font-size:11px;font-weight:700;}}
QPushButton#chip:hover{{background:{RED_SOFT};color:{RED};}}
QPushButton#link{{background:transparent;border:0;color:{RED};font-weight:700;}}
QLineEdit{{border:1px solid #D1D5DB;border-radius:8px;padding:9px 11px;background:#FAFAFA;}}
QLineEdit:focus{{border:1px solid {RED};background:white;}}
"""


class AuthDialog(QDialog):
    def __init__(self, db, mode="login", parent=None):
        super().__init__(parent)
        self.db, self.user, self.mode = db, None, mode
        self.setWindowTitle("Gramedia"); self.setFixedSize(880, 640); self.setStyleSheet(AUTH_QSS)
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        left = QFrame(); left.setObjectName("authLeft"); left.setFixedWidth(340)
        lv = QVBoxLayout(left); lv.setContentsMargins(36, 42, 30, 30)
        lv.addWidget(lbl("gramedia", "font-size:38px;font-weight:900;letter-spacing:-2px;"))
        lv.addSpacing(26)
        lv.addWidget(lbl("Temukan buku &\nproduk favoritmu.", "font-size:25px;font-weight:800;"))
        lv.addSpacing(8)
        lv.addWidget(lbl("Belanja mudah, pesanan terpantau, dan bantuan selalu ada.", "font-size:12px;color:#FFD9DA;", True))
        lv.addSpacing(26)
        for t in ["Pelacakan pesanan real-time", "Chat langsung dengan toko & kurir", "Simpan produk favorit", "Promo & diskon setiap hari"]:
            lv.addWidget(lbl("✓  " + t, "font-size:13px;font-weight:600;")); lv.addSpacing(6)
        lv.addStretch(); lv.addWidget(lbl("© Gramedia Desktop — aplikasi lokal", "font-size:10px;color:#FFB8BA;"))
        root.addWidget(left)

        right = QFrame(); right.setObjectName("authRight"); rv = QVBoxLayout(right)
        rv.setContentsMargins(46, 30, 46, 24); rv.setSpacing(10); root.addWidget(right, 1); rv.addStretch(1)
        seg = QHBoxLayout(); seg.setSpacing(0)
        self.t_login = QPushButton("Masuk"); self.t_reg = QPushButton("Daftar")
        for b, m in ((self.t_login, "login"), (self.t_reg, "register")):
            b.setObjectName("seg"); b.setCheckable(True); b.setAutoDefault(False)
            b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(lambda _=False, mm=m: self.set_mode(mm)); seg.addWidget(b)
        seg.addStretch(); rv.addLayout(seg)
        self.title = lbl("", "font-size:24px;font-weight:900;color:#111;"); rv.addWidget(self.title)
        self.sub = lbl("", f"font-size:12px;color:{MUTED};", True); rv.addWidget(self.sub)

        def field(label, ph, secret=False):
            box = QWidget(); bl = QVBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(4)
            e = QLineEdit(); e.setPlaceholderText(ph); e.setMinimumHeight(40)
            if secret: e.setEchoMode(QLineEdit.EchoMode.Password)
            e.returnPressed.connect(self.submit)
            bl.addWidget(lbl(label, name="fieldLabel")); bl.addWidget(e); return box, e
        self.w_name, self.name = field("Nama lengkap", "Nama sesuai identitas")
        self.w_email, self.email = field("Email", "nama@email.com")
        self.w_phone, self.phone = field("Nomor telepon", "08xxxxxxxxxx")
        self.w_pass, self.password = field("Password", "Minimal 6 karakter", True)
        self.w_conf, self.confirm = field("Konfirmasi password", "Ulangi password", True)
        for w in (self.w_name, self.w_email, self.w_phone): rv.addWidget(w)
        prow = QHBoxLayout(); prow.setSpacing(12); prow.addWidget(self.w_pass); prow.addWidget(self.w_conf); rv.addLayout(prow)
        self.strength = lbl("", "font-size:11px;"); rv.addWidget(self.strength)
        self.password.textChanged.connect(self.check_strength)
        self.show_pw = QCheckBox("Tampilkan password"); self.show_pw.toggled.connect(self.toggle_pw); rv.addWidget(self.show_pw)
        self.err = lbl("", name="err", wrap=True); self.err.hide(); rv.addWidget(self.err)
        self.submit_btn = QPushButton(); self.submit_btn.setObjectName("primary"); self.submit_btn.setMinimumHeight(46)
        self.submit_btn.setDefault(True); self.submit_btn.clicked.connect(self.submit); rv.addWidget(self.submit_btn)
        self.demo = QWidget(); dl = QHBoxLayout(self.demo); dl.setContentsMargins(0, 4, 0, 0); dl.setSpacing(6)
        dl.addWidget(lbl("Coba cepat:", f"font-size:11px;color:{MUTED};"))
        for t, e, p in [("Pelanggan", "demo@gramedia.local", "demo123"), ("Admin", "admin@gramedia.local", "admin123"), ("Kurir", "kurir@gramedia.local", "kurir123")]:
            b = QPushButton(t); b.setObjectName("chip"); b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, ee=e, pp=p: (self.email.setText(ee), self.password.setText(pp))); dl.addWidget(b)
        dl.addStretch(); rv.addWidget(self.demo)
        rv.addStretch()
        self.set_mode(mode)

    def toggle_pw(self, on):
        m = QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password
        self.password.setEchoMode(m); self.confirm.setEchoMode(m)

    def check_strength(self, text):
        if self.mode != "register" or not text: self.strength.setText(""); return
        score = sum([len(text) >= 8, bool(re.search(r"[A-Z]", text)), bool(re.search(r"\d", text)), bool(re.search(r"[^\w\s]", text))])
        label, col = [("Lemah", "#DC2626"), ("Lemah", "#DC2626"), ("Cukup", "#D97706"), ("Kuat", "#16A34A"), ("Sangat kuat", "#15803D")][score]
        self.strength.setText(f"Kekuatan password: <b style='color:{col}'>{label}</b>")

    def set_mode(self, mode):
        self.mode = mode; reg = mode == "register"
        self.t_login.setChecked(not reg); self.t_reg.setChecked(reg)
        for w in (self.w_name, self.w_phone, self.w_conf): w.setVisible(reg)
        self.demo.setVisible(not reg); self.strength.setVisible(reg)
        self.title.setText("Buat akun baru" if reg else "Selamat datang kembali!")
        self.sub.setText("Daftar gratis untuk menyimpan keranjang, favorit, dan melacak pesananmu." if reg else "Masuk untuk melanjutkan belanja, melihat pesanan, dan chat dengan toko.")
        self.submit_btn.setText("BUAT AKUN" if reg else "MASUK")
        self.err.hide(); self.check_strength(self.password.text())

    def fail(self, msg):
        self.err.setText(msg); self.err.show()

    def submit(self):
        email, pw = self.email.text().strip(), self.password.text()
        reg = self.mode == "register"
        if not email or not pw or (reg and not self.name.text().strip()):
            return self.fail("Lengkapi semua kolom yang wajib diisi.")
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            return self.fail("Format email tidak valid.")
        if reg:
            if len(pw) < 6: return self.fail("Password minimal 6 karakter.")
            if pw != self.confirm.text(): return self.fail("Konfirmasi password tidak sama.")
            ok, msg = self.db.register(self.name.text().strip(), email, pw, self.phone.text().strip())
            if not ok: return self.fail(msg)
        user, msg = self.db.login(email, pw)
        if not user: return self.fail(msg)
        self.user = user; self.accept()


# ───────────────────────── Chat ─────────────────────────
class ChatPanel(QFrame):
    """Panel chat satu percakapan (pelanggan ↔ toko / kurir). Auto-refresh tiap 2,5 detik."""
    def __init__(self, db, customer, channel, my_role, my_id, title, subtitle="", quick=(), on_change=None):
        super().__init__()
        self.setObjectName("card")
        self.db, self.customer, self.channel, self.my_role, self.my_id = db, customer, channel, my_role, my_id
        self.on_change, self.sig = on_change, None
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        head = QFrame(); head.setObjectName("chatHead"); hl = QHBoxLayout(head); hl.setContentsMargins(16, 12, 16, 12)
        av = lbl(initials(title), f"background:{RED};color:white;border-radius:19px;font-weight:800;"); av.setFixedSize(38, 38); av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(av); col = QVBoxLayout(); col.setSpacing(0)
        col.addWidget(lbl(title, "font-weight:800;font-size:14px;")); col.addWidget(lbl("● " + (subtitle or "Online"), "color:#16A34A;font-size:11px;"))
        hl.addLayout(col); hl.addStretch(); v.addWidget(head)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.body = QWidget(); self.body.setObjectName("chatBody"); self.bl = QVBoxLayout(self.body)
        self.bl.setContentsMargins(16, 12, 16, 12); self.bl.setSpacing(6); self.bl.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.body); v.addWidget(self.scroll, 1)
        if quick:
            qr = QHBoxLayout(); qr.setContentsMargins(12, 6, 12, 0); qr.setSpacing(6)
            for t in quick:
                b = QPushButton(t); b.setObjectName("chip"); b.clicked.connect(lambda _=False, tt=t: self.send(tt)); qr.addWidget(b)
            qr.addStretch(); v.addLayout(qr)
        row = QHBoxLayout(); row.setContentsMargins(12, 10, 12, 12); row.setSpacing(8)
        self.entry = QLineEdit(); self.entry.setPlaceholderText("Tulis pesan…"); self.entry.setMinimumHeight(40); self.entry.returnPressed.connect(self.send)
        btn = QPushButton("KIRIM ➤"); btn.setObjectName("primary"); btn.setMinimumHeight(40); btn.clicked.connect(self.send)
        row.addWidget(self.entry, 1); row.addWidget(btn); v.addLayout(row)
        self.refresh()
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(2500)

    def refresh(self):
        msgs = self.db.chat_messages(self.customer["id"], self.channel)
        sig = (len(msgs), msgs[-1]["id"] if msgs else 0)
        self.db.mark_chat_read(self.customer["id"], self.channel, self.my_role == "user")
        if sig == self.sig: return
        self.sig = sig; clear_layout(self.bl)
        if not msgs:
            self.bl.addWidget(lbl("Belum ada pesan. Mulai percakapan dengan menulis pesan di bawah.", f"color:{MUTED};padding:30px;", True))
        last_day = None
        for m in msgs:
            day = m["created_at"][:10]
            if day != last_day:
                d = lbl(day, f"color:{MUTED};font-size:10px;background:#EEF0F3;border-radius:9px;padding:2px 10px;"); d.setAlignment(Qt.AlignmentFlag.AlignCenter)
                wrap = QHBoxLayout(); wrap.addStretch(); wrap.addWidget(d); wrap.addStretch(); self.bl.addLayout(wrap); last_day = day
            self.bubble(m)
        QTimer.singleShot(30, lambda: isValid(self) and self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))
        if self.on_change: self.on_change()

    def bubble(self, m):
        mine = m["sender_role"] == self.my_role
        if m["sender_role"] == "user": who = "Anda" if self.my_role == "user" else self.customer["name"]
        else: who = "Anda" if mine else (CHAT_LABEL[self.channel] if self.my_role == "user" else "Staf")
        t = lbl(m["message"], name="bubbleMine" if mine else "bubbleOther", wrap=True)
        from PySide6.QtGui import QFontMetrics
        t.setMaximumWidth(430); t.setMinimumWidth(min(430, QFontMetrics(t.font()).horizontalAdvance(m["message"]) + 36)); t.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        meta = lbl(f"{who} • {m['created_at'][11:16]}", f"color:#9CA3AF;font-size:10px;")
        col = QVBoxLayout(); col.setSpacing(2); col.addWidget(t); col.addWidget(meta)
        meta.setAlignment(Qt.AlignmentFlag.AlignRight if mine else Qt.AlignmentFlag.AlignLeft)
        row = QHBoxLayout()
        if mine: row.addStretch()
        row.addLayout(col)
        if not mine: row.addStretch()
        self.bl.addLayout(row)

    def send(self, text=None):
        text = (text if isinstance(text, str) else self.entry.text()).strip()
        if not text: return
        self.db.send_chat(self.customer["id"], self.channel, self.my_role, self.my_id, text)
        self.entry.clear(); self.refresh()


class ChatInbox(QWidget):
    """Kotak masuk chat untuk admin (channel toko) dan kurir (channel kurir)."""
    def __init__(self, db, channel, staff, select=None, on_change=None):
        super().__init__()
        self.db, self.channel, self.staff, self.on_change = db, channel, staff, on_change
        self.current, self.sig = None, None
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(14)
        left = card(); lv = QVBoxLayout(left); lv.setContentsMargins(0, 0, 0, 0); left.setFixedWidth(300)
        lv.addWidget(lbl("Percakapan Pelanggan", "font-weight:800;font-size:14px;padding:14px 16px 8px;"))
        self.listw = QListWidget(); self.listw.setObjectName("threads"); self.listw.setFrameShape(QFrame.Shape.NoFrame)
        self.listw.currentItemChanged.connect(self.pick); lv.addWidget(self.listw, 1); lay.addWidget(left)
        self.holder = QVBoxLayout(); self.holder.setContentsMargins(0, 0, 0, 0); lay.addLayout(self.holder, 1)
        self.show_empty()
        self.reload(select); self.timer = QTimer(self); self.timer.timeout.connect(self.reload); self.timer.start(3000)

    def show_empty(self):
        clear_layout(self.holder)
        e = card(); el = QVBoxLayout(e)
        t = lbl("💬\nPilih percakapan di sebelah kiri untuk mulai membalas pesan pelanggan.", f"color:{MUTED};font-size:13px;", True); t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        el.addWidget(t); self.holder.addWidget(e)

    def reload(self, select=None):
        threads = self.db.chat_threads(self.channel)
        sig = tuple((t["id"], t["last_id"], t["unread"]) for t in threads)
        if sig == self.sig and select is None: return
        self.sig = sig; cur = select or self.current
        self.listw.blockSignals(True); self.listw.clear(); row_sel = None
        for i, t in enumerate(threads):
            n = f"   ● {t['unread']}" if t["unread"] else ""
            it = QListWidgetItem(f"{t['name']}{n}\n{(t['last_msg'] or '')[:42]}"); it.setData(Qt.ItemDataRole.UserRole, t["id"]); it.setSizeHint(QSize(0, 58))
            self.listw.addItem(it)
            if t["id"] == cur: row_sel = i
        if select and not any(t["id"] == select for t in threads):
            u = self.db.one("SELECT * FROM users WHERE id=?", (select,))
            if u:
                it = QListWidgetItem(f"{u['name']}\n(belum ada pesan)"); it.setData(Qt.ItemDataRole.UserRole, u["id"]); it.setSizeHint(QSize(0, 58))
                self.listw.insertItem(0, it); row_sel = 0
        if row_sel is not None: self.listw.setCurrentRow(row_sel)
        self.listw.blockSignals(False)
        if select and row_sel is not None: self.open(select)
        if self.on_change: self.on_change()

    def pick(self, item, _prev=None):
        if item: self.open(item.data(Qt.ItemDataRole.UserRole))

    def open(self, cid):
        if cid == self.current and self.holder.count() and isinstance(self.holder.itemAt(0).widget(), ChatPanel): return
        self.current = cid; u = self.db.one("SELECT * FROM users WHERE id=?", (cid,))
        clear_layout(self.holder)
        panel = ChatPanel(self.db, u, self.channel, self.staff["role"], self.staff["id"], u["name"], u["email"],
                          quick=("Terima kasih, pesanan sedang diproses.", "Mohon tunggu, sedang kami cek.", "Pesanan sudah dikirim ya."), on_change=self.on_change)
        self.holder.addWidget(panel)


# ───────────────────────── Pelacakan ─────────────────────────
def tracking_widget(db, order):
    w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(14)
    head = card(); hl = QHBoxLayout(head); hl.setContentsMargins(18, 14, 18, 14)
    c = QVBoxLayout(); c.setSpacing(2)
    c.addWidget(lbl(order_no(order["id"]), "font-size:20px;font-weight:900;"))
    c.addWidget(lbl(f"Nomor pelacakan: <b style='color:{RED}'>{order['tracking']}</b>"))
    hl.addLayout(c); hl.addStretch(); hl.addWidget(pill(order["status"], status_color(order["status"]))); lay.addWidget(head)
    events = db.events(order["id"]); steps = ORDER_STATUSES[:-1]
    if order["status"] == "Dibatalkan":
        lay.addWidget(lbl("✕  Pesanan ini dibatalkan.", "background:#FEF2F2;color:#B91C1C;border-radius:10px;padding:14px;font-weight:700;"))
    else:
        idx = 0
        for e in events:
            if e["status"] in steps: idx = steps.index(e["status"]); break
        if order["status"] in steps: idx = steps.index(order["status"])
        st = card(); sl = QHBoxLayout(st); sl.setContentsMargins(14, 18, 14, 14); sl.setSpacing(0)
        for i, s in enumerate(steps):
            col = QVBoxLayout(); col.setSpacing(6)
            done, cur = i < idx, i == idx
            dot = lbl("✓" if done else str(i + 1))
            dot.setFixedSize(28, 28); dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dot.setStyleSheet(f"border-radius:14px;font-weight:800;" + (f"background:{RED};color:white;" if done else
                              f"background:white;color:{RED};border:2px solid {RED};" if cur else "background:#E5E7EB;color:#9CA3AF;"))
            tx = lbl(s, f"font-size:10px;{'font-weight:800;color:#111;' if cur else 'color:#6B7280;'}", True); tx.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop); tx.setFixedWidth(74)
            col.addWidget(dot, 0, Qt.AlignmentFlag.AlignHCenter); col.addWidget(tx); sl.addLayout(col)
            if i < len(steps) - 1:
                vb = QVBoxLayout(); vb.addSpacing(13); ln = QFrame(); ln.setFixedHeight(3); ln.setStyleSheet(f"background:{RED if i < idx else '#E5E7EB'};")
                vb.addWidget(ln); vb.addStretch(); sl.addLayout(vb, 1)
        lay.addWidget(st)
    row = QHBoxLayout(); row.setSpacing(14)
    info = card(); il = QVBoxLayout(info); il.setContentsMargins(18, 14, 18, 14); il.setSpacing(5)
    il.addWidget(lbl("Informasi Pengiriman", "font-weight:900;font-size:13px;"))
    cour = db.one("SELECT name FROM users WHERE id=?", (order["courier_id"],)) if order["courier_id"] else None
    for k, v in [("Penerima", order["recipient"]), ("Alamat", order["address"]), ("Tanggal pesan", order["created_at"]),
                 ("Pembayaran", order["payment"] or "-"), ("Pengiriman", order["shipping_name"] or "-"),
                 ("Kurir", cour["name"] if cour else "Belum ditugaskan")]:
        il.addWidget(lbl(f"<span style='color:{MUTED}'>{k}:</span> {v}", wrap=True))
    il.addSpacing(6); il.addWidget(lbl("Barang", "font-weight:900;font-size:13px;"))
    for it in db.order_items(order["id"]): il.addWidget(lbl(f"• {it['product_name']} × {it['qty']} — {rupiah(it['price']*it['qty'])}", wrap=True))
    if order["shipping_cost"]: il.addWidget(lbl(f"• Ongkos kirim — {rupiah(order['shipping_cost'])}"))
    il.addWidget(lbl(f"Total: <b style='color:{RED}'>{rupiah(order['total'])}</b>", "font-size:14px;")); il.addStretch(); row.addWidget(info, 1)
    tl = card(); tv = QVBoxLayout(tl); tv.setContentsMargins(18, 14, 18, 14); tv.setSpacing(8)
    tv.addWidget(lbl("Riwayat Pelacakan", "font-weight:900;font-size:13px;"))
    for i, e in enumerate(events):
        r = QHBoxLayout(); r.setSpacing(10)
        r.addWidget(lbl("●", f"color:{RED if i == 0 else '#D1D5DB'};font-size:14px;"), 0, Qt.AlignmentFlag.AlignTop)
        cc = QVBoxLayout(); cc.setSpacing(1)
        cc.addWidget(lbl(e["status"], f"font-weight:800;{'color:'+RED if i == 0 else ''}"))
        if e["note"]: cc.addWidget(lbl(e["note"], f"color:#4B5563;font-size:12px;", True))
        cc.addWidget(lbl(f"{e['created_at']} • {e['actor']}", "color:#9CA3AF;font-size:10px;")); r.addLayout(cc, 1); tv.addLayout(r)
    tv.addStretch(); row.addWidget(tl, 1); lay.addLayout(row)
    return w


# ───────────────────────── Stylesheet aplikasi ─────────────────────────
from PySide6.QtWidgets import QMenu


def arrow_path():
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, "arrow.png")
    pm = QPixmap(12, 8); pm.fill(Qt.GlobalColor.transparent)
    qp = QPainter(pm); qp.setRenderHint(QPainter.RenderHint.Antialiasing)
    qp.setPen(QColor("#6B7280")); qp.drawLine(2, 2, 6, 6); qp.drawLine(6, 6, 10, 2); qp.end(); pm.save(path)
    return path.replace("\\", "/")


def app_qss():
    arrow = arrow_path()
    return f"""
QWidget{{font-family:'Segoe UI','Arial';font-size:13px;color:{INK};}}
QMainWindow,QDialog{{background:{BG};}}
QWidget#root{{background:{BG};}}
QLabel{{background:transparent;}}
QToolTip{{background:#111;color:white;border:0;padding:5px;}}
QFrame#card{{background:white;border:1px solid {LINE};border-radius:12px;}}
QFrame#productCard{{background:white;border:1px solid {LINE};border-radius:12px;}}
QFrame#productCard:hover{{border:1px solid {RED};}}
QLabel#discBadge{{background:{RED};color:white;border-radius:6px;font-weight:800;font-size:11px;}}
QPushButton#heart{{background:rgba(255,255,255,235);border:0;border-radius:15px;color:{RED};font-size:16px;}}
QFrame#topstrip{{background:#EEF0F3;}}
QFrame#header{{background:white;border-bottom:1px solid {LINE};}}
QFrame#navbar{{background:{RED};}}
QFrame#sidebar{{background:white;border-right:1px solid {LINE};}}
QFrame#banner{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1F3550,stop:1 #3B5F8C);border-radius:14px;}}
QFrame#chatHead{{background:white;border-bottom:1px solid {LINE};border-top-left-radius:12px;border-top-right-radius:12px;}}
QWidget#chatBody{{background:#F7F8FA;}}
QLabel#bubbleMine{{background:{RED};color:white;border-radius:14px;padding:9px 13px;}}
QLabel#bubbleOther{{background:white;color:{INK};border:1px solid {LINE};border-radius:14px;padding:9px 13px;}}
QLabel#toast{{background:#111827;color:white;border-radius:20px;padding:0 18px;font-weight:600;}}
QListWidget#threads{{background:transparent;outline:0;}}
QListWidget#threads::item{{padding:8px 14px;border-bottom:1px solid #F1F2F4;}}
QListWidget#threads::item:selected{{background:{RED_SOFT};color:{RED};}}
QListWidget#threads::item:hover{{background:#FAFAFA;}}
QLineEdit,QTextEdit,QComboBox,QSpinBox{{background:white;border:1px solid #D9DCE3;border-radius:8px;padding:8px 10px;color:{INK};selection-background-color:{RED};}}
QLineEdit:focus,QTextEdit:focus,QComboBox:focus,QSpinBox:focus{{border:1px solid {RED};}}
QLineEdit:read-only{{background:#F3F4F6;}}
QComboBox{{padding-right:26px;}}
QComboBox::drop-down{{subcontrol-origin:padding;subcontrol-position:center right;width:26px;border:0;}}
QComboBox::down-arrow{{image:url({arrow});width:12px;height:8px;}}
QComboBox QAbstractItemView{{background:white;border:1px solid {LINE};selection-background-color:{RED_SOFT};selection-color:{RED};outline:0;}}
QListWidget::item{{padding:6px 8px;border-bottom:1px solid #F1F2F4;}}
QPushButton{{font-weight:700;}}
QPushButton#primary{{background:{RED};color:white;border:0;border-radius:8px;padding:9px 14px;}}
QPushButton#primary:hover{{background:{RED_DARK};}}
QPushButton#primary:disabled{{background:#E5A3A6;}}
QPushButton#outline{{background:white;color:#333;border:1px solid #D9DCE3;border-radius:8px;padding:8px 12px;}}
QPushButton#outline:hover{{border:1px solid {RED};color:{RED};}}
QPushButton#danger{{background:white;color:#B91C1C;border:1px solid #FECACA;border-radius:8px;padding:8px 12px;}}
QPushButton#danger:hover{{background:#FEF2F2;}}
QPushButton#chip{{background:#F3F4F6;color:#374151;border:0;border-radius:13px;padding:6px 12px;font-size:11px;}}
QPushButton#chip:hover{{background:{RED_SOFT};color:{RED};}}
QPushButton#link{{background:transparent;border:0;color:{RED};}}
QPushButton#link:hover{{text-decoration:underline;}}
QPushButton#strip{{background:transparent;border:0;color:#6B7280;font-size:11px;font-weight:600;}}
QPushButton#strip:hover{{color:{RED};}}
QPushButton#hbtn{{background:white;border:1px solid {LINE};border-radius:10px;padding:9px 13px;}}
QPushButton#hbtn:hover{{border:1px solid {RED};color:{RED};}}
QPushButton#navtab{{background:transparent;color:white;border:0;font-weight:800;font-size:12px;padding:0 10px;}}
QPushButton#navtab:hover{{color:#FFE0E0;}}
QPushButton#side{{text-align:left;background:transparent;border:0;border-radius:8px;padding:9px 12px;color:#4B5563;font-weight:600;}}
QPushButton#side:hover{{background:#FFF5F5;color:{RED};}}
QPushButton#side:checked{{background:{RED_SOFT};color:{RED};font-weight:800;}}
QTableWidget{{background:white;border:1px solid {LINE};border-radius:10px;alternate-background-color:#FAFAFB;gridline-color:#F0F1F3;}}
QTableWidget::item{{padding:6px;}}
QTableWidget::item:selected{{background:{RED_SOFT};color:{INK};}}
QHeaderView::section{{background:#F5F6F8;padding:10px 8px;border:0;border-bottom:1px solid {LINE};font-weight:800;color:#4B5563;font-size:11px;}}
QProgressBar{{background:#EEF0F3;border:0;border-radius:5px;max-height:10px;}}
QProgressBar::chunk{{background:{RED};border-radius:5px;}}
QScrollArea{{border:0;background:transparent;}}
QScrollBar:vertical{{background:transparent;width:10px;margin:2px;}}
QScrollBar::handle:vertical{{background:#CBD0D8;border-radius:4px;min-height:30px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
QScrollBar:horizontal{{background:transparent;height:10px;margin:2px;}}
QScrollBar::handle:horizontal{{background:#CBD0D8;border-radius:4px;min-width:30px;}}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{{width:0;}}
QMenu{{background:white;border:1px solid {LINE};padding:6px;}}
QMenu::item{{padding:8px 22px;border-radius:6px;}}
QMenu::item:selected{{background:{RED_SOFT};color:{RED};}}
"""


def fill_table(t, rows, status_col=None):
    t.setRowCount(0)
    for vals in rows:
        r = t.rowCount(); t.insertRow(r)
        for c, v in enumerate(vals):
            it = QTableWidgetItem(str(v))
            if c == status_col:
                it.setForeground(QColor(status_color(str(v)))); f = it.font(); f.setBold(True); it.setFont(f)
            t.setItem(r, c, it)


def sel_text(t, col=0):
    r = t.currentRow()
    return t.item(r, col).text() if r >= 0 and t.item(r, col) else None


CAT_NAME = {"Tas & Aksesori": "Bags", "Mainan": "Toys"}


def cat_filter(label):
    if label == "Semua": return lambda p: True
    if label == "Promo": return lambda p: p["old_price"] > p["price"]
    if label == "Buku": return lambda p: p["category"] not in NON_BOOK
    name = CAT_NAME.get(label, label).lower()
    return lambda p: (p["category"] or "").lower() == name


# ───────────────────────── Checkout ─────────────────────────
class CheckoutDialog(QDialog):
    def __init__(self, db, user, cart, parent=None):
        super().__init__(parent)
        self.db, self.cart = db, cart
        self.setWindowTitle("Checkout"); self.setMinimumWidth(540)
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(12)
        v.addWidget(lbl("Checkout Pesanan", "font-size:20px;font-weight:900;"))
        box = card(); bl = QVBoxLayout(box); bl.setContentsMargins(14, 12, 14, 12); bl.setSpacing(4)
        self.sub = 0
        for pid, qty in cart.items():
            p = db.product(pid); self.sub += p["price"] * qty
            bl.addWidget(lbl(f"{p['name']} × {qty}  —  <b>{rupiah(p['price']*qty)}</b>", wrap=True))
        v.addWidget(box)
        f = QFormLayout(); f.setVerticalSpacing(9)
        self.address = QTextEdit(); self.address.setPlainText(user["address"]); self.address.setMaximumHeight(80)
        self.payment = QComboBox(); self.payment.addItems(PAYMENTS)
        self.ship = QComboBox()
        for k, c in SHIPPING.items(): self.ship.addItem(f"{k} — {rupiah(c)}", k)
        self.ship.setCurrentIndex(1); self.note = QLineEdit(); self.note.setPlaceholderText("Catatan untuk penjual / kurir (opsional)")
        f.addRow("Alamat kirim", self.address); f.addRow("Pembayaran", self.payment); f.addRow("Pengiriman", self.ship); f.addRow("Catatan", self.note)
        v.addLayout(f)
        self.total = lbl("", f"font-size:18px;font-weight:900;color:{RED};"); v.addWidget(self.total)
        self.ship.currentIndexChanged.connect(self.upd); self.upd()
        ok = QPushButton("BUAT PESANAN"); ok.setObjectName("primary"); ok.setMinimumHeight(44); ok.clicked.connect(self.check); v.addWidget(ok)

    def upd(self):
        c = SHIPPING[self.ship.currentData()]
        self.total.setText(f"Total bayar: {rupiah(self.sub + c)}   <span style='font-size:11px;color:{MUTED};font-weight:600'>(barang {rupiah(self.sub)} + ongkir {rupiah(c)})</span>")

    def check(self):
        if not self.address.toPlainText().strip():
            QMessageBox.warning(self, "Alamat", "Alamat pengiriman wajib diisi."); return
        self.accept()

    def values(self):
        return self.address.toPlainText().strip(), self.payment.currentText(), self.ship.currentData(), self.note.text().strip()


# ───────────────────────── Aplikasi utama ─────────────────────────
class GramediaApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = StoreDB(); self.user = None; self.cart = {}; self.favs = set()
        self.nav_buttons, self.base_text = {}, {}
        self.setWindowTitle("Gramedia | Toko Buku Online"); self.resize(1380, 880); self.setMinimumSize(1000, 640)
        self.build_ui(); self.refresh_chrome(); self.render_home()
        self.poll = QTimer(self); self.poll.timeout.connect(self.update_badges); self.poll.start(4000)

    # ── kerangka
    def build_ui(self):
        central = QWidget(); central.setObjectName("root"); self.setCentralWidget(central)
        root = QVBoxLayout(central); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        self.topstrip = QFrame(); self.topstrip.setObjectName("topstrip"); self.topstrip.setFixedHeight(30)
        tl = QHBoxLayout(self.topstrip); tl.setContentsMargins(24, 0, 24, 0)
        tl.addWidget(lbl("Gratis konsultasi buku  •  Pelacakan real-time  •  Chat toko & kurir", f"font-size:11px;color:{MUTED};")); tl.addStretch()
        for t, fn in [("Pusat Bantuan", lambda: self.help_page()), ("Lacak Pesanan", lambda: self.track_page()), ("Chat Toko", lambda: self.chat_page("toko"))]:
            b = QPushButton(t); b.setObjectName("strip"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(fn); tl.addWidget(b)
        root.addWidget(self.topstrip)

        header = QFrame(); header.setObjectName("header"); header.setFixedHeight(70)
        hl = QHBoxLayout(header); hl.setContentsMargins(20, 0, 20, 0); hl.setSpacing(10)
        self.menu_btn = QPushButton("☰"); self.menu_btn.setObjectName("hbtn"); self.menu_btn.setToolTip("Tampilkan / sembunyikan menu")
        self.menu_btn.clicked.connect(lambda: self.side_scroll.setVisible(not self.side_scroll.isVisible())); hl.addWidget(self.menu_btn)
        logo = QPushButton("gramedia"); logo.setStyleSheet(f"QPushButton{{font-size:30px;font-weight:900;color:{RED};letter-spacing:-2px;background:transparent;border:0;padding:0 8px;}}")
        logo.setCursor(Qt.CursorShape.PointingHandCursor); logo.clicked.connect(self.go_home); hl.addWidget(logo)
        self.search_box = QWidget(); sbl = QHBoxLayout(self.search_box); sbl.setContentsMargins(0, 0, 0, 0); sbl.setSpacing(6)
        self.search_cat = QComboBox(); self.search_cat.addItems(["Semua Kategori"] + CATEGORIES); self.search_cat.setMinimumHeight(42); self.search_cat.setFixedWidth(170)
        self.search = QLineEdit(); self.search.setPlaceholderText("Cari judul buku, penulis, penerbit, alat tulis, mainan…"); self.search.setMinimumHeight(42)
        self.search.returnPressed.connect(self.search_products)
        sb = QPushButton("CARI"); sb.setObjectName("primary"); sb.setMinimumHeight(42); sb.setFixedWidth(80); sb.clicked.connect(self.search_products)
        sbl.addWidget(self.search_cat); sbl.addWidget(self.search, 1); sbl.addWidget(sb); hl.addWidget(self.search_box, 1)
        hl.addStretch(0)
        mk = lambda txt, fn, tip: (lambda b: (b.setObjectName("hbtn"), b.setToolTip(tip), b.clicked.connect(fn), b.setCursor(Qt.CursorShape.PointingHandCursor), hl.addWidget(b), b)[-1])(QPushButton(txt))
        self.btn_fav = mk("♡", lambda: self.favorites_page(), "Favorit")
        self.btn_notif = mk("🔔", lambda: self.notifications_page(), "Notifikasi")
        self.btn_chat = mk("💬", lambda: self.chat_page("toko"), "Chat")
        self.btn_cart = mk("🛒 Keranjang (0)", lambda: self.cart_page(), "Keranjang")
        self.account_btn = mk("Masuk / Daftar", self.account_action, "Akun")
        root.addWidget(header)

        self.nav = QFrame(); self.nav.setObjectName("navbar"); self.nav.setFixedHeight(42)
        nl = QHBoxLayout(self.nav); nl.setContentsMargins(20, 0, 20, 0); nl.setSpacing(6)
        for t, fn in [("BERANDA", self.go_home), ("BUKU", lambda: self.show_category("Buku")), ("NOVEL", lambda: self.show_category("Novel")),
                      ("PENGEMBANGAN DIRI", lambda: self.show_category("Pengembangan Diri")), ("BISNIS", lambda: self.show_category("Bisnis")),
                      ("STATIONERY", lambda: self.show_category("Stationery")), ("TAS & MAINAN", lambda: self.show_category("Tas & Aksesori")),
                      ("PROMO", lambda: self.show_category("Promo")), ("LACAK PESANAN", lambda: self.track_page())]:
            b = QPushButton(t.replace("&", "&&")); b.setObjectName("navtab"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(fn); nl.addWidget(b)
        nl.addStretch(); root.addWidget(self.nav)

        body = QHBoxLayout(); body.setSpacing(0); root.addLayout(body, 1)
        self.side_scroll = QScrollArea(); self.side_scroll.setWidgetResizable(True); self.side_scroll.setFixedWidth(246)
        self.side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar = QFrame(); self.sidebar.setObjectName("sidebar"); self.side_layout = QVBoxLayout(self.sidebar)
        self.side_layout.setContentsMargins(12, 14, 12, 14); self.side_layout.setSpacing(3)
        self.side_scroll.setWidget(self.sidebar); self.side_scroll.setStyleSheet("QScrollArea{border:0;background:white;}")
        body.addWidget(self.side_scroll)
        self.stack = QStackedWidget(); body.addWidget(self.stack, 1)

    # ── sidebar per peran
    def side_title(self, text):
        self.side_layout.addWidget(lbl(text, f"font-size:10px;font-weight:800;color:#9CA3AF;padding:12px 8px 4px;letter-spacing:1px;"))

    def side_item(self, label, icon, fn, key=None):
        key = key or label
        b = QPushButton(f"{icon}   {label}".replace("&", "&&")); b.setObjectName("side"); b.setCheckable(True); b.setMinimumHeight(38)
        b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(lambda _=False: fn())
        self.side_layout.addWidget(b); self.nav_buttons[key] = b; self.base_text[key] = f"{icon}   {label}"

    def refresh_chrome(self):
        role = self.user["role"] if self.user else "guest"
        staff = role in ("admin", "courier")
        for w in (self.topstrip, self.nav, self.search_box, self.btn_fav, self.btn_notif, self.btn_chat, self.btn_cart):
            w.setVisible(not staff)
        self.account_btn.setText((("👤 " + self.user["name"].split()[0]) if self.user else "Masuk / Daftar"))
        self.favs = self.db.fav_ids(self.user["id"]) if role == "user" else set()
        clear_layout(self.side_layout); self.nav_buttons, self.base_text = {}, {}
        cat = lambda l: (lambda: self.show_category(l))
        if role == "admin":
            self.side_title("ADMINISTRATOR")
            for l, i, fn in [("Dashboard", "▥", self.admin_dashboard), ("Manajemen Produk", "▦", self.manage_products),
                             ("Manajemen Pesanan", "▤", self.manage_orders), ("Pelacakan Barang", "⌖", self.manage_tracking),
                             ("Chat Pelanggan", "💬", self.admin_chat), ("Manajemen Pengguna", "♙", self.manage_users),
                             ("Pengaturan Toko", "⚙", self.settings_page)]:
                self.side_item(l, i, fn)
            self.side_title("LAINNYA"); self.side_item("Lihat Katalog Toko", "⌂", self.render_home); self.side_item("Profil Saya", "☺", self.profile_page)
        elif role == "courier":
            self.side_title("KURIR")
            self.side_item("Tugas Pengiriman", "🚚", self.courier_tasks); self.side_item("Chat Pelanggan", "💬", self.courier_chat)
            self.side_title("LAINNYA"); self.side_item("Profil Saya", "☺", self.profile_page)
        else:
            self.side_title("MENU UTAMA")
            self.side_item("Beranda", "⌂", self.render_home)
            for l, i in [("Semua", "▦"), ("Buku", "▤"), ("Novel", "❝"), ("Pengembangan Diri", "↗"), ("Bisnis", "＄"), ("English Books", "Ａ"),
                         ("IT", "⌨"), ("Stationery", "✎"), ("Tas & Aksesori", "◇"), ("Mainan", "☆"), ("Promo", "％")]:
                self.side_item("Semua Produk" if l == "Semua" else l, i, cat(l), key=l)
            self.side_title("AKUN & PESANAN")
            for l, i, fn in [("Keranjang", "🛒", self.cart_page), ("Favorit", "♡", self.favorites_page), ("Pesanan Saya", "▣", self.orders_page),
                             ("Lacak Pesanan", "⌖", self.track_page), ("Notifikasi", "🔔", self.notifications_page)]:
                self.side_item(l, i, fn)
            self.side_title("BANTUAN & CHAT")
            self.side_item("Chat Toko", "💬", lambda: self.chat_page("toko")); self.side_item("Chat Kurir", "🚚", lambda: self.chat_page("kurir"))
            self.side_item("Pusat Bantuan", "？", self.help_page); self.side_item("Profil Saya", "☺", self.profile_page)
        self.side_layout.addStretch()
        box = card(); bl = QVBoxLayout(box); bl.setContentsMargins(12, 10, 12, 10); bl.setSpacing(6)
        if self.user:
            bl.addWidget(lbl(f"<b>{self.user['name']}</b><br><span style='color:{MUTED};font-size:11px'>{ {'admin':'Administrator','courier':'Kurir','user':'Pelanggan'}[role] }</span>", wrap=True))
            out = QPushButton("Keluar"); out.setObjectName("outline"); out.clicked.connect(self.logout); bl.addWidget(out)
        else:
            bl.addWidget(lbl("Masuk untuk mengakses pesanan, chat, dan favorit.", f"color:{MUTED};font-size:11px;", True))
            b = QPushButton("MASUK / DAFTAR"); b.setObjectName("primary"); b.clicked.connect(self.login); bl.addWidget(b)
        self.side_layout.addWidget(box)
        self.update_badges()

    def badge(self, key, n):
        b = self.nav_buttons.get(key)
        if b is not None and isValid(b): b.setText((self.base_text[key] + (f"    ● {n}" if n else "")).replace("&&", "&").replace("&", "&&"))

    def update_badges(self):
        self.btn_cart.setText(f"🛒 Keranjang ({sum(self.cart.values())})")
        if not self.user: return
        uid, role = self.user["id"], self.user["role"]
        if role == "user":
            n, t, k = self.db.unread_notifs(uid), self.db.unread_for_customer(uid, "toko"), self.db.unread_for_customer(uid, "kurir")
            self.btn_notif.setText(f"🔔 {n}" if n else "🔔"); self.btn_chat.setText(f"💬 {t + k}" if t + k else "💬")
            self.btn_fav.setText(f"♥ {len(self.favs)}" if self.favs else "♡")
            self.badge("Notifikasi", n); self.badge("Chat Toko", t); self.badge("Chat Kurir", k); self.badge("Keranjang", sum(self.cart.values()))
        elif role == "admin":
            self.badge("Chat Pelanggan", self.db.unread_for_staff("toko"))
            self.badge("Manajemen Pesanan", self.db.one("SELECT COUNT(*) c FROM orders WHERE status='Pesanan diterima'")["c"])
        elif role == "courier":
            self.badge("Chat Pelanggan", self.db.unread_for_staff("kurir"))
            self.badge("Tugas Pengiriman", self.db.one("SELECT COUNT(*) c FROM orders WHERE status IN ('Diserahkan ke kurir','Dalam perjalanan','Tiba di kota tujuan','Sedang diantar kurir') AND courier_id IS NULL")["c"])

    # ── util halaman
    def toast(self, text):
        cw = self.centralWidget()
        if not hasattr(self, "_toast"):
            self._toast = QLabel(cw); self._toast.setObjectName("toast"); self._toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._toast_timer = QTimer(self); self._toast_timer.setSingleShot(True); self._toast_timer.timeout.connect(self._toast.hide)
        t = self._toast; t.setText(text); t.adjustSize(); t.resize(t.width() + 36, 42)
        t.move((cw.width() - t.width()) // 2, cw.height() - 90); t.raise_(); t.show(); self._toast_timer.start(2300)

    def new_page(self):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(26, 22, 26, 28); lay.setSpacing(16); return w, lay

    def page_head(self, lay, title, sub="", right=None):
        row = QHBoxLayout(); col = QVBoxLayout(); col.setSpacing(2)
        col.addWidget(lbl(title, "font-size:23px;font-weight:900;"))
        if sub: col.addWidget(lbl(sub, f"font-size:12px;color:{MUTED};", True))
        row.addLayout(col, 1)
        if right is not None: row.addWidget(right)
        lay.addLayout(row)

    def section(self, lay, title, sub="", more=None):
        row = QHBoxLayout(); col = QVBoxLayout(); col.setSpacing(0)
        col.addWidget(lbl(title, "font-size:18px;font-weight:900;"))
        if sub: col.addWidget(lbl(sub, f"font-size:11px;color:{MUTED};"))
        row.addLayout(col); row.addStretch()
        if more:
            b = QPushButton("Lihat semua →"); b.setObjectName("link"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(lambda: self.show_category(more)); row.addWidget(b)
        lay.addLayout(row)

    def open_page(self, key, widget, scroll=True):
        w = widget
        if scroll:
            w = QScrollArea(); w.setWidgetResizable(True); w.setFrameShape(QFrame.Shape.NoFrame); w.setWidget(widget)
            w.viewport().setAutoFillBackground(False); widget.setAutoFillBackground(False)
            w.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        old = self.stack.currentWidget()
        self.stack.addWidget(w); self.stack.setCurrentWidget(w)
        if old is not None: self.stack.removeWidget(old); old.deleteLater()
        for k, b in self.nav_buttons.items(): b.setChecked(k == key)

    def stat_card(self, title, value, hint="", color=RED):
        c = card(); v = QVBoxLayout(c); v.setContentsMargins(16, 13, 16, 13); v.setSpacing(2)
        v.addWidget(lbl(title, f"color:{MUTED};font-size:11px;font-weight:700;"))
        v.addWidget(lbl(str(value), f"color:{color};font-size:24px;font-weight:900;"))
        if hint: v.addWidget(lbl(hint, "color:#9CA3AF;font-size:10px;"))
        return c

    def make_table(self, headers, row_h=44):
        t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); t.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); t.setAlternatingRowColors(True)
        t.verticalHeader().setVisible(False); t.verticalHeader().setDefaultSectionSize(row_h); t.setShowGrid(False); t.setMinimumHeight(260)
        return t

    def is_staff(self): return bool(self.user and self.user["role"] in ("admin", "courier"))

    def require_user(self):
        if not self.user and not self.login(): return False
        if self.user["role"] != "user":
            QMessageBox.information(self, "Akun pelanggan", "Menu ini khusus akun pelanggan."); return False
        return True

    def require_role(self, role):
        if not self.user or self.user["role"] != role:
            QMessageBox.warning(self, "Akses ditolak", "Menu ini tidak tersedia untuk akun Anda."); return False
        return True

    # ── akun
    def login(self):
        d = AuthDialog(self.db, "login", self)
        if d.exec() != QDialog.DialogCode.Accepted or not d.user: return False
        self.user = d.user; self.refresh_chrome(); self.toast(f"Selamat datang, {self.user['name']}!")
        {"admin": self.admin_dashboard, "courier": self.courier_tasks}.get(self.user["role"], self.go_home if self.stack.count() == 0 else (lambda: None))()
        return True

    def logout(self):
        self.user = None; self.cart.clear(); self.refresh_chrome(); self.render_home(); self.toast("Anda telah keluar.")

    def account_action(self):
        if not self.user: self.login(); return
        m = QMenu(self)
        m.addAction("☺  Profil Saya", self.profile_page)
        if self.user["role"] == "user":
            m.addAction("▣  Pesanan Saya", self.orders_page); m.addAction("♡  Favorit", self.favorites_page)
        m.addSeparator(); m.addAction("Keluar", self.logout)
        m.exec(self.account_btn.mapToGlobal(self.account_btn.rect().bottomLeft()))

    def go_home(self):
        {"admin": self.admin_dashboard, "courier": self.courier_tasks}.get(self.user["role"] if self.user else "", self.render_home)()

    # ── beranda & katalog
    def render_home(self):
        page, lay = self.new_page()
        b = QFrame(); b.setObjectName("banner"); b.setMinimumHeight(200); bl = QHBoxLayout(b); bl.setContentsMargins(34, 24, 34, 24)
        c = QVBoxLayout(); c.setSpacing(8)
        c.addWidget(lbl("GRAMEDIA • SPECIAL PROMOTION", "color:#F4C96B;font-weight:900;letter-spacing:2px;font-size:11px;"))
        c.addWidget(lbl("YEAR END SALE\nWaktunya Borong Buku!", "color:white;font-size:30px;font-weight:900;"))
        c.addWidget(lbl("Diskon hingga 60% untuk bacaan favorit, stationery, dan banyak lagi.", "color:#DCE6F2;"))
        bt = QPushButton("BELANJA SEKARANG  →"); bt.setObjectName("primary"); bt.setFixedWidth(200); bt.setMinimumHeight(40); bt.clicked.connect(lambda: self.show_category("Promo")); c.addWidget(bt)
        bl.addLayout(c); bl.addStretch()
        art = lbl("BOOK\nYOUR\nNEXT\nSTORY", "background:#F3C85B;color:#1F3550;font-size:22px;font-weight:900;border-radius:10px;"); art.setFixedSize(150, 150); art.setAlignment(Qt.AlignmentFlag.AlignCenter); bl.addWidget(art)
        lay.addWidget(b)
        chips = QHBoxLayout(); chips.setSpacing(8)
        for t in ["Novel", "Pengembangan Diri", "Bisnis", "English Books", "IT", "Stationery", "Tas & Aksesori", "Mainan"]:
            x = QPushButton(t.replace("&", "&&")); x.setObjectName("outline"); x.setCursor(Qt.CursorShape.PointingHandCursor); x.clicked.connect(lambda _=False, tt=t: self.show_category(tt)); chips.addWidget(x)
        chips.addStretch(); lay.addLayout(chips)
        prods = self.db.products()
        for title, sub, items, more in [("Year End Sale", "Produk dengan harga spesial", [p for p in prods if p["old_price"] > p["price"]][:8], "Promo"),
                                        ("Buku Terlaris", "Pilihan bacaan favorit pelanggan", [p for p in prods if p["category"] in ("Novel", "Pengembangan Diri", "Bisnis")][:8], "Buku"),
                                        ("Rekomendasi Produk", "Temukan produk pilihan lainnya", prods[:8], "Semua")]:
            self.section(lay, title, sub, more); lay.addWidget(ProductGrid(items, self))
        sv = QHBoxLayout(); sv.setSpacing(12)
        for ic, t, s in [("🚚", "Pelacakan real-time", "Pantau pesanan dari toko sampai tiba"), ("💬", "Chat toko & kurir", "Tanya stok atau posisi paket"), ("🔒", "Pembayaran fleksibel", "Transfer, e-wallet, atau COD"), ("↩", "Retur mudah", "Barang rusak? Hubungi kami")]:
            x = card(); xl = QHBoxLayout(x); xl.setContentsMargins(14, 12, 14, 12)
            xl.addWidget(lbl(ic, "font-size:24px;")); cc = QVBoxLayout(); cc.setSpacing(0); cc.addWidget(lbl(t, "font-weight:800;")); cc.addWidget(lbl(s, f"font-size:11px;color:{MUTED};", True)); xl.addLayout(cc, 1); sv.addWidget(x)
        lay.addLayout(sv); lay.addStretch()
        self.open_page("Beranda", page)

    def catalog(self, key, title, sub, products):
        page, lay = self.new_page(); self.page_head(lay, title, sub)
        bar = QHBoxLayout(); sort = QComboBox(); sort.addItems(["Terbaru", "Harga terendah", "Harga tertinggi", "Diskon terbesar", "Stok terbanyak"])
        only = QCheckBox("Hanya yang tersedia"); bar.addWidget(lbl("Urutkan:")); bar.addWidget(sort); bar.addSpacing(10); bar.addWidget(only); bar.addStretch()
        cnt = lbl("", f"color:{MUTED};"); bar.addWidget(cnt); lay.addLayout(bar)
        holder = QVBoxLayout(); lay.addLayout(holder); lay.addStretch()
        disc = lambda p: (1 - p["price"] / p["old_price"]) if p["old_price"] > p["price"] else 0
        def render():
            clear_layout(holder); items = [p for p in products if p["stock"] > 0] if only.isChecked() else list(products)
            s = sort.currentText()
            if s == "Harga terendah": items.sort(key=lambda p: p["price"])
            elif s == "Harga tertinggi": items.sort(key=lambda p: -p["price"])
            elif s == "Diskon terbesar": items.sort(key=lambda p: -disc(p))
            elif s == "Stok terbanyak": items.sort(key=lambda p: -p["stock"])
            cnt.setText(f"{len(items)} produk")
            holder.addWidget(ProductGrid(items, self) if items else lbl("Tidak ada produk yang cocok.", f"color:{MUTED};padding:40px;"))
        sort.currentIndexChanged.connect(render); only.toggled.connect(render); render()
        self.open_page(key, page)

    def show_category(self, label):
        items = [p for p in self.db.products() if cat_filter(label)(p)]
        title = "Semua Produk" if label == "Semua" else label
        self.catalog(label, title, f"{len(items)} produk tersedia", items)

    def search_products(self):
        key, cat = self.search.text().strip(), self.search_cat.currentText()
        items = self.db.products(key)
        if cat != "Semua Kategori": items = [p for p in items if p["category"] == cat]
        self.catalog("", "Hasil Pencarian", f"{len(items)} produk untuk “{key}”" if key else f"{len(items)} produk", items)

    def product_detail(self, pid):
        p = self.db.product(pid)
        if not p: return
        d = QDialog(self); d.setWindowTitle(p["name"]); d.setMinimumWidth(800)
        outer = QHBoxLayout(d); outer.setContentsMargins(24, 22, 24, 22); outer.setSpacing(24)
        outer.addWidget(ImageLabel(p, 270, 370), 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout(); info.setSpacing(6)
        info.addWidget(lbl((p["category"] or "").upper(), f"color:{RED};font-size:11px;font-weight:900;letter-spacing:1px;"))
        info.addWidget(lbl(p["name"], "font-size:25px;font-weight:900;", True))
        info.addWidget(lbl(f"<span style='color:{MUTED}'>Penulis / Merek:</span> {p['author'] or '-'}"))
        info.addWidget(lbl(f"<span style='color:{MUTED}'>Penerbit:</span> {p['publisher'] or '-'}"))
        pr = QHBoxLayout(); pr.addWidget(lbl(rupiah(p["price"]), f"font-size:26px;color:{RED};font-weight:900;"))
        if p["old_price"] > p["price"]:
            pr.addWidget(lbl(f"<s>{rupiah(p['old_price'])}</s>", "color:#9CA3AF;")); pr.addWidget(pill(f"-{int(round((1-p['price']/p['old_price'])*100))}%", RED))
        pr.addStretch(); info.addLayout(pr)
        info.addWidget(lbl(f"Stok tersedia: <b>{p['stock']}</b>", f"color:{'#16A34A' if p['stock'] > 5 else '#DC2626'};"))
        info.addWidget(lbl("Deskripsi Produk", "font-weight:900;margin-top:8px;"))
        info.addWidget(lbl(p["description"] or "Deskripsi belum tersedia.", f"color:#4B5563;", True), 1)
        qr = QHBoxLayout(); qty = QSpinBox(); qty.setRange(1, max(1, p["stock"])); qty.setFixedWidth(90); qr.addWidget(lbl("Jumlah:")); qr.addWidget(qty); qr.addStretch(); info.addLayout(qr)
        add = QPushButton("TAMBAH KE KERANJANG"); add.setObjectName("primary"); add.setMinimumHeight(44); add.setEnabled(p["stock"] > 0)
        add.clicked.connect(lambda: (self.add_cart(pid, qty.value()), d.accept())); info.addWidget(add)
        r = QHBoxLayout(); fav = QPushButton("♡ Favorit"); fav.setObjectName("outline"); ask = QPushButton("💬 Tanya Toko"); ask.setObjectName("outline")
        fav.clicked.connect(lambda: self.toggle_fav(pid)); ask.clicked.connect(lambda: (d.accept(), self.chat_page("toko")))
        r.addWidget(fav); r.addWidget(ask); info.addLayout(r); outer.addLayout(info, 1); d.exec()

    # ── keranjang & favorit
    def is_fav(self, pid): return pid in self.favs

    def toggle_fav(self, pid):
        if not self.require_user(): return None
        on = self.db.toggle_fav(self.user["id"], pid)
        (self.favs.add if on else self.favs.discard)(pid); self.update_badges()
        self.toast("Ditambahkan ke favorit ♥" if on else "Dihapus dari favorit"); return on

    def add_cart(self, pid, qty=1):
        if self.is_staff(): self.toast("Akun staf tidak dapat berbelanja."); return
        p = self.db.product(pid)
        if not p or p["stock"] < self.cart.get(pid, 0) + qty:
            QMessageBox.warning(self, "Stok tidak cukup", "Jumlah di keranjang melebihi stok yang tersedia."); return
        self.cart[pid] = self.cart.get(pid, 0) + qty; self.update_badges(); self.toast(f"✓ {p['name']} masuk keranjang")

    def cart_page(self):
        if self.is_staff(): return
        page, lay = self.new_page(); self.page_head(lay, "Keranjang Belanja", f"{sum(self.cart.values())} barang di keranjang")
        items = [(self.db.product(pid), q) for pid, q in self.cart.items() if self.db.product(pid)]
        if not items:
            e = card(); el = QVBoxLayout(e); el.setContentsMargins(30, 40, 30, 40)
            t = lbl("🛒\nKeranjang masih kosong.", f"font-size:15px;color:{MUTED};"); t.setAlignment(Qt.AlignmentFlag.AlignCenter); el.addWidget(t)
            b = QPushButton("MULAI BELANJA"); b.setObjectName("primary"); b.setFixedWidth(200); b.clicked.connect(lambda: self.show_category("Semua")); el.addWidget(b, 0, Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(e); lay.addStretch(); self.open_page("Keranjang", page); return
        row = QHBoxLayout(); row.setSpacing(16); left = QVBoxLayout(); left.setSpacing(10)
        total = 0
        for p, q in items:
            total += p["price"] * q
            c = card(); cl = QHBoxLayout(c); cl.setContentsMargins(12, 12, 12, 12); cl.setSpacing(14)
            cl.addWidget(ImageLabel(p, 70, 96)); col = QVBoxLayout(); col.addWidget(lbl(p["name"], "font-weight:800;font-size:14px;", True))
            col.addWidget(lbl(f"{rupiah(p['price'])}  •  stok {p['stock']}", f"color:{MUTED};")); col.addStretch(); cl.addLayout(col, 1)
            sp = QSpinBox(); sp.setRange(1, max(1, p["stock"])); sp.setValue(q); sp.setFixedWidth(80)
            sp.valueChanged.connect(lambda val, pid=p["id"]: (self.cart.__setitem__(pid, val), self.update_badges(), QTimer.singleShot(0, self.cart_page)))
            cl.addWidget(sp); cl.addWidget(lbl(rupiah(p["price"] * q), f"font-weight:900;color:{RED};min-width:100px;"))
            rm = QPushButton("✕"); rm.setObjectName("danger"); rm.setToolTip("Hapus"); rm.clicked.connect(lambda _=False, pid=p["id"]: (self.cart.pop(pid, None), self.update_badges(), self.cart_page())); cl.addWidget(rm)
            left.addWidget(c)
        left.addStretch(); row.addLayout(left, 1)
        s = card(); s.setFixedWidth(320); sv = QVBoxLayout(s); sv.setContentsMargins(18, 16, 18, 16); sv.setSpacing(8)
        sv.addWidget(lbl("Ringkasan Belanja", "font-weight:900;font-size:15px;"))
        sv.addWidget(lbl(f"Subtotal ({sum(q for _, q in items)} barang): <b>{rupiah(total)}</b>")); sv.addWidget(lbl("Ongkos kirim dipilih saat checkout.", f"color:{MUTED};font-size:11px;"))
        sv.addWidget(lbl(f"Total: {rupiah(total)}", f"font-size:20px;font-weight:900;color:{RED};"))
        co = QPushButton("LANJUT CHECKOUT"); co.setObjectName("primary"); co.setMinimumHeight(44); co.clicked.connect(self.checkout); sv.addWidget(co)
        mo = QPushButton("Lanjut belanja"); mo.setObjectName("outline"); mo.clicked.connect(lambda: self.show_category("Semua")); sv.addWidget(mo)
        cl_ = QPushButton("Kosongkan keranjang"); cl_.setObjectName("danger"); cl_.clicked.connect(lambda: (self.cart.clear(), self.update_badges(), self.cart_page())); sv.addWidget(cl_)
        sv.addStretch(); row.addWidget(s, 0, Qt.AlignmentFlag.AlignTop); lay.addLayout(row); lay.addStretch()
        self.open_page("Keranjang", page)

    def checkout(self):
        if not self.require_user(): return
        if not self.cart: return
        for pid, qty in self.cart.items():
            p = self.db.product(pid)
            if not p or p["stock"] < qty: QMessageBox.warning(self, "Stok tidak cukup", f"Stok {p['name'] if p else 'produk'} tidak mencukupi."); return
        d = CheckoutDialog(self.db, self.user, self.cart, self)
        if d.exec() != QDialog.DialogCode.Accepted: return
        addr, pay, ship, note = d.values()
        if addr != self.user["address"]: self.user = self.db.update_profile(self.user["id"], self.user["name"], self.user["phone"], addr)
        tracking, oid = self.db.create_order(self.user, self.cart, addr, pay, ship, note)
        self.cart.clear(); self.update_badges()
        box = QMessageBox(self); box.setWindowTitle("Pesanan berhasil"); box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"Pesanan {order_no(oid)} berhasil dibuat!\nNomor pelacakan: {tracking}\n\nStatus akan diperbarui oleh toko & kurir.")
        track = box.addButton("Lacak Pesanan", QMessageBox.ButtonRole.AcceptRole); box.addButton("Tutup", QMessageBox.ButtonRole.RejectRole); box.exec()
        self.track_page(oid) if box.clickedButton() == track else self.orders_page()

    def favorites_page(self):
        if not self.require_user(): return
        items = [p for p in self.db.products() if p["id"] in self.favs]
        if not items:
            page, lay = self.new_page(); self.page_head(lay, "Favorit Saya", "Produk yang kamu simpan akan muncul di sini")
            lay.addWidget(lbl("♡  Belum ada favorit. Tekan ikon hati pada produk untuk menyimpannya.", f"color:{MUTED};padding:40px;")); lay.addStretch(); self.open_page("Favorit", page)
        else: self.catalog("Favorit", "Favorit Saya", f"{len(items)} produk tersimpan", items)

    # ── pesanan & pelacakan (pelanggan)
    def orders_page(self):
        if not self.require_user(): return
        page, lay = self.new_page(); self.page_head(lay, "Pesanan Saya", "Riwayat transaksi dan status pengiriman")
        flt = QComboBox(); flt.addItems(["Semua", "Sedang diproses", "Dalam pengiriman", "Selesai", "Dibatalkan"]); bar = QHBoxLayout(); bar.addWidget(lbl("Filter:")); bar.addWidget(flt); bar.addStretch(); lay.addLayout(bar)
        holder = QVBoxLayout(); holder.setSpacing(12); lay.addLayout(holder); lay.addStretch()
        def match(o):
            s, f = o["status"], flt.currentText()
            return (f == "Semua" or (f == "Sedang diproses" and s not in FINAL_STATUSES and s not in COURIER_STATUSES) or (f == "Dalam pengiriman" and s in COURIER_STATUSES) or (f == "Selesai" and s == "Pesanan selesai") or (f == "Dibatalkan" and s == "Dibatalkan"))
        def act(oid, status, note):
            self.db.update_status(oid, status, note, actor=self.user["name"]); self.orders_page()
        def rebuy(oid):
            for it in self.db.order_items(oid):
                p = self.db.product(it["product_id"])
                if p and p["stock"] > 0: self.cart[p["id"]] = min(p["stock"], self.cart.get(p["id"], 0) + it["qty"])
            self.update_badges(); self.cart_page()
        def render():
            clear_layout(holder); n = 0
            for o in self.db.orders(self.user["id"]):
                if not match(o): continue
                n += 1; c = card(); cv = QVBoxLayout(c); cv.setContentsMargins(16, 13, 16, 13); cv.setSpacing(6)
                h = QHBoxLayout(); h.addWidget(lbl(f"<b>{order_no(o['id'])}</b>  <span style='color:{MUTED}'>• {o['created_at']}</span>")); h.addStretch(); h.addWidget(pill(o["status"], status_color(o["status"]))); cv.addLayout(h)
                for it in self.db.order_items(o["id"]): cv.addWidget(lbl(f"• {it['product_name']} × {it['qty']}", "color:#4B5563;"))
                cv.addWidget(lbl(f"Resi: <b>{o['tracking']}</b>  •  Total: <b style='color:{RED}'>{rupiah(o['total'])}</b>"))
                r = QHBoxLayout(); r.setSpacing(8)
                b = QPushButton("⌖ Lacak Pesanan"); b.setObjectName("primary"); b.clicked.connect(lambda _=False, i=o["id"]: self.track_page(i)); r.addWidget(b)
                b = QPushButton("💬 Chat Toko"); b.setObjectName("outline"); b.clicked.connect(lambda: self.chat_page("toko")); r.addWidget(b)
                if o["status"] in COURIER_STATUSES:
                    b = QPushButton("🚚 Chat Kurir"); b.setObjectName("outline"); b.clicked.connect(lambda: self.chat_page("kurir")); r.addWidget(b)
                if o["status"] in ("Sedang diantar kurir", "Tiba di kota tujuan"):
                    b = QPushButton("✓ Pesanan Diterima"); b.setObjectName("outline"); b.clicked.connect(lambda _=False, i=o["id"]: act(i, "Pesanan selesai", "Pesanan dikonfirmasi diterima oleh pelanggan.")); r.addWidget(b)
                if o["status"] in CANCELLABLE:
                    b = QPushButton("Batalkan"); b.setObjectName("danger")
                    b.clicked.connect(lambda _=False, i=o["id"]: QMessageBox.question(self, "Batalkan pesanan", "Yakin membatalkan pesanan ini?") == QMessageBox.StandardButton.Yes and act(i, "Dibatalkan", "Dibatalkan oleh pelanggan.")); r.addWidget(b)
                if o["status"] in FINAL_STATUSES:
                    b = QPushButton("Beli lagi"); b.setObjectName("outline"); b.clicked.connect(lambda _=False, i=o["id"]: rebuy(i)); r.addWidget(b)
                r.addStretch(); cv.addLayout(r); holder.addWidget(c)
            if n == 0: holder.addWidget(lbl("Belum ada pesanan pada kategori ini.", f"color:{MUTED};padding:40px;"))
        flt.currentIndexChanged.connect(render); render(); self.open_page("Pesanan Saya", page)

    def track_page(self, order_id=None):
        if not self.require_user(): return
        page, lay = self.new_page(); self.page_head(lay, "Lacak Pesanan", "Masukkan nomor pelacakan atau pilih dari pesanan Anda")
        bar = card(); bl = QHBoxLayout(bar); bl.setContentsMargins(14, 12, 14, 12); bl.setSpacing(8)
        ent = QLineEdit(); ent.setPlaceholderText("Contoh: GRM261217AB12CD"); ent.setMinimumHeight(40)
        go = QPushButton("LACAK"); go.setObjectName("primary"); go.setMinimumHeight(40)
        mine = QComboBox(); mine.addItem("— Pilih pesanan saya —", None)
        for o in self.db.orders(self.user["id"]): mine.addItem(f"{order_no(o['id'])} • {o['status']}", o["id"])
        bl.addWidget(ent, 1); bl.addWidget(go); bl.addWidget(mine); lay.addWidget(bar)
        holder = QVBoxLayout(); lay.addLayout(holder); lay.addStretch()
        def show(o):
            clear_layout(holder)
            if not o or o["user_id"] != self.user["id"]:
                holder.addWidget(lbl("Pesanan tidak ditemukan untuk akun ini. Periksa kembali nomor pelacakan.", "background:#FEF2F2;color:#B91C1C;padding:14px;border-radius:10px;")); return
            holder.addWidget(tracking_widget(self.db, o))
        go.clicked.connect(lambda: show(self.db.order_by_tracking(ent.text()) if ent.text().strip() else None))
        ent.returnPressed.connect(go.click)
        mine.currentIndexChanged.connect(lambda: mine.currentData() and show(self.db.order(mine.currentData())))
        if order_id:
            i = mine.findData(order_id); mine.setCurrentIndex(max(i, 0)); show(self.db.order(order_id))
        self.open_page("Lacak Pesanan", page)

    def notifications_page(self):
        if not self.require_user(): return
        page, lay = self.new_page(); self.page_head(lay, "Notifikasi", "Pembaruan pesanan dan pesan dari toko / kurir")
        items = self.db.notifications(self.user["id"])
        if not items: lay.addWidget(lbl("🔔  Belum ada notifikasi.", f"color:{MUTED};padding:40px;"))
        for n in items:
            c = card(); cl = QVBoxLayout(c); cl.setContentsMargins(16, 11, 16, 11); cl.setSpacing(2)
            if not n["is_read"]: c.setStyleSheet(f"QFrame#card{{background:{RED_SOFT};border:1px solid #F8C9CB;border-radius:12px;}}")
            cl.addWidget(lbl(("● " if not n["is_read"] else "") + n["title"], "font-weight:800;")); cl.addWidget(lbl(n["body"], "color:#4B5563;", True)); cl.addWidget(lbl(n["created_at"], "color:#9CA3AF;font-size:10px;")); lay.addWidget(c)
        lay.addStretch(); self.db.read_notifs(self.user["id"]); self.open_page("Notifikasi", page); self.update_badges()

    def chat_page(self, channel):
        if not self.require_user(): return
        key = "Chat Toko" if channel == "toko" else "Chat Kurir"
        wrap = QWidget(); h = QHBoxLayout(wrap); h.setContentsMargins(26, 22, 26, 22); h.setSpacing(16)
        courier = None
        for o in self.db.orders(self.user["id"]):
            if o["courier_id"] and o["status"] not in FINAL_STATUSES: courier = self.db.one("SELECT name FROM users WHERE id=?", (o["courier_id"],)); break
        title = CHAT_LABEL[channel] if channel == "toko" or not courier else f"Kurir — {courier['name']}"
        quick = ("Apakah stok masih tersedia?", "Kapan pesanan saya dikirim?", "Bagaimana cara retur?") if channel == "toko" else ("Posisi paket sekarang di mana?", "Mohon antar sebelum sore ya", "Titip ke satpam / tetangga ya")
        panel = ChatPanel(self.db, self.user, channel, "user", self.user["id"], title, "Biasanya membalas dalam beberapa menit" if channel == "toko" else "Hubungi kurir untuk info pengantaran", quick, self.update_badges)
        h.addWidget(panel, 1)
        side = card(); side.setFixedWidth(280); sv = QVBoxLayout(side); sv.setContentsMargins(16, 14, 16, 14); sv.setSpacing(8)
        sv.addWidget(lbl("Pesanan Aktif Anda", "font-weight:900;font-size:14px;"))
        act = [o for o in self.db.orders(self.user["id"]) if o["status"] not in FINAL_STATUSES][:4]
        if not act: sv.addWidget(lbl("Tidak ada pesanan aktif.", f"color:{MUTED};"))
        for o in act:
            sv.addWidget(lbl(f"<b>{order_no(o['id'])}</b>", )); sv.addWidget(pill(o["status"], status_color(o["status"])), 0, Qt.AlignmentFlag.AlignLeft)
            b = QPushButton("Lacak"); b.setObjectName("outline"); b.clicked.connect(lambda _=False, i=o["id"]: self.track_page(i)); sv.addWidget(b)
        sv.addStretch()
        sw = QPushButton("Beralih ke Chat Kurir" if channel == "toko" else "Beralih ke Chat Toko"); sw.setObjectName("primary")
        sw.clicked.connect(lambda: self.chat_page("kurir" if channel == "toko" else "toko")); sv.addWidget(sw)
        h.addWidget(side); self.open_page(key, wrap, scroll=False)

    def help_page(self):
        page, lay = self.new_page(); self.page_head(lay, "Pusat Bantuan", "Jawaban untuk pertanyaan yang sering diajukan")
        faqs = [("Bagaimana cara memesan?", "Pilih produk, tekan + Keranjang, buka Keranjang, lalu Checkout. Pilih pembayaran dan pengiriman, kemudian buat pesanan."),
                ("Bagaimana melacak pesanan?", "Buka menu Lacak Pesanan atau Pesanan Saya. Status diperbarui oleh toko dan kurir dan Anda juga menerima notifikasi."),
                ("Bisakah saya membatalkan pesanan?", "Bisa, selama status masih Pesanan diterima, Pembayaran diverifikasi, atau Sedang diproses. Buka Pesanan Saya lalu tekan Batalkan."),
                ("Bagaimana menghubungi toko atau kurir?", "Gunakan menu Chat Toko untuk pertanyaan produk dan pembayaran, dan Chat Kurir untuk info pengantaran."),
                ("Foto produk tidak muncul?", "Foto diunduh dari internet. Pastikan koneksi aktif; foto yang sudah terunduh disimpan di folder cache_foto.")]
        for q, a in faqs:
            c = card(); cl = QVBoxLayout(c); cl.setContentsMargins(18, 13, 18, 13); cl.setSpacing(3); cl.addWidget(lbl(q, "font-weight:800;font-size:14px;")); cl.addWidget(lbl(a, "color:#4B5563;", True)); lay.addWidget(c)
        ct = card(); cl = QVBoxLayout(ct); cl.setContentsMargins(18, 14, 18, 14)
        cl.addWidget(lbl("Masih butuh bantuan?", "font-weight:900;font-size:15px;")); cl.addWidget(lbl(f"Email: <b>{self.db.setting('help_email', 'bantuan@gramedia.local')}</b>  •  Telepon: <b>{self.db.setting('help_phone', '-')}</b>"))
        b = QPushButton("💬 Chat Toko Sekarang"); b.setObjectName("primary"); b.setFixedWidth(220); b.clicked.connect(lambda: self.chat_page("toko")); cl.addWidget(b); lay.addWidget(ct); lay.addStretch()
        self.open_page("Pusat Bantuan", page)

    def profile_page(self):
        if not self.user and not self.login(): return
        page, lay = self.new_page(); self.page_head(lay, "Profil Saya", "Kelola data pribadi dan keamanan akun")
        row = QHBoxLayout(); row.setSpacing(16)
        left = card(); left.setFixedWidth(260); lv = QVBoxLayout(left); lv.setContentsMargins(20, 24, 20, 24); lv.setSpacing(6)
        av = lbl(initials(self.user["name"]), f"background:{RED};color:white;border-radius:42px;font-size:28px;font-weight:900;"); av.setFixedSize(84, 84); av.setAlignment(Qt.AlignmentFlag.AlignCenter); lv.addWidget(av, 0, Qt.AlignmentFlag.AlignHCenter)
        nm = lbl(self.user["name"], "font-weight:900;font-size:16px;", True); nm.setAlignment(Qt.AlignmentFlag.AlignCenter); lv.addWidget(nm)
        em = lbl(self.user["email"], f"color:{MUTED};", True); em.setAlignment(Qt.AlignmentFlag.AlignCenter); lv.addWidget(em)
        lv.addWidget(pill({"admin": "Administrator", "courier": "Kurir", "user": "Pelanggan"}[self.user["role"]], RED), 0, Qt.AlignmentFlag.AlignHCenter); lv.addStretch(); row.addWidget(left, 0, Qt.AlignmentFlag.AlignTop)
        right = QVBoxLayout(); right.setSpacing(14)
        c1 = card(); f = QFormLayout(c1); f.setContentsMargins(20, 18, 20, 18); f.setVerticalSpacing(10)
        name = QLineEdit(self.user["name"]); email = QLineEdit(self.user["email"]); email.setReadOnly(True); phone = QLineEdit(self.user["phone"])
        addr = QTextEdit(); addr.setPlainText(self.user["address"]); addr.setMaximumHeight(90)
        f.addRow(lbl("Data Pribadi", "font-weight:900;font-size:14px;")); f.addRow("Nama lengkap", name); f.addRow("Email", email); f.addRow("Telepon", phone); f.addRow("Alamat pengiriman", addr)
        sv = QPushButton("SIMPAN PERUBAHAN"); sv.setObjectName("primary")
        def save():
            if not name.text().strip(): QMessageBox.warning(self, "Profil", "Nama tidak boleh kosong."); return
            self.user = self.db.update_profile(self.user["id"], name.text().strip(), phone.text().strip(), addr.toPlainText().strip()); self.refresh_chrome(); self.toast("Profil berhasil disimpan ✓")
        sv.clicked.connect(save); f.addRow(sv); right.addWidget(c1)
        c2 = card(); f2 = QFormLayout(c2); f2.setContentsMargins(20, 18, 20, 18); f2.setVerticalSpacing(10)
        old, new, conf = QLineEdit(), QLineEdit(), QLineEdit()
        for e in (old, new, conf): e.setEchoMode(QLineEdit.EchoMode.Password)
        f2.addRow(lbl("Ubah Password", "font-weight:900;font-size:14px;")); f2.addRow("Password lama", old); f2.addRow("Password baru", new); f2.addRow("Konfirmasi", conf)
        pb = QPushButton("UBAH PASSWORD"); pb.setObjectName("outline")
        def chg():
            if len(new.text()) < 6: QMessageBox.warning(self, "Password", "Password baru minimal 6 karakter."); return
            if new.text() != conf.text(): QMessageBox.warning(self, "Password", "Konfirmasi tidak sama."); return
            if self.db.change_password(self.user["id"], old.text(), new.text()): old.clear(); new.clear(); conf.clear(); self.toast("Password berhasil diubah ✓")
            else: QMessageBox.warning(self, "Password", "Password lama salah.")
        pb.clicked.connect(chg); f2.addRow(pb); right.addWidget(c2); right.addStretch(); row.addLayout(right, 1); lay.addLayout(row); lay.addStretch()
        self.open_page("Profil Saya", page)

    # ───────────── Halaman Admin ─────────────
    def open_track_dialog(self, order):
        d = QDialog(self); d.setWindowTitle(f"Pelacakan {order_no(order['id'])}"); d.resize(940, 720)
        v = QVBoxLayout(d); sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setWidget(tracking_widget(self.db, order)); v.addWidget(sa)
        b = QPushButton("TUTUP"); b.setObjectName("primary"); b.clicked.connect(d.accept); v.addWidget(b); d.exec()

    def admin_dashboard(self):
        if not self.require_role("admin"): return
        page, lay = self.new_page(); self.page_head(lay, "Dashboard Administrator", "Ringkasan operasional toko hari ini")
        orders, products = self.db.orders(), self.db.products()
        users = self.db.one("SELECT COUNT(*) c FROM users WHERE role='user'")["c"]
        revenue = sum(o["total"] for o in orders if o["status"] != "Dibatalkan")
        low = [p for p in products if p["stock"] <= 5]
        grid = QGridLayout(); grid.setSpacing(12)
        for i, (t, v, h, c) in enumerate([("PENDAPATAN", rupiah(revenue), "Tanpa pesanan batal", "#16A34A"), ("TOTAL PESANAN", len(orders), "Seluruh transaksi", RED),
                                          ("PESANAN AKTIF", sum(o["status"] not in FINAL_STATUSES for o in orders), "Perlu dipantau", "#D97706"),
                                          ("TOTAL PRODUK", len(products), "Katalog aktif", "#2563EB"), ("PELANGGAN", users, "Akun terdaftar", "#7C3AED"),
                                          ("STOK MENIPIS", len(low), "Sisa ≤ 5 unit", "#DC2626")]):
            grid.addWidget(self.stat_card(t, v, h, c), i // 3, i % 3)
        lay.addLayout(grid)
        q = QHBoxLayout(); q.setSpacing(10)
        for t, fn in [("＋ Tambah Produk", self.manage_products), ("▤ Kelola Pesanan", self.manage_orders), ("⌖ Atur Pelacakan", self.manage_tracking), ("💬 Chat Pelanggan", self.admin_chat), ("♙ Pengguna", self.manage_users)]:
            b = QPushButton(t); b.setObjectName("primary"); b.setMinimumHeight(42); b.clicked.connect(fn); q.addWidget(b)
        lay.addLayout(q)
        row = QHBoxLayout(); row.setSpacing(14)
        left = QVBoxLayout(); self.section(left, "Pesanan Terbaru", "8 transaksi terakhir")
        t = self.make_table(["PESANAN", "PELANGGAN", "TANGGAL", "STATUS", "TOTAL"]); t.setMinimumHeight(380)
        fill_table(t, [(order_no(o["id"]), o["customer"], o["created_at"], o["status"], rupiah(o["total"])) for o in orders[:8]], status_col=3)
        left.addWidget(t); row.addLayout(left, 3)
        right = QVBoxLayout(); right.setSpacing(12)
        c = card(); cv = QVBoxLayout(c); cv.setContentsMargins(16, 14, 16, 14); cv.setSpacing(6); cv.addWidget(lbl("Distribusi Status Pesanan", "font-weight:900;"))
        cnt = {s: sum(o["status"] == s for o in orders) for s in ORDER_STATUSES}
        if not orders: cv.addWidget(lbl("Belum ada pesanan.", f"color:{MUTED};"))
        for s, n in cnt.items():
            if not n: continue
            r = QHBoxLayout(); r.addWidget(lbl(s, "font-size:11px;"), 2); pb = QProgressBar(); pb.setRange(0, max(1, len(orders))); pb.setValue(n); pb.setTextVisible(False)
            pb.setStyleSheet(f"QProgressBar::chunk{{background:{status_color(s)};border-radius:5px;}}"); r.addWidget(pb, 3); r.addWidget(lbl(str(n), "font-weight:800;")); cv.addLayout(r)
        right.addWidget(c)
        c = card(); cv = QVBoxLayout(c); cv.setContentsMargins(16, 14, 16, 14); cv.setSpacing(4); cv.addWidget(lbl("Produk Terlaris", "font-weight:900;"))
        top = self.db.q("SELECT product_name n,SUM(qty) q FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status!='Dibatalkan' GROUP BY product_name ORDER BY q DESC LIMIT 5")
        if not top: cv.addWidget(lbl("Belum ada penjualan.", f"color:{MUTED};"))
        for i, r in enumerate(top, 1): cv.addWidget(lbl(f"{i}. {r['n']}  <b style='color:{RED}'>{r['q']} terjual</b>", wrap=True))
        right.addWidget(c)
        c = card(); cv = QVBoxLayout(c); cv.setContentsMargins(16, 14, 16, 14); cv.setSpacing(4); cv.addWidget(lbl("⚠ Stok Menipis", "font-weight:900;color:#B91C1C;"))
        if not low: cv.addWidget(lbl("Semua stok aman.", f"color:{MUTED};"))
        for p in low[:6]: cv.addWidget(lbl(f"{p['name']}  <b style='color:#DC2626'>sisa {p['stock']}</b>", wrap=True))
        right.addWidget(c); right.addStretch(); row.addLayout(right, 2); lay.addLayout(row); lay.addStretch()
        self.open_page("Dashboard", page)

    def manage_products(self):
        if not self.require_role("admin"): return
        page, lay = self.new_page(); self.page_head(lay, "Manajemen Produk", "Tambah, ubah, hapus produk, harga, stok, dan foto katalog")
        bar = QHBoxLayout(); search = QLineEdit(); search.setPlaceholderText("Cari nama, kategori, penulis, penerbit…")
        cat = QComboBox(); cat.addItem("Semua kategori"); cat.addItems(CATEGORIES)
        add = QPushButton("＋ TAMBAH PRODUK"); add.setObjectName("primary"); edit = QPushButton("UBAH"); edit.setObjectName("outline")
        dele = QPushButton("HAPUS"); dele.setObjectName("danger"); rf = QPushButton("↻ Segarkan Foto"); rf.setObjectName("outline")
        for w in (search,): bar.addWidget(w, 1)
        for w in (cat, add, edit, dele, rf): bar.addWidget(w)
        lay.addLayout(bar)
        t = self.make_table(["FOTO", "ID", "NAMA PRODUK", "KATEGORI", "HARGA", "STOK", "PENULIS / MEREK", "PENERBIT"], 64); t.setMinimumHeight(480)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed); t.setColumnWidth(0, 70); lay.addWidget(t)
        info = lbl("", f"color:{MUTED};font-size:11px;"); lay.addWidget(info)
        def refresh():
            k, c = search.text().strip().lower(), cat.currentText(); t.setRowCount(0); n = 0
            for p in self.db.products():
                if c != "Semua kategori" and p["category"] != c: continue
                if k and k not in " ".join(str(p[x] or "") for x in ("name", "category", "author", "publisher")).lower(): continue
                r = t.rowCount(); t.insertRow(r); n += 1
                t.setCellWidget(r, 0, ImageLabel(p, 44, 58))
                for col, v in enumerate([p["id"], p["name"], p["category"], rupiah(p["price"]), p["stock"], p["author"], p["publisher"]], 1):
                    it = QTableWidgetItem(str(v))
                    if col == 5 and p["stock"] <= 5: it.setForeground(QColor("#DC2626"))
                    t.setItem(r, col, it)
            info.setText(f"{n} produk ditampilkan. Foto buku diambil otomatis dari Open Library; untuk produk lain isi URL foto pada form ubah produk.")
        def sel():
            v = sel_text(t, 1)
            if v is None: QMessageBox.information(self, "Pilih produk", "Klik satu baris produk terlebih dahulu."); return None
            return int(v)
        def editor(pid=None):
            f = ProductEditor(self.db.product(pid) if pid else None, self)
            if f.exec() != QDialog.DialogCode.Accepted: return
            v = f.values()
            if not v[0] or not v[1]: QMessageBox.warning(self, "Validasi", "Nama dan kategori wajib diisi."); return
            if v[2] <= 0: QMessageBox.warning(self, "Validasi", "Harga harus lebih dari nol."); return
            self.db.save_product(v, pid); refresh(); self.toast("Produk berhasil disimpan ✓")
        def remove():
            pid = sel()
            if pid and QMessageBox.question(self, "Hapus produk", "Yakin menghapus produk ini dari katalog?") == QMessageBox.StandardButton.Yes: self.db.delete_product(pid); refresh()
        def refresh_photos():
            images().clear(); refresh(); self.toast("Foto diunduh ulang…")
        add.clicked.connect(lambda: editor()); edit.clicked.connect(lambda: (lambda p: p and editor(p))(sel())); dele.clicked.connect(remove); rf.clicked.connect(refresh_photos)
        t.cellDoubleClicked.connect(lambda r, c: editor(int(t.item(r, 1).text()))); search.textChanged.connect(refresh); cat.currentIndexChanged.connect(refresh)
        refresh(); lay.addStretch(); self.open_page("Manajemen Produk", page)

    def manage_orders(self):
        if not self.require_role("admin"): return
        page, lay = self.new_page(); self.page_head(lay, "Manajemen Pesanan", "Kelola semua transaksi pelanggan dari satu halaman")
        stats = QHBoxLayout(); stats.setSpacing(12); lay.addLayout(stats)
        bar = QHBoxLayout(); search = QLineEdit(); search.setPlaceholderText("Cari ID pesanan, pelanggan, atau nomor pelacakan…")
        flt = QComboBox(); flt.addItem("Semua status"); flt.addItems(ORDER_STATUSES)
        exp = QPushButton("⬇ Ekspor CSV"); exp.setObjectName("outline"); rfb = QPushButton("↻ Muat ulang"); rfb.setObjectName("outline")
        bar.addWidget(search, 1); bar.addWidget(flt); bar.addWidget(exp); bar.addWidget(rfb); lay.addLayout(bar)
        t = self.make_table(["ID PESANAN", "PELANGGAN", "TANGGAL", "PEMBAYARAN", "TOTAL", "STATUS", "NOMOR PELACAKAN"]); t.setMinimumHeight(360); lay.addWidget(t)
        panel = card(); pv = QVBoxLayout(panel); pv.setContentsMargins(16, 13, 16, 13); pv.setSpacing(8)
        pv.addWidget(lbl("TINDAKAN PESANAN TERPILIH", "font-size:11px;font-weight:900;color:#555;"))
        r = QHBoxLayout(); status = QComboBox(); status.addItems(ORDER_STATUSES)
        save = QPushButton("SIMPAN STATUS"); save.setObjectName("primary"); det = QPushButton("DETAIL"); det.setObjectName("outline"); trk = QPushButton("BUKA PELACAKAN"); trk.setObjectName("outline")
        r.addWidget(lbl("Status:")); r.addWidget(status, 1); r.addWidget(save); r.addWidget(det); r.addWidget(trk); pv.addLayout(r); lay.addWidget(panel); lay.addStretch()
        def cur():
            v = sel_text(t, 0)
            if v is None: QMessageBox.information(self, "Pilih pesanan", "Klik salah satu baris pesanan terlebih dahulu."); return None
            return int(v.replace("ORD-", ""))
        def refresh():
            allo = self.db.orders(); clear_layout(stats)
            for tt, v, h in [("TOTAL PESANAN", len(allo), "Seluruh transaksi"), ("PERLU DIPROSES", sum(o["status"] in ("Pesanan diterima", "Pembayaran diverifikasi") for o in allo), "Menunggu tindakan"),
                             ("DALAM PENGIRIMAN", sum(o["status"] in COURIER_STATUSES for o in allo), "Bersama kurir"), ("SELESAI", sum(o["status"] == "Pesanan selesai" for o in allo), "Diterima pelanggan")]:
                stats.addWidget(self.stat_card(tt, v, h))
            k, f = search.text().lower().strip(), flt.currentText(); rows = []
            for o in allo:
                vals = (order_no(o["id"]), o["customer"], o["created_at"], o["payment"] or "-", rupiah(o["total"]), o["status"], o["tracking"])
                if k and not any(k in str(x).lower() for x in vals): continue
                if f != "Semua status" and o["status"] != f: continue
                rows.append(vals)
            fill_table(t, rows, status_col=5)
            if rows: t.selectRow(0)
        def sync():
            v = sel_text(t, 5)
            if v and status.findText(v) >= 0: status.setCurrentIndex(status.findText(v))
        def do_save():
            oid = cur()
            if oid: self.db.update_status(oid, status.currentText(), actor=self.user["name"]); refresh(); self.toast(f"{order_no(oid)} → {status.currentText()}")
        def detail():
            oid = cur()
            if not oid: return
            o = self.db.order(oid); lines = "\n".join(f"• {i['product_name']} × {i['qty']} — {rupiah(i['price']*i['qty'])}" for i in self.db.order_items(oid))
            QMessageBox.information(self, "Detail Pesanan", f"{order_no(oid)}\nPelanggan: {o['customer']}\nEmail: {o['email']}  Telp: {o['phone']}\nTanggal: {o['created_at']}\nAlamat: {o['address']}\nPembayaran: {o['payment'] or '-'}  •  {o['shipping_name'] or '-'}\nCatatan: {o['note'] or '-'}\n\nBarang:\n{lines}\n\nTotal: {rupiah(o['total'])}\nStatus: {o['status']}\nResi: {o['tracking']}")
        def export():
            path, _ = QFileDialog.getSaveFileName(self, "Ekspor pesanan", "pesanan_gramedia.csv", "CSV (*.csv)")
            if not path: return
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh); w.writerow(["ID", "Pelanggan", "Tanggal", "Pembayaran", "Pengiriman", "Total", "Status", "Resi", "Alamat"])
                for o in self.db.orders(): w.writerow([order_no(o["id"]), o["customer"], o["created_at"], o["payment"], o["shipping_name"], o["total"], o["status"], o["tracking"], o["address"]])
            self.toast("Berhasil diekspor ✓")
        t.itemSelectionChanged.connect(sync); search.textChanged.connect(refresh); flt.currentIndexChanged.connect(refresh); rfb.clicked.connect(refresh)
        save.clicked.connect(do_save); det.clicked.connect(detail); exp.clicked.connect(export); trk.clicked.connect(lambda: (lambda i: i and self.open_track_dialog(self.db.order(i)))(cur()))
        refresh(); self.open_page("Manajemen Pesanan", page)

    def manage_tracking(self):
        if not self.require_role("admin"): return
        page, lay = self.new_page()
        self.page_head(lay, "Pusat Pelacakan Pengiriman", "Atur status perjalanan pesanan: diterima, diproses, dikemas, dikirim, hingga selesai — atau tulis status sendiri. Setiap perubahan masuk riwayat dan dikirim sebagai notifikasi ke pelanggan.")
        stats = QHBoxLayout(); stats.setSpacing(12); lay.addLayout(stats)
        split = QHBoxLayout(); split.setSpacing(14); lay.addLayout(split, 1)
        left = QVBoxLayout(); tb = QHBoxLayout(); search = QLineEdit(); search.setPlaceholderText("Cari pelanggan, ID pesanan, atau nomor pelacakan…")
        flt = QComboBox(); flt.addItems(["Semua status", "Menunggu proses", "Dalam pengiriman", "Selesai", "Dibatalkan"]); tb.addWidget(search, 1); tb.addWidget(flt); left.addLayout(tb)
        t = self.make_table(["PESANAN", "PELANGGAN", "ALAMAT TUJUAN", "STATUS", "TOTAL"]); t.setMinimumHeight(520); left.addWidget(t, 1); split.addLayout(left, 1)
        panel = card(); panel.setFixedWidth(410); pv = QVBoxLayout(panel); pv.setContentsMargins(18, 16, 18, 16); pv.setSpacing(8)
        pv.addWidget(lbl("PERBARUI PERJALANAN BARANG", "font-size:12px;font-weight:900;color:#444;"))
        head = lbl("Pilih pesanan di tabel", "font-size:15px;font-weight:900;", True); pv.addWidget(head)
        pv.addWidget(lbl("Status baru (pilih atau ketik sendiri)", f"color:{MUTED};font-size:11px;"))
        status = QComboBox(); status.setEditable(True); status.addItems(ORDER_STATUSES); pv.addWidget(status)
        pv.addWidget(lbl("Pilih cepat", f"color:{MUTED};font-size:11px;"))
        qg = QGridLayout(); qg.setSpacing(6)
        for i, (short, full) in enumerate([("Diterima", "Pesanan diterima"), ("Diproses", "Sedang diproses"), ("Dikemas", "Sedang dikemas"), ("Dikirim", "Dalam perjalanan"),
                                           ("Diantar", "Sedang diantar kurir"), ("Selesai", "Pesanan selesai"), ("Dibayar", "Pembayaran diverifikasi"), ("Batal", "Dibatalkan")]):
            b = QPushButton(short); b.setObjectName("chip"); b.clicked.connect(lambda _=False, f=full: status.setCurrentText(f)); qg.addWidget(b, i // 4, i % 4)
        pv.addLayout(qg)
        pv.addWidget(lbl("Catatan / lokasi terkini (tampil ke pelanggan)", f"color:{MUTED};font-size:11px;"))
        note = QLineEdit(); note.setPlaceholderText("mis. Paket tiba di gudang Medan"); pv.addWidget(note)
        pv.addWidget(lbl("Kurir penanggung jawab", f"color:{MUTED};font-size:11px;"))
        courier = QComboBox(); courier.addItem("— Belum ditugaskan —", None)
        for c in self.db.couriers(): courier.addItem(c["name"], c["id"])
        pv.addWidget(courier)
        save = QPushButton("SIMPAN PERUBAHAN STATUS"); save.setObjectName("primary"); save.setMinimumHeight(42); pv.addWidget(save)
        pv.addWidget(lbl("Riwayat pesanan terpilih", "font-weight:800;margin-top:6px;"))
        hist = QListWidget(); hist.setStyleSheet(f"QListWidget{{border:1px solid {LINE};border-radius:8px;}}"); hist.setWordWrap(True); pv.addWidget(hist, 1); split.addWidget(panel)
        def cur():
            v = sel_text(t, 0); return int(v.replace("ORD-", "")) if v else None
        def on_select():
            oid = cur(); hist.clear()
            if not oid: head.setText("Pilih pesanan di tabel"); return
            o = self.db.order(oid); head.setText(f"{order_no(oid)} — {o['customer']}")
            status.setCurrentText(o["status"]); courier.setCurrentIndex(max(0, courier.findData(o["courier_id"])))
            for e in self.db.events(oid): hist.addItem(f"{e['status']}\n{e['note'] + ' — ' if e['note'] else ''}{e['created_at']} • {e['actor']}")
        def refresh(select=None):
            allo = self.db.orders(); clear_layout(stats)
            for tt, v, h in [("MENUNGGU PROSES", sum(o["status"] in ("Pesanan diterima", "Pembayaran diverifikasi") for o in allo), "Perlu tindakan"),
                             ("DIPROSES / DIKEMAS", sum(o["status"] in ("Sedang diproses", "Sedang dikemas") for o in allo), "Di gudang toko"),
                             ("DALAM PENGIRIMAN", sum(o["status"] in COURIER_STATUSES for o in allo), "Menuju pelanggan"), ("SELESAI", sum(o["status"] == "Pesanan selesai" for o in allo), "Telah diterima")]:
                stats.addWidget(self.stat_card(tt, v, h))
            keep = select or cur(); k, f = search.text().lower().strip(), flt.currentText(); rows = []
            for o in allo:
                vals = (order_no(o["id"]), o["customer"], o["address"], o["status"], rupiah(o["total"]))
                if k and not any(k in str(x).lower() for x in vals + (o["tracking"],)): continue
                s = o["status"]
                if f == "Menunggu proses" and s not in ("Pesanan diterima", "Pembayaran diverifikasi"): continue
                if f == "Dalam pengiriman" and s not in COURIER_STATUSES: continue
                if f == "Selesai" and s != "Pesanan selesai": continue
                if f == "Dibatalkan" and s != "Dibatalkan": continue
                rows.append(vals)
            fill_table(t, rows, status_col=3)
            for r in range(t.rowCount()):
                if keep and t.item(r, 0).text() == order_no(keep): t.selectRow(r); break
            else:
                if t.rowCount(): t.selectRow(0)
            on_select()
        def do_save():
            oid = cur()
            if not oid: QMessageBox.information(self, "Pilih pesanan", "Pilih pesanan pada tabel terlebih dahulu."); return
            st = status.currentText().strip()
            if not st: QMessageBox.warning(self, "Status", "Status tidak boleh kosong."); return
            self.db.update_status(oid, st, note.text(), actor=self.user["name"], courier_id=courier.currentData()); note.clear(); refresh(oid)
            self.toast(f"{order_no(oid)} diperbarui: {st}")
        t.itemSelectionChanged.connect(on_select); search.textChanged.connect(lambda: refresh()); flt.currentIndexChanged.connect(lambda: refresh()); save.clicked.connect(do_save)
        refresh(); self.open_page("Pelacakan Barang", page)

    def manage_users(self):
        if not self.require_role("admin"): return
        page, lay = self.new_page(); self.page_head(lay, "Manajemen Pengguna", "Pelanggan dan kurir terdaftar. Akun dari halaman Daftar otomatis muncul di sini.")
        bar = QHBoxLayout(); search = QLineEdit(); search.setPlaceholderText("Cari nama, email, atau telepon…"); role = QComboBox(); role.addItems(["Semua peran", "Pelanggan", "Kurir"])
        bar.addWidget(search, 1); bar.addWidget(role); lay.addLayout(bar)
        t = self.make_table(["ID", "NAMA", "EMAIL", "TELEPON", "PERAN", "STATUS", "PESANAN"]); t.setMinimumHeight(420); lay.addWidget(t)
        row = QHBoxLayout(); btns = {}
        for k, txt, o in [("edit", "UBAH DATA", "outline"), ("toggle", "AKTIFKAN / NONAKTIFKAN", "outline"), ("pw", "RESET PASSWORD", "outline"), ("courier", "＋ TAMBAH KURIR", "primary")]:
            b = QPushButton(txt); b.setObjectName(o); row.addWidget(b); btns[k] = b
        row.addStretch(); lay.addLayout(row); lay.addStretch()
        def refresh():
            k, rf = search.text().lower().strip(), role.currentText(); rows = []
            for u in self.db.q("SELECT u.*,(SELECT COUNT(*) FROM orders o WHERE o.user_id=u.id) AS oc FROM users u WHERE u.role IN ('user','courier') ORDER BY u.id DESC"):
                if k and not any(k in str(u[x]).lower() for x in ("name", "email", "phone")): continue
                if rf == "Pelanggan" and u["role"] != "user" or rf == "Kurir" and u["role"] != "courier": continue
                rows.append((u["id"], u["name"], u["email"], u["phone"], "Kurir" if u["role"] == "courier" else "Pelanggan", "Aktif" if u["is_active"] else "Nonaktif", u["oc"]))
            fill_table(t, rows)
        def sel():
            v = sel_text(t, 0)
            if v is None: QMessageBox.information(self, "Pilih pengguna", "Pilih pengguna dari tabel terlebih dahulu."); return None
            return int(v)
        def edit():
            uid = sel()
            if not uid: return
            u = self.db.one("SELECT * FROM users WHERE id=?", (uid,)); d = QDialog(self); d.setWindowTitle("Ubah Data Pengguna"); d.setMinimumWidth(440); f = QFormLayout(d)
            name = QLineEdit(u["name"]); em = QLineEdit(u["email"]); em.setReadOnly(True); ph = QLineEdit(u["phone"]); ad = QTextEdit(); ad.setPlainText(u["address"]); ad.setMaximumHeight(90)
            f.addRow("Nama", name); f.addRow("Email", em); f.addRow("Telepon", ph); f.addRow("Alamat", ad); sv = QPushButton("SIMPAN"); sv.setObjectName("primary"); f.addRow(sv)
            def ok():
                if not name.text().strip(): return
                self.db.update_profile(uid, name.text().strip(), ph.text().strip(), ad.toPlainText().strip()); d.accept(); refresh()
            sv.clicked.connect(ok); d.exec()
        def toggle():
            uid = sel()
            if not uid: return
            u = self.db.one("SELECT * FROM users WHERE id=?", (uid,)); new = 0 if u["is_active"] else 1
            if QMessageBox.question(self, "Konfirmasi", f"Yakin ingin {'mengaktifkan' if new else 'menonaktifkan'} akun {u['name']}?") == QMessageBox.StandardButton.Yes:
                self.db.run("UPDATE users SET is_active=? WHERE id=?", (new, uid)); refresh()
        def reset():
            uid = sel()
            if not uid: return
            from PySide6.QtWidgets import QInputDialog
            pw, ok = QInputDialog.getText(self, "Reset password", "Password baru (min. 6 karakter):", QLineEdit.EchoMode.Password)
            if ok and len(pw) >= 6: self.db.reset_password(uid, pw); self.toast("Password direset ✓")
            elif ok: QMessageBox.warning(self, "Password", "Minimal 6 karakter.")
        def add_courier():
            d = QDialog(self); d.setWindowTitle("Tambah Akun Kurir"); d.setMinimumWidth(420); f = QFormLayout(d)
            n, e, p, pw = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(); pw.setEchoMode(QLineEdit.EchoMode.Password)
            for lab, w in [("Nama", n), ("Email", e), ("Telepon", p), ("Password", pw)]: f.addRow(lab, w)
            sv = QPushButton("BUAT AKUN KURIR"); sv.setObjectName("primary"); f.addRow(sv)
            def ok():
                if not n.text().strip() or not e.text().strip() or len(pw.text()) < 6: QMessageBox.warning(d, "Validasi", "Nama, email, dan password (min. 6) wajib diisi."); return
                good, msg = self.db.add_staff(n.text().strip(), e.text().strip(), pw.text(), "courier", p.text().strip())
                if good: d.accept(); refresh(); self.toast("Akun kurir dibuat ✓")
                else: QMessageBox.warning(d, "Gagal", msg)
            sv.clicked.connect(ok); d.exec()
        search.textChanged.connect(refresh); role.currentIndexChanged.connect(refresh)
        btns["edit"].clicked.connect(edit); btns["toggle"].clicked.connect(toggle); btns["pw"].clicked.connect(reset); btns["courier"].clicked.connect(add_courier)
        refresh(); self.open_page("Manajemen Pengguna", page)

    def admin_chat(self):
        if not self.require_role("admin"): return
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(26, 22, 26, 22); l.setSpacing(12)
        self.page_head(l, "Chat Pelanggan", "Balas pertanyaan pelanggan secara langsung")
        l.addWidget(ChatInbox(self.db, "toko", self.user, on_change=self.update_badges), 1); self.open_page("Chat Pelanggan", w, scroll=False)

    def settings_page(self):
        if not self.require_role("admin"): return
        page, lay = self.new_page(); self.page_head(lay, "Pengaturan Toko", "Informasi toko yang tampil di Pusat Bantuan")
        c = card(); f = QFormLayout(c); f.setContentsMargins(22, 18, 22, 18); f.setVerticalSpacing(11)
        store = QLineEdit(self.db.setting("store_name", "Gramedia")); em = QLineEdit(self.db.setting("help_email", "bantuan@gramedia.local")); ph = QLineEdit(self.db.setting("help_phone", ""))
        f.addRow("Nama toko", store); f.addRow("Email bantuan", em); f.addRow("Telepon bantuan", ph)
        f.addRow("Database", lbl(DB_FILE, f"color:{MUTED};font-size:11px;", True)); f.addRow("Folder cache foto", lbl(CACHE_DIR, f"color:{MUTED};font-size:11px;", True))
        sv = QPushButton("SIMPAN PENGATURAN"); sv.setObjectName("primary")
        def save():
            for k, w in (("store_name", store), ("help_email", em), ("help_phone", ph)): self.db.set_setting(k, w.text().strip())
            self.toast("Pengaturan tersimpan ✓")
        sv.clicked.connect(save); f.addRow(sv); c.setMaximumWidth(720); lay.addWidget(c)
        cc = QPushButton("Hapus cache foto produk"); cc.setObjectName("outline"); cc.setFixedWidth(240); cc.clicked.connect(lambda: (images().clear(), self.toast("Cache foto dihapus")))
        lay.addWidget(cc); lay.addStretch(); self.open_page("Pengaturan Toko", page)

    # ───────────── Halaman Kurir ─────────────
    def courier_tasks(self):
        if not self.require_role("courier"): return
        me = self.user["id"]
        page, lay = self.new_page(); self.page_head(lay, "Tugas Pengiriman", "Pesanan yang siap diantar. Perbarui status perjalanan agar pelanggan ikut terpantau.")
        stats = QHBoxLayout(); stats.setSpacing(12); lay.addLayout(stats)
        t = self.make_table(["PESANAN", "PELANGGAN", "TELEPON", "ALAMAT TUJUAN", "STATUS", "KURIR"]); t.setMinimumHeight(340); lay.addWidget(t)
        panel = card(); pv = QVBoxLayout(panel); pv.setContentsMargins(16, 13, 16, 13); pv.setSpacing(8)
        pv.addWidget(lbl("UPDATE STATUS PENGIRIMAN", "font-size:11px;font-weight:900;color:#555;"))
        note = QLineEdit(); note.setPlaceholderText("Catatan / lokasi saat ini (opsional)"); pv.addWidget(note)
        r = QHBoxLayout(); r.setSpacing(8)
        def mk(txt, obj, fn): b = QPushButton(txt); b.setObjectName(obj); b.clicked.connect(fn); r.addWidget(b)
        def cur():
            v = sel_text(t, 0)
            if v is None: QMessageBox.information(self, "Pilih tugas", "Pilih pesanan pada tabel terlebih dahulu."); return None
            return int(v.replace("ORD-", ""))
        def setst(st):
            oid = cur()
            if oid: self.db.update_status(oid, st, note.text() or ("Kurir " + self.user["name"] + " memperbarui status."), actor=f"Kurir {self.user['name']}", courier_id=me); note.clear(); refresh(); self.toast(f"{order_no(oid)} → {st}")
        def take():
            oid = cur()
            if oid: o = self.db.order(oid); self.db.update_status(oid, o["status"], f"Pesanan diambil oleh kurir {self.user['name']}.", actor=f"Kurir {self.user['name']}", courier_id=me); refresh()
        def chat():
            oid = cur()
            if oid: self.courier_chat(self.db.order(oid)["user_id"])
        mk("Ambil Tugas", "outline", take); mk("Dalam Perjalanan", "primary", lambda: setst("Dalam perjalanan")); mk("Tiba di Kota Tujuan", "primary", lambda: setst("Tiba di kota tujuan"))
        mk("Sedang Diantar", "primary", lambda: setst("Sedang diantar kurir")); mk("✓ Selesai Diantar", "primary", lambda: setst("Pesanan selesai")); mk("💬 Chat Pelanggan", "outline", chat)
        pv.addLayout(r); lay.addWidget(panel); lay.addStretch()
        def refresh():
            allo = self.db.orders(); mine = [o for o in allo if o["status"] in COURIER_STATUSES or (o["courier_id"] == me and o["status"] not in FINAL_STATUSES)]
            clear_layout(stats)
            for tt, v, h in [("TUGAS AKTIF", len(mine), "Perlu diantar"), ("BELUM DIAMBIL", sum(o["courier_id"] is None for o in mine), "Tanpa kurir"), ("SELESAI OLEH SAYA", sum(o["courier_id"] == me and o["status"] == "Pesanan selesai" for o in allo), "Total pengantaran")]:
                stats.addWidget(self.stat_card(tt, v, h))
            names = {u["id"]: u["name"] for u in self.db.q("SELECT id,name FROM users WHERE role='courier'")}
            fill_table(t, [(order_no(o["id"]), o["customer"], o["phone"] or "-", o["address"], o["status"], names.get(o["courier_id"], "—")) for o in mine], status_col=4)
            if t.rowCount(): t.selectRow(0)
        refresh(); self.open_page("Tugas Pengiriman", page)

    def courier_chat(self, select=None):
        if not self.require_role("courier"): return
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(26, 22, 26, 22); l.setSpacing(12)
        self.page_head(l, "Chat Pelanggan", "Komunikasi pengantaran dengan pelanggan")
        l.addWidget(ChatInbox(self.db, "kurir", self.user, select=select, on_change=self.update_badges), 1); self.open_page("Chat Pelanggan", w, scroll=False)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Gramedia Desktop")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(app_qss())
    win = GramediaApp(); win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()