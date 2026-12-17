import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import sqlite3
import hashlib
import secrets
import json
import math


# =========================================================
# 1. KONFIGURASI APLIKASI
# =========================================================

APP_NAME = "SPK BANTUAN SOSIAL"
DB_NAME = "spk_bansos.db"

TEAL = "#006666"
DARK = "#004747"
LIGHT = "#008080"
BG = "#F3F8F8"
WHITE = "#FFFFFF"
TEXT = "#243B3B"
GRAY = "#718080"
BORDER = "#DCE8E8"
GREEN = "#198754"
AMBER = "#B7791F"
RED = "#C0392B"

FONT = "Segoe UI"

DEFAULT_WEIGHTS = {
    "umur": 0.10,
    "pendapatan": 0.10,
    "pekerjaan": 0.10,
    "perkawinan": 0.10,
    "desil": 0.10,
    "tempat_tinggal": 0.10,
    "tanggungan": 0.10,
    "pendidikan": 0.10,
    "disabilitas": 0.10,
    "aset": 0.10,
}

CRITERIA_LABELS = {
    "umur": "Umur",
    "pendapatan": "Pendapatan",
    "pekerjaan": "Pekerjaan",
    "perkawinan": "Status Perkawinan",
    "desil": "Desil",
    "tempat_tinggal": "Kondisi Tempat Tinggal",
    "tanggungan": "Jumlah Tanggungan",
    "pendidikan": "Pendidikan",
    "disabilitas": "Disabilitas",
    "aset": "Aset",
}

OPTIONS = {
    "pekerjaan": ["Tidak bekerja", "Buruh harian", "Petani", "Wiraswasta", "Karyawan"],
    "perkawinan": ["Belum menikah", "Menikah", "Cerai hidup", "Cerai mati"],
    "tempat_tinggal": ["Tidak layak", "Kurang layak", "Sederhana", "Layak", "Sangat layak"],
    "pendidikan": ["Tidak sekolah", "SD", "SMP", "SMA/SMK", "Perguruan tinggi"],
    "disabilitas": ["Tidak", "Ya"],
    "aset": [
        "Tidak memiliki aset",
        "Aset sangat terbatas",
        "Aset sederhana",
        "Aset cukup",
        "Aset banyak",
    ],
}


def spaced_text(text):
    """Memberi jarak antar karakter agar tulisan tampil lebih renggang."""
    return "  ".join(list(text))


# =========================================================
# 2. DATABASE SQLITE
# =========================================================

def connect_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_columns(conn, table, columns):
    existing = {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table})")
    }

    for name, definition in columns.items():
        if name not in existing:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
            )


def init_database():
    conn = connect_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT,
            role_title TEXT DEFAULT 'Petugas Verifikasi',
            phone TEXT DEFAULT '',
            wilayah TEXT DEFAULT '',
            last_login TEXT DEFAULT '',
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS applicants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            nama TEXT NOT NULL,
            kode_keluarga TEXT,
            umur INTEGER,
            pendapatan REAL,
            pekerjaan TEXT,
            perkawinan TEXT,
            desil INTEGER,
            tempat_tinggal TEXT,
            tanggungan INTEGER,
            pendidikan TEXT,
            disabilitas TEXT,
            aset TEXT,
            kategori TEXT DEFAULT 'Prioritas Sedang',
            catatan TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            setting_key TEXT NOT NULL,
            setting_value TEXT,
            UNIQUE(user_id, setting_key),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS calculations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            result_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    ensure_columns(conn, "users", {
        "full_name": "TEXT NOT NULL DEFAULT ''",
        "email": "TEXT",
        "role_title": "TEXT DEFAULT 'Petugas Verifikasi'",
        "phone": "TEXT DEFAULT ''",
        "wilayah": "TEXT DEFAULT ''",
        "last_login": "TEXT DEFAULT ''",
        "password_hash": "TEXT NOT NULL DEFAULT ''",
        "salt": "TEXT NOT NULL DEFAULT ''",
        "created_at": "TIMESTAMP",
    })

    ensure_columns(conn, "applicants", {
        "kode_keluarga": "TEXT",
        "umur": "INTEGER",
        "pendapatan": "REAL",
        "pekerjaan": "TEXT",
        "perkawinan": "TEXT",
        "desil": "INTEGER",
        "tempat_tinggal": "TEXT",
        "tanggungan": "INTEGER",
        "pendidikan": "TEXT",
        "disabilitas": "TEXT",
        "aset": "TEXT",
        "kategori": "TEXT DEFAULT 'Prioritas Sedang'",
        "catatan": "TEXT",
        "created_at": "TIMESTAMP",
    })

    conn.commit()
    conn.close()


# =========================================================
# 3. PASSWORD DAN AKUN
# =========================================================

def make_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        200000,
    ).hex()

    return hashed, salt


def create_account(username, full_name, email, password):
    conn = connect_db()

    try:
        hashed, salt = make_password(password)

        conn.execute("""
            INSERT INTO users (username, full_name, email, password_hash, salt)
            VALUES (?, ?, ?, ?, ?)
        """, (username, full_name, email, hashed, salt))

        conn.commit()
        return True, "Akun berhasil dibuat."

    except sqlite3.IntegrityError:
        return False, "Username sudah digunakan."

    except Exception as error:
        return False, str(error)

    finally:
        conn.close()


def authenticate(username, password):
    conn = connect_db()

    user = conn.execute(
        "SELECT * FROM users WHERE username = ?",
        (username,),
    ).fetchone()

    if not user:
        conn.close()
        return None

    salt = user["salt"]

    if not salt or not user["password_hash"]:
        conn.close()
        return None

    hashed, _ = make_password(password, salt)

    if secrets.compare_digest(hashed, user["password_hash"]):
        now_str = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
        conn.execute(
            "UPDATE users SET last_login = ? WHERE id = ?",
            (now_str, user["id"]),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        conn.close()
        return dict(updated) if updated else dict(user)

    conn.close()
    return None


def change_password(user_id, old_password, new_password):
    conn = connect_db()

    user = conn.execute(
        "SELECT * FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()

    if not user or not user["salt"]:
        conn.close()
        return False

    old_hash, _ = make_password(old_password, user["salt"])

    if not secrets.compare_digest(old_hash, user["password_hash"]):
        conn.close()
        return False

    new_hash, new_salt = make_password(new_password)

    conn.execute("""
        UPDATE users
        SET password_hash = ?, salt = ?
        WHERE id = ?
    """, (new_hash, new_salt, user_id))

    conn.commit()
    conn.close()
    return True


# =========================================================
# 4. FUNGSI PENGATURAN
# =========================================================

def save_setting(user_id, key, value):
    conn = connect_db()

    conn.execute("""
        INSERT INTO settings (user_id, setting_key, setting_value)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id, setting_key)
        DO UPDATE SET setting_value = excluded.setting_value
    """, (user_id, key, str(value)))

    conn.commit()
    conn.close()


def read_setting(user_id, key, default=None):
    conn = connect_db()

    result = conn.execute("""
        SELECT setting_value FROM settings
        WHERE user_id = ? AND setting_key = ?
    """, (user_id, key)).fetchone()

    conn.close()

    if result:
        return result["setting_value"]

    return default


def load_weights(user_id):
    saved = read_setting(user_id, "saw_weights")

    if saved:
        try:
            weights = json.loads(saved)

            loaded = {
                key: float(weights.get(key, DEFAULT_WEIGHTS[key]))
                for key in DEFAULT_WEIGHTS
            }
            if sum(loaded.values()) > 0:
                return loaded

        except Exception:
            pass

    return DEFAULT_WEIGHTS.copy()


# =========================================================
# 5. FUNGSI DATA CALON PENERIMA
# =========================================================

def get_all_applicants(user_id):
    conn = connect_db()

    rows = conn.execute("""
        SELECT * FROM applicants
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    conn.close()
    return [dict(row) for row in rows]


def get_one_applicant(user_id, applicant_id):
    conn = connect_db()

    row = conn.execute("""
        SELECT * FROM applicants
        WHERE id = ? AND user_id = ?
    """, (applicant_id, user_id)).fetchone()

    conn.close()
    return dict(row) if row else None


APPLICANT_FIELDS = [
    "nama", "kode_keluarga", "umur", "pendapatan", "pekerjaan",
    "perkawinan", "desil", "tempat_tinggal", "tanggungan",
    "pendidikan", "disabilitas", "aset", "kategori", "catatan",
]


def insert_applicant(user_id, data):
    conn = connect_db()

    conn.execute("""
        INSERT INTO applicants (
            user_id, nama, kode_keluarga, umur, pendapatan, pekerjaan,
            perkawinan, desil, tempat_tinggal, tanggungan, pendidikan,
            disabilitas, aset, kategori, catatan
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (user_id, *[data[field] for field in APPLICANT_FIELDS]))

    conn.commit()
    conn.close()


def update_applicant_db(user_id, applicant_id, data):
    conn = connect_db()

    conn.execute("""
        UPDATE applicants SET
            nama = ?, kode_keluarga = ?, umur = ?, pendapatan = ?,
            pekerjaan = ?, perkawinan = ?, desil = ?, tempat_tinggal = ?,
            tanggungan = ?, pendidikan = ?, disabilitas = ?, aset = ?,
            kategori = ?, catatan = ?
        WHERE id = ? AND user_id = ?
    """, (
        *[data[field] for field in APPLICANT_FIELDS],
        applicant_id,
        user_id,
    ))

    conn.commit()
    conn.close()


def delete_applicant_db(user_id, applicant_id):
    conn = connect_db()

    conn.execute("""
        DELETE FROM applicants
        WHERE id = ? AND user_id = ?
    """, (applicant_id, user_id))

    conn.commit()
    conn.close()


# =========================================================
# 6. METODE SAW & KLASIFIKASI KATEGORI
# =========================================================

def _safe_int(val, default=0):
    try:
        if val is None or str(val).strip() == "":
            return default
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def _safe_float(val, default=0.0):
    try:
        if val is None or str(val).strip() == "":
            return default
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def get_scores(data):
    umur = _safe_int(data.get("umur"), 0)

    if umur <= 5 or umur >= 60:
        score_umur = 5
    elif umur <= 17:
        score_umur = 4
    else:
        score_umur = 2

    pendapatan = _safe_float(data.get("pendapatan"), 0.0)

    if pendapatan < 1000000:
        score_pendapatan = 5
    elif pendapatan < 2000000:
        score_pendapatan = 4
    elif pendapatan < 3000000:
        score_pendapatan = 3
    elif pendapatan < 5000000:
        score_pendapatan = 2
    else:
        score_pendapatan = 1

    pekerjaan_scores = {
        "Tidak bekerja": 5,
        "Buruh harian": 4,
        "Petani": 4,
        "Wiraswasta": 3,
        "Karyawan": 2,
    }
    score_pekerjaan = pekerjaan_scores.get(data.get("pekerjaan"), 3)
    score_perkawinan = 3

    desil = _safe_int(data.get("desil"), 10)
    desil = max(1, min(10, desil))
    score_desil = max(1, min(5, 6 - math.ceil(desil / 2)))

    rumah_scores = {
        "Tidak layak": 5,
        "Kurang layak": 4,
        "Sederhana": 3,
        "Layak": 2,
        "Sangat layak": 1,
    }
    score_rumah = rumah_scores.get(data.get("tempat_tinggal"), 3)

    tanggungan = _safe_int(data.get("tanggungan"), 0)

    if tanggungan >= 6:
        score_tanggungan = 5
    elif tanggungan >= 4:
        score_tanggungan = 4
    elif tanggungan >= 2:
        score_tanggungan = 3
    elif tanggungan == 1:
        score_tanggungan = 2
    else:
        score_tanggungan = 1

    score_pendidikan = 3
    score_disabilitas = 5 if data.get("disabilitas") == "Ya" else 1

    aset_scores = {
        "Tidak memiliki aset": 5,
        "Aset sangat terbatas": 4,
        "Aset sederhana": 3,
        "Aset cukup": 2,
        "Aset banyak": 1,
    }
    score_aset = aset_scores.get(data.get("aset"), 3)

    return {
        "umur": score_umur,
        "pendapatan": score_pendapatan,
        "pekerjaan": score_pekerjaan,
        "perkawinan": score_perkawinan,
        "desil": score_desil,
        "tempat_tinggal": score_rumah,
        "tanggungan": score_tanggungan,
        "pendidikan": score_pendidikan,
        "disabilitas": score_disabilitas,
        "aset": score_aset,
    }


def classify_applicant_category(data, weights=None):
    active_weights = weights or DEFAULT_WEIGHTS
    total_weight = sum(active_weights.values())
    norm_weights = (
        {k: v / total_weight for k, v in active_weights.items()}
        if total_weight > 0
        else DEFAULT_WEIGHTS
    )

    scores = get_scores(data)
    weighted_avg = sum(scores[k] * norm_weights[k] for k in DEFAULT_WEIGHTS)
    desil = _safe_int(data.get("desil"), 10)

    if weighted_avg >= 3.40 or (desil <= 2 and weighted_avg >= 3.00):
        label = "Prioritas Utama"
        color = RED
        badge_bg = "#FDECEC"
        reason = "Tingkat kebutuhan & kerentanan tinggi (Desil rendah / skor tinggi)"
    elif weighted_avg >= 2.40:
        label = "Prioritas Sedang"
        color = AMBER
        badge_bg = "#FEF6E6"
        reason = "Tingkat kebutuhan menengah, perlu verifikasi lanjutan"
    else:
        label = "Prioritas Rendah"
        color = GREEN
        badge_bg = "#E8F6EE"
        reason = "Kondisi ekonomi/aset relatif lebih mampu dibanding prioritas atas"

    return {
        "label": label,
        "skor_rata": round(weighted_avg, 2),
        "color": color,
        "badge_bg": badge_bg,
        "reason": reason,
    }


def resolve_category_label(record):
    if record.get("kategori"):
        return record["kategori"]
    return classify_applicant_category(record)["label"]


def calculate_saw(records, weights):
    if not records:
        return [], [], []

    total_weight = sum(weights.values())

    if total_weight <= 0:
        raise ValueError("Total bobot harus lebih besar dari nol.")

    normalized_weights = {
        key: value / total_weight for key, value in weights.items()
    }

    matrix = []

    for record in records:
        scores = get_scores(record)
        matrix.append({
            "id": record.get("id"),
            "nama": record.get("nama") or "-",
            **scores,
        })

    column_max = {
        key: max(item[key] for item in matrix) for key in DEFAULT_WEIGHTS
    }

    normalized_matrix = []

    for row in matrix:
        normalized = {"id": row["id"], "nama": row["nama"]}

        for key in DEFAULT_WEIGHTS:
            if column_max[key] == 0:
                normalized[key] = 0.0
            else:
                normalized[key] = row[key] / column_max[key]

        normalized_matrix.append(normalized)

    results = []

    for row in normalized_matrix:
        score = sum(
            row[key] * normalized_weights[key] for key in DEFAULT_WEIGHTS
        )

        results.append({
            "id": row["id"],
            "nama": row["nama"],
            "skor": round(score, 6),
        })

    results.sort(key=lambda x: x["skor"], reverse=True)

    for index, result in enumerate(results, start=1):
        result["peringkat"] = index

    return results, matrix, normalized_matrix


def save_calculation_db(user_id, results):
    conn = connect_db()

    conn.execute("""
        INSERT INTO calculations (user_id, result_json)
        VALUES (?, ?)
    """, (user_id, json.dumps(results, ensure_ascii=False)))

    conn.commit()
    conn.close()


def get_calculation_history(user_id):
    conn = connect_db()

    rows = conn.execute("""
        SELECT * FROM calculations
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    conn.close()
    return [dict(row) for row in rows]


# =========================================================
# 7. FUNGSI FORMAT RUPIAH
# =========================================================

def format_rupiah(value):
    try:
        return "Rp " + f"{int(float(value)):,}".replace(",", ".")
    except Exception:
        return "Rp 0"


# =========================================================
# 8. APLIKASI UTAMA
# =========================================================

class SPKBansosApp:

    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1250x780")
        self.root.minsize(1050, 650)
        self.root.configure(bg=BG)

        self.current_user = None
        self.current_page = None
        self.nav_buttons = {}

        self.configure_style()
        self.show_login()

    # =====================================================
    # STYLE TKINTER
    # =====================================================

    def configure_style(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Treeview",
            background=WHITE,
            foreground=TEXT,
            rowheight=34,
            fieldbackground=WHITE,
            font=(FONT, 10),
        )

        style.configure(
            "Treeview.Heading",
            background=TEAL,
            foreground=WHITE,
            font=(FONT, 10, "bold"),
            padding=9,
        )

        style.map(
            "Treeview",
            background=[("selected", "#B9DEDE")],
            foreground=[("selected", DARK)],
        )

        style.configure("TCombobox", padding=7, font=(FONT, 10))

        style.configure(
            "TProgressbar",
            troughcolor="#DDEBEB",
            background=TEAL,
            thickness=12,
        )

    # =====================================================
    # BACKGROUND GRAFIS & ILUSTRASI LOGIN / REGISTER
    # =====================================================

    def draw_auth_background(self, canvas):
        canvas.delete("all")
        w = max(canvas.winfo_width(), 1000)
        h = max(canvas.winfo_height(), 650)

        canvas.create_rectangle(0, 0, w, h, fill="#E8F2F2", outline="")

        canvas.create_oval(
            int(w * 0.78), -int(h * 0.22), int(w * 1.18), int(h * 0.28),
            fill="#D3E8E8", outline="",
        )
        canvas.create_oval(
            int(w * 0.50), int(h * 0.74), int(w * 0.92), int(h * 1.22),
            fill="#D8ECEC", outline="",
        )
        canvas.create_oval(
            int(w * 0.88), int(h * 0.56), int(w * 1.06), int(h * 0.82),
            fill="#C7E0E0", outline="",
        )

        panel_w = int(w * 0.44)
        canvas.create_polygon(
            0, 0, panel_w, 0, int(panel_w * 0.84), h, 0, h,
            fill=DARK, outline="",
        )
        canvas.create_polygon(
            int(panel_w * 0.78), 0, int(panel_w * 1.08), 0,
            int(panel_w * 0.90), h, int(panel_w * 0.72), h,
            fill=TEAL, outline="",
        )
        canvas.create_oval(
            -60, -60, 170, 170, fill="#005959", outline="",
        )
        canvas.create_oval(
            int(panel_w * 0.55), int(h * 0.78), int(panel_w * 0.85), int(h * 1.08),
            fill=LIGHT, outline="",
        )

        cx = int(panel_w * 0.44)
        card_top = int(h * 0.14)
        card_w = min(340, int(panel_w * 0.74))
        card_h = 165

        canvas.create_rectangle(
            cx - card_w // 2, card_top,
            cx + card_w // 2, card_top + card_h,
            fill="#005555", outline="#2F8E8E", width=2,
        )

        hx = cx - card_w // 2 + 65
        hy = card_top + 88
        canvas.create_polygon(
            hx - 36, hy, hx, hy - 34, hx + 36, hy,
            fill="#66C2C2", outline="",
        )
        canvas.create_rectangle(
            hx - 24, hy, hx + 24, hy + 34,
            fill="#E8F6F6", outline="",
        )
        canvas.create_rectangle(
            hx - 7, hy + 10, hx + 7, hy + 34,
            fill=DARK, outline="",
        )
        canvas.create_oval(hx - 10, hy - 54, hx, hy - 44, fill="#FF7B7B", outline="")
        canvas.create_oval(hx, hy - 54, hx + 10, hy - 44, fill="#FF7B7B", outline="")
        canvas.create_polygon(hx - 10, hy - 47, hx + 10, hy - 47, hx, hy - 36, fill="#FF7B7B", outline="")

        gx = cx + 22
        gy = card_top + 122
        bar_specs = [
            (22, 62, "#80D8D8"),
            (22, 44, "#4DB6AC"),
            (22, 76, "#FFD166"),
            (22, 32, "#80D8D8"),
        ]
        for bw, bh, bcol in bar_specs:
            canvas.create_rectangle(
                gx, gy - bh, gx + bw, gy, fill=bcol, outline="",
            )
            gx += 30

        canvas.create_text(
            cx, card_top + card_h - 14,
            text=spaced_text("KELAYAKAN BANTUAN"),
            fill="#CBEAEA",
            font=(FONT, 8, "bold"),
        )

        title_y = card_top + card_h + 44
        canvas.create_text(
            cx, title_y,
            text=spaced_text("SPK BANSOS"),
            fill=WHITE,
            font=(FONT, 22, "bold"),
        )
        canvas.create_text(
            cx, title_y + 46,
            text="Sistem Pendukung Keputusan\nMetode Simple Additive Weighting (SAW)",
            fill="#D8F0F0",
            font=(FONT, 12),
            justify="center",
        )

        canvas.create_line(
            cx - 115, title_y + 88, cx + 115, title_y + 88,
            fill="#48A9A6", width=2,
        )

        canvas.create_text(
            cx, title_y + 136,
            text=(
                "✓   Deteksi Kategori Otomatis Saat Input\n\n"
                "✓   10 Kriteria Penilaian Terukur & Transparan\n\n"
                "✓   Perhitungan Ranking, Riwayat & Ekspor CSV"
            ),
            fill="#C3E3E3",
            font=(FONT, 11),
            justify="left",
        )

    # =====================================================
    # KOMPONEN UI
    # =====================================================

    def clear_window(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def make_button(self, parent, text, command, color=TEAL, width=None, font_size=10):
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=color,
            fg=WHITE,
            activebackground=LIGHT,
            activeforeground=WHITE,
            font=(FONT, font_size, "bold"),
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=16,
            pady=11,
        )

        if width:
            button.configure(width=width)

        button.bind("<Enter>", lambda event: button.configure(bg=LIGHT))
        button.bind("<Leave>", lambda event: button.configure(bg=color))

        return button

    def make_entry(
        self, parent, label, variable=None, show=None, width=35, padx=0,
        label_size=10, input_size=11, top_pad=10
    ):
        tk.Label(
            parent,
            text=label,
            bg=WHITE,
            fg=TEXT,
            font=(FONT, label_size, "bold"),
        ).pack(anchor="w", pady=(top_pad, 6), padx=padx)

        entry = tk.Entry(
            parent,
            textvariable=variable,
            show=show,
            width=width,
            font=(FONT, input_size),
            relief="solid",
            bd=1,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=TEAL,
        )

        entry.pack(fill="x", ipady=8, padx=padx)

        return entry

    def make_title(self, parent, title, subtitle=""):
        header = tk.Frame(parent, bg=WHITE)
        header.pack(fill="x", padx=25, pady=(22, 18))

        tk.Label(
            header,
            text=title,
            bg=WHITE,
            fg=DARK,
            font=(FONT, 22, "bold"),
        ).pack(anchor="w")

        if subtitle:
            tk.Label(
                header,
                text=subtitle,
                bg=WHITE,
                fg=GRAY,
                font=(FONT, 10),
            ).pack(anchor="w", pady=(5, 0))

        return header

    def make_card(self, parent, title, value, subtitle, accent=TEAL):
        card = tk.Frame(
            parent,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )

        tk.Frame(card, bg=accent, height=4).pack(fill="x")

        tk.Label(
            card, text=title, bg=WHITE, fg=GRAY, font=(FONT, 9, "bold")
        ).pack(anchor="w", padx=17, pady=(12, 4))

        tk.Label(
            card, text=str(value), bg=WHITE, fg=accent, font=(FONT, 24, "bold")
        ).pack(anchor="w", padx=17)

        tk.Label(
            card, text=subtitle, bg=WHITE, fg=GRAY, font=(FONT, 9)
        ).pack(anchor="w", padx=17, pady=(3, 14))

        return card

    def show_loading(self, message, callback, duration=200):
        overlay = tk.Frame(self.root, bg=BG)
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

        center = tk.Frame(
            overlay,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )

        center.place(relx=0.5, rely=0.5, anchor="center", width=390, height=220)

        tk.Label(
            center, text="SPK BANSOS", bg=WHITE, fg=TEAL, font=(FONT, 22, "bold")
        ).pack(pady=(30, 10))

        tk.Label(
            center, text=message, bg=WHITE, fg=GRAY, font=(FONT, 10)
        ).pack(pady=5)

        progress = ttk.Progressbar(
            center, mode="determinate", maximum=100, length=300
        )
        progress.pack(pady=18)

        percent = tk.Label(
            center, text="0%", bg=WHITE, fg=TEAL, font=(FONT, 10, "bold")
        )
        percent.pack()

        steps = 10
        delay = max(1, duration // steps)

        def animate(value=0):
            progress["value"] = value
            percent.config(text=f"{value}%")

            if value < 100:
                overlay.after(delay, lambda: animate(min(100, value + 10)))
            else:
                overlay.destroy()
                callback()

        animate()

    # =====================================================
    # LOGIN (TULISAN BERJARAK + LEBIH BESAR + ILUSTRASI)
    # =====================================================

    def show_login(self):
        self.clear_window()

        bg_canvas = tk.Canvas(self.root, highlightthickness=0, bd=0)
        bg_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        bg_canvas.bind(
            "<Configure>", lambda event: self.draw_auth_background(bg_canvas)
        )

        card = tk.Frame(
            bg_canvas,
            bg=WHITE,
            highlightbackground="#BBD6D6",
            highlightthickness=2,
        )

        card.place(relx=0.69, rely=0.5, anchor="center", width=485, height=595)
        tk.Frame(card, bg=TEAL, height=6).pack(fill="x")

        tk.Label(
            card, text="🔐", bg=WHITE, fg=TEAL, font=(FONT, 34)
        ).pack(pady=(20, 4))

        tk.Label(
            card,
            text=spaced_text("LOGIN OPERATOR"),
            bg=WHITE,
            fg=DARK,
            font=(FONT, 21, "bold"),
        ).pack(pady=(4, 8))

        tk.Label(
            card,
            text="Masuk  ke  sistem  untuk  mengelola  data  &  SAW",
            bg=WHITE,
            fg=GRAY,
            font=(FONT, 11),
        ).pack(pady=(0, 16))

        form = tk.Frame(card, bg=WHITE)
        form.pack(fill="x", padx=44)

        self.login_username = tk.StringVar()
        self.login_password = tk.StringVar()

        self.make_entry(
            form,
            spaced_text("USERNAME"),
            self.login_username,
            label_size=10,
            input_size=12,
            top_pad=12,
        )
        password_entry = self.make_entry(
            form,
            spaced_text("PASSWORD"),
            self.login_password,
            show="*",
            label_size=10,
            input_size=12,
            top_pad=16,
        )

        password_entry.bind("<Return>", lambda event: self.process_login())

        self.make_button(
            card,
            spaced_text("MASUK"),
            self.process_login,
            font_size=11,
        ).pack(fill="x", padx=44, pady=(28, 14))

        tk.Button(
            card,
            text="Belum punya akun?  Daftar sekarang",
            command=self.show_register,
            bg=WHITE,
            fg=TEAL,
            activebackground=WHITE,
            activeforeground=LIGHT,
            font=(FONT, 11, "bold"),
            relief="flat",
            cursor="hand2",
        ).pack(pady=6)

        tk.Label(
            card,
            text=spaced_text("SPK BANSOS  •  METODE SAW"),
            bg=WHITE,
            fg=GRAY,
            font=(FONT, 9, "bold"),
        ).pack(side="bottom", pady=16)

    def process_login(self):
        username = self.login_username.get().strip()
        password = self.login_password.get()

        if not username or not password:
            messagebox.showwarning(
                "Peringatan", "Username dan password wajib diisi."
            )
            return

        self.show_loading(
            "Sedang memeriksa akun...",
            lambda: self.finish_login(username, password),
        )

    def finish_login(self, username, password):
        account = authenticate(username, password)

        if not account:
            messagebox.showerror(
                "Login gagal",
                "Username atau password salah.\n\n"
                "Jika akun dibuat dengan versi aplikasi lama, "
                "daftar ulang dengan username baru.",
            )
            return

        self.current_user = account
        self.navigate_initial("Dashboard")

    # =====================================================
    # REGISTER
    # =====================================================

    def show_register(self):
        self.clear_window()

        bg_canvas = tk.Canvas(self.root, highlightthickness=0, bd=0)
        bg_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        bg_canvas.bind(
            "<Configure>", lambda event: self.draw_auth_background(bg_canvas)
        )

        card = tk.Frame(
            bg_canvas,
            bg=WHITE,
            highlightbackground="#BBD6D6",
            highlightthickness=2,
        )

        card.place(relx=0.69, rely=0.5, anchor="center", width=505, height=700)
        tk.Frame(card, bg=TEAL, height=6).pack(fill="x")

        tk.Label(
            card,
            text=spaced_text("BUAT AKUN"),
            bg=WHITE,
            fg=DARK,
            font=(FONT, 21, "bold"),
        ).pack(pady=(16, 4))

        tk.Label(
            card,
            text="Daftarkan akun operator untuk mengakses sistem",
            bg=WHITE,
            fg=GRAY,
            font=(FONT, 10),
        ).pack(pady=(0, 8))

        form = tk.Frame(card, bg=WHITE)
        form.pack(fill="x", padx=44)

        self.reg_username = tk.StringVar()
        self.reg_name = tk.StringVar()
        self.reg_email = tk.StringVar()
        self.reg_password = tk.StringVar()
        self.reg_confirm = tk.StringVar()

        self.make_entry(form, "Username", self.reg_username, label_size=10, input_size=11, top_pad=8)
        self.make_entry(form, "Nama lengkap", self.reg_name, label_size=10, input_size=11, top_pad=8)
        self.make_entry(form, "Email", self.reg_email, label_size=10, input_size=11, top_pad=8)
        self.make_entry(form, "Password", self.reg_password, show="*", label_size=10, input_size=11, top_pad=8)
        self.make_entry(form, "Konfirmasi password", self.reg_confirm, show="*", label_size=10, input_size=11, top_pad=8)

        self.make_button(
            card, spaced_text("DAFTAR"), self.process_register, font_size=11
        ).pack(fill="x", padx=44, pady=(20, 8))

        tk.Button(
            card,
            text="Kembali ke Login",
            command=self.show_login,
            bg=WHITE,
            fg=TEAL,
            font=(FONT, 10, "bold"),
            relief="flat",
            cursor="hand2",
        ).pack(pady=4)

    def process_register(self):
        username = self.reg_username.get().strip()
        full_name = self.reg_name.get().strip()
        email = self.reg_email.get().strip()
        password = self.reg_password.get()
        confirm = self.reg_confirm.get()

        if not username or not full_name or not password:
            messagebox.showwarning(
                "Peringatan", "Username, nama, dan password wajib diisi."
            )
            return

        if len(username) < 4:
            messagebox.showwarning("Peringatan", "Username minimal 4 karakter.")
            return

        if len(password) < 8:
            messagebox.showwarning("Peringatan", "Password minimal 8 karakter.")
            return

        if password != confirm:
            messagebox.showerror("Peringatan", "Konfirmasi password tidak sama.")
            return

        self.show_loading(
            "Sedang membuat akun...",
            lambda: self.finish_register(username, full_name, email, password),
        )

    def finish_register(self, username, full_name, email, password):
        success, message = create_account(username, full_name, email, password)

        if success:
            messagebox.showinfo("Registrasi berhasil", message)
            self.show_login()
        else:
            messagebox.showerror("Registrasi gagal", message)

    # =====================================================
    # LAYOUT APLIKASI
    # =====================================================

    def show_layout(self):
        self.clear_window()

        self.sidebar = tk.Frame(self.root, bg=DARK, width=235)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=TEAL)
        brand.pack(fill="x", padx=12, pady=18)

        tk.Label(
            brand,
            text="🏠 SPK BANSOS",
            bg=TEAL,
            fg=WHITE,
            font=(FONT, 17, "bold"),
        ).pack(pady=(16, 4))

        tk.Label(
            brand,
            text="DECISION SUPPORT SYSTEM",
            bg=TEAL,
            fg="#D5EEEE",
            font=(FONT, 8),
        ).pack(pady=(0, 15))

        tk.Label(
            self.sidebar,
            text="MENU UTAMA",
            bg=DARK,
            fg="#B8DADA",
            font=(FONT, 9, "bold"),
        ).pack(anchor="w", padx=20, pady=(10, 10))

        self.menu_items = [
            ("▦", "Dashboard"),
            ("＋", "Input Data"),
            ("∑", "Perhitungan SAW"),
            ("✎", "Edit Data"),
            ("▤", "Data Tersimpan"),
            ("♙", "Profil Pengguna"),
            ("⚙", "Pengaturan"),
        ]

        self.nav_buttons = {}

        for icon, name in self.menu_items:
            button = tk.Button(
                self.sidebar,
                text=f"  {icon}     {name}",
                anchor="w",
                bg=DARK,
                fg=WHITE,
                activebackground=LIGHT,
                activeforeground=WHITE,
                font=(FONT, 10, "bold"),
                relief="flat",
                bd=0,
                cursor="hand2",
                padx=15,
                pady=13,
                command=lambda n=name: self.navigate(n),
            )

            button.pack(fill="x", padx=10, pady=3)
            self.nav_buttons[name] = button

            button.bind(
                "<Enter>",
                lambda event, b=button, n=name: (
                    b.configure(bg=LIGHT) if self.current_page != n else None
                ),
            )

            button.bind("<Leave>", lambda event: self.update_nav_style())

        tk.Frame(self.sidebar, bg=DARK).pack(expand=True, fill="both")

        tk.Label(
            self.sidebar,
            text=f"👤 {self.current_user['full_name']}",
            bg=DARK,
            fg=WHITE,
            font=(FONT, 9, "bold"),
            wraplength=200,
        ).pack(pady=(0, 4))

        tk.Label(
            self.sidebar,
            text="@" + self.current_user["username"],
            bg=DARK,
            fg="#B8DADA",
            font=(FONT, 8),
        ).pack(pady=(0, 12))

        self.make_button(
            self.sidebar, "↪ LOGOUT", self.logout, color="#8D3333"
        ).pack(fill="x", padx=15, pady=(0, 20))

        self.content = tk.Frame(self.root, bg=BG)
        self.content.pack(side="right", fill="both", expand=True)

    def update_nav_style(self):
        for name, button in self.nav_buttons.items():
            if name == self.current_page:
                button.configure(bg=LIGHT, fg=WHITE)
            else:
                button.configure(bg=DARK, fg=WHITE)

    def navigate(self, page):
        self.current_page = page
        self.update_nav_style()
        self.render_page(page)

    def render_page(self, page):
        for widget in self.content.winfo_children():
            widget.destroy()

        self.current_page = page
        self.update_nav_style()

        pages = {
            "Dashboard": self.show_dashboard,
            "Input Data": self.show_input_page,
            "Perhitungan SAW": self.show_saw_page,
            "Edit Data": self.show_edit_page,
            "Data Tersimpan": self.show_data_page,
            "Profil Pengguna": self.show_profile_page,
            "Pengaturan": self.show_settings_page,
        }

        pages[page]()

    def navigate_initial(self, page):
        self.show_layout()
        self.render_page(page)

    # =====================================================
    # DASHBOARD PROFESIONAL
    # =====================================================

    def show_dashboard(self):
        for widget in self.content.winfo_children():
            widget.destroy()

        header = tk.Frame(
            self.content,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        header.pack(fill="x", padx=25, pady=(20, 12))

        header_left = tk.Frame(header, bg=WHITE)
        header_left.pack(side="left", fill="both", expand=True, padx=22, pady=16)

        tk.Label(
            header_left,
            text="Dashboard Ringkasan",
            bg=WHITE,
            fg=DARK,
            font=(FONT, 21, "bold"),
        ).pack(anchor="w")

        tanggal_str = datetime.now().strftime("%d %B %Y")
        tk.Label(
            header_left,
            text=(
                f"Operator: {self.current_user['full_name']}  •  "
                f"Periode: {tanggal_str}  •  Metode: Simple Additive Weighting"
            ),
            bg=WHITE,
            fg=GRAY,
            font=(FONT, 9),
        ).pack(anchor="w", pady=(4, 0))

        header_right = tk.Frame(header, bg=WHITE)
        header_right.pack(side="right", padx=20, pady=16)

        self.make_button(
            header_right, "+ INPUT DATA", lambda: self.navigate("Input Data")
        ).pack(side="left", padx=(0, 8))

        self.make_button(
            header_right,
            "HITUNG SAW",
            lambda: self.navigate("Perhitungan SAW"),
            color=DARK,
        ).pack(side="left")

        records = get_all_applicants(self.current_user["id"])
        histories = get_calculation_history(self.current_user["id"])

        kategori_counts = {
            "Prioritas Utama": 0,
            "Prioritas Sedang": 0,
            "Prioritas Rendah": 0,
        }
        for rec in records:
            kat = resolve_category_label(rec)
            kategori_counts[kat] = kategori_counts.get(kat, 0) + 1

        cards = tk.Frame(self.content, bg=BG)
        cards.pack(fill="x", padx=20, pady=4)
        cards.grid_columnconfigure((0, 1, 2, 3), weight=1)

        metrics = [
            ("TOTAL CALON PENERIMA", len(records), "Data terverifikasi sistem", TEAL),
            (
                "PRIORITAS UTAMA",
                kategori_counts["Prioritas Utama"],
                "Kebutuhan & kerentanan tinggi",
                RED,
            ),
            (
                "RIWAYAT PERHITUNGAN",
                len(histories),
                "Hasil SAW tersimpan",
                LIGHT,
            ),
            ("STATUS SISTEM", "AKTIF", "10 kriteria siap digunakan", GREEN),
        ]

        for index, (title, val, sub, accent) in enumerate(metrics):
            card = self.make_card(cards, title, val, sub, accent=accent)
            card.grid(row=0, column=index, sticky="nsew", padx=6, pady=6)

        dist_card = tk.Frame(
            self.content,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        dist_card.pack(fill="x", padx=26, pady=(8, 10))

        tk.Label(
            dist_card,
            text="Distribusi Kategori Kelayakan Calon Penerima",
            bg=WHITE,
            fg=DARK,
            font=(FONT, 12, "bold"),
        ).pack(anchor="w", padx=18, pady=(12, 8))

        total_rec = len(records)
        dist_grid = tk.Frame(dist_card, bg=WHITE)
        dist_grid.pack(fill="x", padx=18, pady=(0, 14))
        dist_grid.grid_columnconfigure((0, 1, 2), weight=1)

        dist_items = [
            ("Prioritas Utama", RED, "#FDECEC"),
            ("Prioritas Sedang", AMBER, "#FEF6E6"),
            ("Prioritas Rendah", GREEN, "#E8F6EE"),
        ]

        for idx, (kat_name, kat_color, kat_bg) in enumerate(dist_items):
            cnt = kategori_counts[kat_name]
            pct = (cnt / total_rec * 100) if total_rec > 0 else 0

            box = tk.Frame(
                dist_grid,
                bg="#F9FCFC",
                highlightbackground=BORDER,
                highlightthickness=1,
            )
            box.grid(row=0, column=idx, sticky="nsew", padx=5)

            top_row = tk.Frame(box, bg="#F9FCFC")
            top_row.pack(fill="x", padx=12, pady=(10, 4))

            tk.Label(
                top_row,
                text=kat_name,
                bg=kat_bg,
                fg=kat_color,
                font=(FONT, 9, "bold"),
                padx=8,
                pady=2,
            ).pack(side="left")

            tk.Label(
                top_row,
                text=f"{cnt} ({pct:.0f}%)",
                bg="#F9FCFC",
                fg=TEXT,
                font=(FONT, 10, "bold"),
            ).pack(side="right")

            bar_bg = tk.Frame(box, bg="#E2ECEC", height=7)
            bar_bg.pack(fill="x", padx=12, pady=(4, 10))
            if pct > 0:
                tk.Frame(bar_bg, bg=kat_color, height=7).place(
                    relx=0, rely=0, relwidth=max(0.04, pct / 100), relheight=1
                )

        section = tk.Frame(
            self.content,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        section.pack(fill="both", expand=True, padx=26, pady=(4, 10))

        sec_head = tk.Frame(section, bg=WHITE)
        sec_head.pack(fill="x", padx=18, pady=(12, 8))

        tk.Label(
            sec_head,
            text="Data Calon Penerima Terbaru",
            bg=WHITE,
            fg=DARK,
            font=(FONT, 13, "bold"),
        ).pack(side="left")

        tk.Button(
            sec_head,
            text="Lihat Semua →",
            command=lambda: self.navigate("Data Tersimpan"),
            bg=WHITE,
            fg=TEAL,
            activebackground=WHITE,
            activeforeground=LIGHT,
            font=(FONT, 9, "bold"),
            relief="flat",
            cursor="hand2",
        ).pack(side="right")

        columns = (
            "id", "nama", "umur", "pendapatan",
            "pekerjaan", "desil", "kategori",
        )

        table = ttk.Treeview(
            section, columns=columns, show="headings", height=9
        )

        headings = {
            "id": "ID",
            "nama": "Nama Lengkap",
            "umur": "Umur",
            "pendapatan": "Pendapatan",
            "pekerjaan": "Pekerjaan",
            "desil": "Desil",
            "kategori": "Kategori",
        }

        for col in columns:
            table.heading(col, text=headings[col])
            table.column(col, width=125, anchor="center")

        table.column("id", width=65, anchor="center")
        table.column("nama", width=210, anchor="w")
        table.column("kategori", width=150, anchor="center")
        table.pack(fill="both", expand=True, padx=15, pady=(0, 14))

        for record in records[:10]:
            table.insert(
                "",
                "end",
                values=(
                    record["id"],
                    record["nama"],
                    record["umur"],
                    format_rupiah(record["pendapatan"]),
                    record["pekerjaan"],
                    record["desil"],
                    resolve_category_label(record),
                ),
            )

        if not records:
            tk.Label(
                section,
                text="Belum ada data calon penerima. Klik '+ INPUT DATA' untuk memulai.",
                bg=WHITE,
                fg=GRAY,
                font=(FONT, 10),
            ).pack(pady=10)

        tk.Label(
            self.content,
            text="SPK BANTUAN SOSIAL | METODE SIMPLE ADDITIVE WEIGHTING",
            bg=BG,
            fg=GRAY,
            font=(FONT, 8),
        ).pack(pady=(0, 8))

    # =====================================================
    # INPUT DATA + DETEKSI KATEGORI OTOMATIS
    # =====================================================

    def show_input_page(self):
        self.make_title(
            self.content,
            "Input Data Calon Penerima",
            "Masukkan informasi calon penerima; kategori kelayakan terdeteksi otomatis.",
        )

        self.build_applicant_form(self.content, None)

    def build_applicant_form(self, parent, existing, on_save=None):
        existing = existing or {}
        user_weights = load_weights(self.current_user["id"])

        form = tk.Frame(parent, bg=WHITE)
        form.pack(fill="both", expand=True, padx=30, pady=(0, 20))

        canvas = tk.Canvas(form, bg=WHITE, highlightthickness=0)
        scrollbar = ttk.Scrollbar(form, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=WHITE)

        window_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        inner.bind(
            "<Configure>",
            lambda event: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(window_id, width=event.width),
        )
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        tk.Label(
            inner,
            text="A. IDENTITAS CALON PENERIMA",
            bg=WHITE,
            fg=TEAL,
            font=(FONT, 13, "bold"),
        ).pack(anchor="w", padx=20, pady=(20, 10))

        fields = {}

        columns_frame = tk.Frame(inner, bg=WHITE)
        columns_frame.pack(fill="x")

        left = tk.Frame(columns_frame, bg=WHITE)
        right = tk.Frame(columns_frame, bg=WHITE)

        left.pack(side="left", fill="both", expand=True, padx=20, anchor="n")
        right.pack(side="left", fill="both", expand=True, padx=20, anchor="n")

        def add_text(parent_frame, key, label, default=""):
            tk.Label(
                parent_frame,
                text=label,
                bg=WHITE,
                fg=TEXT,
                font=(FONT, 10, "bold"),
            ).pack(anchor="w", pady=(10, 4))

            var = tk.StringVar(
                value=str(default if default is not None else "")
            )

            entry = tk.Entry(
                parent_frame,
                textvariable=var,
                font=(FONT, 10),
                relief="solid",
                bd=1,
            )

            entry.pack(fill="x", ipady=7)
            fields[key] = var

        def add_combo(parent_frame, key, label, values, default=None):
            tk.Label(
                parent_frame,
                text=label,
                bg=WHITE,
                fg=TEXT,
                font=(FONT, 10, "bold"),
            ).pack(anchor="w", pady=(10, 4))

            var = tk.StringVar(
                value=default if default in values else values[0]
            )

            combo = ttk.Combobox(
                parent_frame,
                textvariable=var,
                values=values,
                state="readonly",
                font=(FONT, 10),
            )

            combo.pack(fill="x", ipady=5)
            fields[key] = var

        try:
            pendapatan_default = int(float(existing.get("pendapatan") or 0))
        except (TypeError, ValueError):
            pendapatan_default = 0

        add_text(left, "nama", "Nama lengkap *", existing.get("nama", ""))
        add_text(left, "kode_keluarga", "Kode keluarga", existing.get("kode_keluarga") or "")
        add_text(left, "umur", "Umur (tahun)", existing.get("umur", 35))
        add_text(left, "pendapatan", "Pendapatan per bulan (Rp)", pendapatan_default)
        add_combo(left, "pekerjaan", "Pekerjaan", OPTIONS["pekerjaan"], existing.get("pekerjaan"))

        add_combo(right, "perkawinan", "Status perkawinan", OPTIONS["perkawinan"], existing.get("perkawinan"))
        add_combo(
            right,
            "desil",
            "Desil kesejahteraan",
            [str(i) for i in range(1, 11)],
            str(existing.get("desil", 1)),
        )
        add_combo(right, "tempat_tinggal", "Kondisi tempat tinggal", OPTIONS["tempat_tinggal"], existing.get("tempat_tinggal"))
        add_text(right, "tanggungan", "Jumlah tanggungan", existing.get("tanggungan", 0))
        add_combo(right, "pendidikan", "Pendidikan", OPTIONS["pendidikan"], existing.get("pendidikan"))
        add_combo(right, "disabilitas", "Disabilitas", OPTIONS["disabilitas"], existing.get("disabilitas"))
        add_combo(right, "aset", "Kondisi aset", OPTIONS["aset"], existing.get("aset"))

        cat_banner = tk.Frame(
            inner,
            bg="#F8FCFC",
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        cat_banner.pack(fill="x", padx=20, pady=(20, 4))

        cat_left = tk.Frame(cat_banner, bg="#F8FCFC")
        cat_left.pack(side="left", fill="both", expand=True, padx=16, pady=12)

        tk.Label(
            cat_left,
            text="DETEKSI KATEGORI OTOMATIS SAAT INPUT",
            bg="#F8FCFC",
            fg=GRAY,
            font=(FONT, 9, "bold"),
        ).pack(anchor="w")

        cat_badge_var = tk.StringVar(value="Prioritas Sedang")
        cat_badge = tk.Label(
            cat_left,
            textvariable=cat_badge_var,
            bg="#FEF6E6",
            fg=AMBER,
            font=(FONT, 12, "bold"),
            padx=10,
            pady=4,
        )
        cat_badge.pack(anchor="w", pady=(6, 4))

        cat_reason_var = tk.StringVar(value="")
        tk.Label(
            cat_left,
            textvariable=cat_reason_var,
            bg="#F8FCFC",
            fg=TEXT,
            font=(FONT, 9),
        ).pack(anchor="w")

        def parse_form_preview():
            def safe_int(val, fallback):
                try:
                    return int(str(val).strip())
                except (ValueError, TypeError):
                    return fallback

            def safe_float(val, fallback):
                try:
                    cleaned = str(val).strip().replace(".", "").replace(",", "")
                    return float(cleaned)
                except (ValueError, TypeError):
                    return fallback

            return {
                "umur": safe_int(fields["umur"].get(), 35),
                "pendapatan": safe_float(fields["pendapatan"].get(), 0.0),
                "pekerjaan": fields["pekerjaan"].get(),
                "perkawinan": fields["perkawinan"].get(),
                "desil": safe_int(fields["desil"].get(), 1),
                "tempat_tinggal": fields["tempat_tinggal"].get(),
                "tanggungan": safe_int(fields["tanggungan"].get(), 0),
                "pendidikan": fields["pendidikan"].get(),
                "disabilitas": fields["disabilitas"].get(),
                "aset": fields["aset"].get(),
            }

        def refresh_category_preview(*args):
            info = classify_applicant_category(parse_form_preview(), user_weights)
            cat_badge_var.set(f"{info['label']}  (Skor: {info['skor_rata']:.2f}/5.00)")
            cat_badge.configure(bg=info["badge_bg"], fg=info["color"])
            cat_reason_var.set(info["reason"])
            return info["label"]

        for var in fields.values():
            var.trace_add("write", refresh_category_preview)

        refresh_category_preview()

        tk.Label(
            inner,
            text="B. CATATAN PETUGAS",
            bg=WHITE,
            fg=TEAL,
            font=(FONT, 13, "bold"),
        ).pack(anchor="w", padx=20, pady=(20, 8))

        note = tk.Text(inner, height=4, font=(FONT, 10), relief="solid", bd=1)
        note.pack(fill="x", padx=20, pady=(0, 20))
        note.insert("1.0", existing.get("catatan") or "")

        def save():
            try:
                data = {key: var.get().strip() for key, var in fields.items()}

                if not data["nama"]:
                    messagebox.showwarning("Peringatan", "Nama wajib diisi.")
                    return

                try:
                    data["umur"] = int(data["umur"])
                    data["pendapatan"] = float(
                        data["pendapatan"].replace(".", "").replace(",", "")
                    )
                    data["desil"] = int(data["desil"])
                    data["tanggungan"] = int(data["tanggungan"])
                except ValueError:
                    raise ValueError(
                        "Umur, pendapatan, dan tanggungan harus berupa angka."
                    )

                if not 0 <= data["umur"] <= 120:
                    raise ValueError("Umur harus antara 0 sampai 120.")

                if data["pendapatan"] < 0:
                    raise ValueError("Pendapatan tidak boleh negatif.")

                if not 1 <= data["desil"] <= 10:
                    raise ValueError("Desil harus antara 1 sampai 10.")

                if data["tanggungan"] < 0:
                    raise ValueError("Tanggungan tidak boleh negatif.")

                kategori_info = classify_applicant_category(data, user_weights)
                data["kategori"] = kategori_info["label"]
                data["catatan"] = note.get("1.0", "end").strip()

                self.show_loading(
                    "Menyimpan data & kategori...",
                    lambda: self.finish_save(data, existing, on_save),
                )

            except ValueError as error:
                messagebox.showerror("Data tidak valid", str(error))

        self.make_button(inner, "💾 SIMPAN DATA", save).pack(
            fill="x", padx=20, pady=(5, 25)
        )

    def finish_save(self, data, existing, on_save):
        try:
            kategori = data.get("kategori") or classify_applicant_category(data)["label"]
            if existing:
                update_applicant_db(
                    self.current_user["id"], existing["id"], data
                )
                message = f"Data berhasil diperbarui.\nKategori terdeteksi: {kategori}"
            else:
                insert_applicant(self.current_user["id"], data)
                message = f"Data berhasil disimpan.\nKategori terdeteksi: {kategori}"

            messagebox.showinfo("Berhasil", message)

            if on_save:
                on_save()
            else:
                self.navigate("Data Tersimpan")

        except Exception as error:
            messagebox.showerror("Kesalahan", str(error))

    # =====================================================
    # EDIT DATA
    # =====================================================

    def show_edit_page(self):
        self.make_title(self.content, "Edit Data", "Pilih data yang ingin diperbarui.")

        records = get_all_applicants(self.current_user["id"])

        if not records:
            tk.Label(
                self.content,
                text="Belum ada data untuk diedit.",
                bg=BG,
                fg=GRAY,
                font=(FONT, 12),
            ).pack(pady=40)
            return

        options = {
            f"#{r['id']} - {r['nama']} [{resolve_category_label(r)}]": r["id"]
            for r in records
        }

        selected = tk.StringVar(value=list(options.keys())[0])

        top = tk.Frame(self.content, bg=WHITE)
        top.pack(fill="x", padx=30, pady=(0, 15))

        ttk.Combobox(
            top,
            textvariable=selected,
            values=list(options.keys()),
            state="readonly",
            font=(FONT, 10),
        ).pack(side="left", fill="x", expand=True, padx=15, pady=15)

        def open_edit():
            record_id = options[selected.get()]
            record = get_one_applicant(self.current_user["id"], record_id)

            for widget in self.content.winfo_children()[1:]:
                widget.destroy()

            self.build_applicant_form(self.content, record)

        self.make_button(top, "PILIH DATA", open_edit).pack(
            side="right", padx=15, pady=10
        )

    # =====================================================
    # DATA TERSIMPAN
    # =====================================================

    def show_data_page(self):
        self.make_title(
            self.content,
            "Data Tersimpan",
            "Cari, lihat kategori, ekspor, dan hapus data calon penerima.",
        )

        records = get_all_applicants(self.current_user["id"])

        search_frame = tk.Frame(self.content, bg=BG)
        search_frame.pack(fill="x", padx=30, pady=10)

        tk.Label(
            search_frame,
            text="Cari nama / kode keluarga / kategori:",
            bg=BG,
            fg=TEXT,
            font=(FONT, 10, "bold"),
        ).pack(side="left")

        search_var = tk.StringVar()

        search_entry = tk.Entry(
            search_frame,
            textvariable=search_var,
            font=(FONT, 10),
            relief="solid",
            bd=1,
        )

        search_entry.pack(side="left", fill="x", expand=True, padx=10, ipady=7)

        table_frame = tk.Frame(self.content, bg=WHITE)
        table_frame.pack(fill="both", expand=True, padx=30, pady=10)

        columns = (
            "id", "nama", "umur", "pendapatan",
            "pekerjaan", "desil", "tanggungan", "kategori",
        )

        table = ttk.Treeview(table_frame, columns=columns, show="headings")

        headings = {
            "id": "ID",
            "nama": "Nama",
            "umur": "Umur",
            "pendapatan": "Pendapatan",
            "pekerjaan": "Pekerjaan",
            "desil": "Desil",
            "tanggungan": "Tanggungan",
            "kategori": "Kategori",
        }

        for col in columns:
            table.heading(col, text=headings[col])
            table.column(col, width=115, anchor="center")

        table.column("nama", width=185, anchor="w")
        table.column("kategori", width=145, anchor="center")

        scrollbar = ttk.Scrollbar(
            table_frame, orient="vertical", command=table.yview
        )

        table.configure(yscrollcommand=scrollbar.set)

        table.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        scrollbar.pack(side="right", fill="y")

        def populate(keyword=""):
            for item in table.get_children():
                table.delete(item)

            for record in records:
                kat = resolve_category_label(record)
                text = (
                    f"{record['nama']} {record.get('kode_keluarga') or ''} {kat}"
                ).lower()

                if keyword.lower() not in text:
                    continue

                table.insert(
                    "",
                    "end",
                    iid=str(record["id"]),
                    values=(
                        record["id"],
                        record["nama"],
                        record["umur"],
                        format_rupiah(record["pendapatan"]),
                        record["pekerjaan"],
                        record["desil"],
                        record["tanggungan"],
                        kat,
                    ),
                )

        populate()

        search_var.trace_add(
            "write", lambda *args: populate(search_var.get())
        )

        button_frame = tk.Frame(self.content, bg=BG)
        button_frame.pack(fill="x", padx=30, pady=12)

        def selected_record():
            selected = table.selection()

            if not selected:
                messagebox.showwarning("Peringatan", "Pilih data terlebih dahulu.")
                return None

            return get_one_applicant(self.current_user["id"], int(selected[0]))

        def detail():
            record = selected_record()

            if not record:
                return

            kat = resolve_category_label(record)
            text = "\n".join([
                f"Nama: {record['nama']}",
                f"Kode keluarga: {record['kode_keluarga']}",
                f"Kategori: {kat}",
                f"Umur: {record['umur']}",
                f"Pendapatan: {format_rupiah(record['pendapatan'])}",
                f"Pekerjaan: {record['pekerjaan']}",
                f"Status perkawinan: {record['perkawinan']}",
                f"Desil: {record['desil']}",
                f"Tempat tinggal: {record['tempat_tinggal']}",
                f"Tanggungan: {record['tanggungan']}",
                f"Pendidikan: {record['pendidikan']}",
                f"Disabilitas: {record['disabilitas']}",
                f"Aset: {record['aset']}",
                f"Catatan: {record['catatan']}",
            ])

            messagebox.showinfo("Detail Data", text)

        def edit():
            record = selected_record()

            if not record:
                return

            for widget in self.content.winfo_children():
                widget.destroy()

            self.make_title(
                self.content,
                "Edit Data",
                f"Mengubah data #{record['id']} - {record['nama']}",
            )

            self.build_applicant_form(
                self.content,
                record,
                on_save=lambda: self.navigate("Data Tersimpan"),
            )

        def delete():
            record = selected_record()

            if not record:
                return

            confirm = messagebox.askyesno(
                "Konfirmasi", f"Yakin ingin menghapus data {record['nama']}?"
            )

            if confirm:
                delete_applicant_db(self.current_user["id"], record["id"])
                messagebox.showinfo("Berhasil", "Data berhasil dihapus.")
                self.render_page("Data Tersimpan")

        def export_csv():
            import csv
            from tkinter import filedialog

            filename = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV Files", "*.csv")],
                initialfile="data_bansos.csv",
            )

            if not filename:
                return

            with open(filename, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)

                writer.writerow([
                    "ID", "Nama", "Kode Keluarga", "Kategori", "Umur",
                    "Pendapatan", "Pekerjaan", "Status Perkawinan", "Desil",
                    "Tempat Tinggal", "Tanggungan", "Pendidikan",
                    "Disabilitas", "Aset", "Catatan",
                ])

                for record in records:
                    writer.writerow([
                        record["id"],
                        record["nama"],
                        record["kode_keluarga"],
                        resolve_category_label(record),
                        record["umur"],
                        record["pendapatan"],
                        record["pekerjaan"],
                        record["perkawinan"],
                        record["desil"],
                        record["tempat_tinggal"],
                        record["tanggungan"],
                        record["pendidikan"],
                        record["disabilitas"],
                        record["aset"],
                        record["catatan"],
                    ])

            messagebox.showinfo("Berhasil", "Data berhasil diekspor.")

        self.make_button(button_frame, "DETAIL", detail).pack(side="left", padx=5)
        self.make_button(button_frame, "EDIT DATA", edit).pack(side="left", padx=5)
        self.make_button(button_frame, "HAPUS DATA", delete, color=RED).pack(
            side="left", padx=5
        )
        self.make_button(button_frame, "EKSPOR CSV", export_csv).pack(
            side="right", padx=5
        )

        tk.Label(
            self.content,
            text=f"Total data: {len(records)}",
            bg=BG,
            fg=GRAY,
            font=(FONT, 9),
        ).pack(anchor="e", padx=35, pady=5)

    # =====================================================
    # PERHITUNGAN SAW
    # =====================================================

    def show_saw_page(self):
        self.make_title(
            self.content,
            "Perhitungan Metode SAW",
            "Hitung nilai preferensi, lihat matriks normalisasi, dan simpan hasil ranking.",
        )

        self.last_saw_results = None
        records = get_all_applicants(self.current_user["id"])

        if not records:
            empty_box = tk.Frame(
                self.content,
                bg=WHITE,
                highlightbackground=BORDER,
                highlightthickness=1,
            )
            empty_box.pack(fill="x", padx=30, pady=30)

            tk.Label(
                empty_box,
                text="Belum ada data calon penerima untuk dihitung.",
                bg=WHITE,
                fg=TEXT,
                font=(FONT, 12, "bold"),
            ).pack(pady=(24, 8))

            self.make_button(
                empty_box, "+ INPUT DATA SEKARANG", lambda: self.navigate("Input Data")
            ).pack(pady=(0, 24))
            return

        weights = load_weights(self.current_user["id"])
        total = sum(weights.values())
        kategori_map = {r["id"]: resolve_category_label(r) for r in records}

        info = tk.Frame(
            self.content,
            bg=WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        info.pack(fill="x", padx=30, pady=(0, 8))

        tk.Label(
            info,
            text=(
                f"Jumlah alternatif: {len(records)}     |     "
                f"Jumlah kriteria: {len(DEFAULT_WEIGHTS)}     |     "
                f"Total bobot: {total:.2f}"
            ),
            bg=WHITE,
            fg=TEAL,
            font=(FONT, 11, "bold"),
        ).pack(padx=15, pady=10)

        detail_frame = tk.Frame(self.content, bg=BG)
        detail_frame.pack(fill="x", padx=25, pady=(0, 6))

        notebook = ttk.Notebook(self.content)
        notebook.pack(fill="both", expand=True, padx=30, pady=(0, 6))

        rank_tab = tk.Frame(notebook, bg=WHITE)
        norm_tab = tk.Frame(notebook, bg=WHITE)
        notebook.add(rank_tab, text="Peringkat & Preferensi SAW")
        notebook.add(norm_tab, text="Matriks Normalisasi (R)")

        columns = ("peringkat", "id", "nama", "kategori", "skor")
        table = ttk.Treeview(rank_tab, columns=columns, show="headings", height=8)

        for col, label in [
            ("peringkat", "Peringkat"),
            ("id", "ID"),
            ("nama", "Nama Calon Penerima"),
            ("kategori", "Kategori"),
            ("skor", "Nilai Preferensi"),
        ]:
            table.heading(col, text=label)
            table.column(col, width=140, anchor="center")

        table.column("peringkat", width=95, anchor="center")
        table.column("id", width=70, anchor="center")
        table.column("nama", width=250, anchor="w")
        table.column("kategori", width=155, anchor="center")
        table.column("skor", width=150, anchor="center")

        table.tag_configure("top1", background="#E6F4F4", foreground=DARK)
        table.tag_configure("normal", background=WHITE, foreground=TEXT)

        r_scroll = ttk.Scrollbar(rank_tab, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=r_scroll.set)
        table.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        r_scroll.pack(side="right", fill="y", padx=(0, 8), pady=10)

        norm_cols = ("nama",) + tuple(DEFAULT_WEIGHTS.keys())
        norm_table = ttk.Treeview(norm_tab, columns=norm_cols, show="headings", height=8)
        norm_table.heading("nama", text="Alternatif")
        norm_table.column("nama", width=170, anchor="w")
        for key in DEFAULT_WEIGHTS:
            norm_table.heading(key, text=CRITERIA_LABELS[key][:10])
            norm_table.column(key, width=82, anchor="center")

        n_scroll_y = ttk.Scrollbar(norm_tab, orient="vertical", command=norm_table.yview)
        n_scroll_x = ttk.Scrollbar(norm_tab, orient="horizontal", command=norm_table.xview)
        norm_table.configure(yscrollcommand=n_scroll_y.set, xscrollcommand=n_scroll_x.set)
        norm_table.pack(side="top", fill="both", expand=True, padx=10, pady=(10, 0))
        n_scroll_x.pack(side="bottom", fill="x", padx=10, pady=(0, 8))

        def render_saw_results():
            try:
                current_weights = load_weights(self.current_user["id"])
                results, matrix, normalized = calculate_saw(records, current_weights)

                for item in table.get_children():
                    table.delete(item)

                for idx, result in enumerate(results):
                    kat = kategori_map.get(result["id"], "-")
                    result["kategori"] = kat
                    row_tag = "top1" if idx == 0 else "normal"
                    table.insert(
                        "",
                        "end",
                        tags=(row_tag,),
                        values=(
                            f"#{result['peringkat']}",
                            result["id"],
                            result["nama"],
                            kat,
                            f"{result['skor']:.6f}",
                        ),
                    )

                for item in norm_table.get_children():
                    norm_table.delete(item)

                for nrow in normalized:
                    norm_table.insert(
                        "",
                        "end",
                        values=(
                            nrow["nama"],
                            *[f"{nrow[k]:.2f}" for k in DEFAULT_WEIGHTS],
                        ),
                    )

                for widget in detail_frame.winfo_children():
                    widget.destroy()

                if results:
                    best = results[0]

                    self.make_card(
                        detail_frame,
                        "PERINGKAT #1 (SKOR TERTINGGI)",
                        f"{best['skor']:.6f}",
                        f"{best['nama']} • {best['kategori']}",
                        accent=TEAL,
                    ).pack(side="left", padx=5, fill="x", expand=True)

                    self.make_card(
                        detail_frame,
                        "TOTAL ALTERNATIF DIHITUNG",
                        len(results),
                        "Diurutkan dari nilai preferensi tertinggi",
                        accent=DARK,
                    ).pack(side="left", padx=5, fill="x", expand=True)

                self.last_saw_results = results
                self.last_saw_matrix = matrix
                self.last_saw_normalized = normalized
                self.last_saw_weights = current_weights
                self.last_saw_records = records

            except Exception as error:
                messagebox.showerror("Kesalahan SAW", str(error))

        def save_history():
            if not self.last_saw_results:
                messagebox.showwarning(
                    "Peringatan", "Lakukan perhitungan terlebih dahulu."
                )
                return

            save_calculation_db(self.current_user["id"], self.last_saw_results)
            messagebox.showinfo(
                "Berhasil", "Riwayat perhitungan berhasil disimpan."
            )

        def export_results():
            import csv
            from tkinter import filedialog

            if not self.last_saw_results:
                messagebox.showwarning(
                    "Peringatan", "Lakukan perhitungan terlebih dahulu."
                )
                return

            filename = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV Files", "*.csv")],
                initialfile="hasil_saw.csv",
            )

            if not filename:
                return

            with open(filename, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["Peringkat", "ID", "Nama", "Kategori", "Skor SAW"])

                for result in self.last_saw_results:
                    writer.writerow([
                        result["peringkat"],
                        result["id"],
                        result["nama"],
                        result.get("kategori", "-"),
                        result["skor"],
                    ])

            messagebox.showinfo("Berhasil", "Hasil SAW berhasil diekspor.")

        button_frame = tk.Frame(self.content, bg=BG)
        button_frame.pack(fill="x", padx=30, pady=6)

        self.make_button(button_frame, "▶ HITUNG SAW", render_saw_results).pack(
            side="left", padx=5
        )
        self.make_button(button_frame, "💾 SIMPAN RIWAYAT", save_history).pack(
            side="left", padx=5
        )
        self.make_button(button_frame, "⬇ EKSPOR HASIL", export_results).pack(
            side="left", padx=5
        )

        tk.Label(
            self.content,
            text=(
                "Catatan: hasil SAW merupakan rekomendasi pemeriksaan, "
                "bukan keputusan otomatis penerimaan bantuan."
            ),
            bg=BG,
            fg=GRAY,
            font=(FONT, 9),
        ).pack(anchor="w", padx=35, pady=(2, 8))

        render_saw_results()

    # =====================================================
    # PROFIL PENGGUNA (DIPERBANYAK FITURNYA)
    # =====================================================

    def show_profile_page(self):
        self.make_title(
            self.content,
            "Profil Pengguna",
            "Kelola identitas operator, keamanan akun, statistik aktivitas, dan sesi.",
        )

        notebook = ttk.Notebook(self.content)
        notebook.pack(fill="both", expand=True, padx=30, pady=(0, 15))

        profile_tab = tk.Frame(notebook, bg=WHITE)
        security_tab = tk.Frame(notebook, bg=WHITE)
        stats_tab = tk.Frame(notebook, bg=WHITE)
        about_tab = tk.Frame(notebook, bg=WHITE)

        notebook.add(profile_tab, text="Informasi Profil")
        notebook.add(security_tab, text="Keamanan Akun")
        notebook.add(stats_tab, text="Statistik & Aktivitas")
        notebook.add(about_tab, text="Tentang & Sesi")

        user = self.current_user

        # --- TAB 1: INFORMASI PROFIL ---
        prof_canvas = tk.Canvas(profile_tab, bg=WHITE, highlightthickness=0)
        prof_scroll = ttk.Scrollbar(profile_tab, orient="vertical", command=prof_canvas.yview)
        prof_inner = tk.Frame(prof_canvas, bg=WHITE)
        p_win = prof_canvas.create_window((0, 0), window=prof_inner, anchor="nw")
        prof_inner.bind("<Configure>", lambda e: prof_canvas.configure(scrollregion=prof_canvas.bbox("all")))
        prof_canvas.bind("<Configure>", lambda e: prof_canvas.itemconfigure(p_win, width=e.width))
        prof_canvas.configure(yscrollcommand=prof_scroll.set)
        prof_canvas.pack(side="left", fill="both", expand=True)
        prof_scroll.pack(side="right", fill="y")

        name_var = tk.StringVar(value=user.get("full_name") or "")
        email_var = tk.StringVar(value=user.get("email") or "")
        role_var = tk.StringVar(value=user.get("role_title") or "Petugas Verifikasi")
        phone_var = tk.StringVar(value=user.get("phone") or "")
        wilayah_var = tk.StringVar(value=user.get("wilayah") or "")

        self.make_entry(prof_inner, "Nama lengkap *", name_var, padx=25)
        self.make_entry(prof_inner, "Email", email_var, padx=25)
        self.make_entry(prof_inner, "Jabatan / Peran", role_var, padx=25)
        self.make_entry(prof_inner, "Nomor telepon / WhatsApp", phone_var, padx=25)
        self.make_entry(prof_inner, "Wilayah / Unit kerja", wilayah_var, padx=25)

        def save_profile():
            if not name_var.get().strip():
                messagebox.showwarning("Peringatan", "Nama lengkap wajib diisi.")
                return

            conn = connect_db()
            conn.execute("""
                UPDATE users
                SET full_name = ?, email = ?, role_title = ?, phone = ?, wilayah = ?
                WHERE id = ?
            """, (
                name_var.get().strip(),
                email_var.get().strip(),
                role_var.get().strip(),
                phone_var.get().strip(),
                wilayah_var.get().strip(),
                user["id"],
            ))
            conn.commit()
            conn.close()

            self.current_user["full_name"] = name_var.get().strip()
            self.current_user["email"] = email_var.get().strip()
            self.current_user["role_title"] = role_var.get().strip()
            self.current_user["phone"] = phone_var.get().strip()
            self.current_user["wilayah"] = wilayah_var.get().strip()

            messagebox.showinfo("Berhasil", "Profil berhasil diperbarui.")
            self.navigate_initial("Profil Pengguna")

        self.make_button(prof_inner, "💾 SIMPAN PROFIL", save_profile).pack(
            anchor="w", padx=25, pady=20
        )

        # --- TAB 2: KEAMANAN AKUN ---
        old_var = tk.StringVar()
        new_var = tk.StringVar()
        confirm_var = tk.StringVar()

        self.make_entry(security_tab, "Password saat ini", old_var, show="*", padx=25)
        self.make_entry(security_tab, "Password baru (minimal 8 karakter)", new_var, show="*", padx=25)
        self.make_entry(security_tab, "Konfirmasi password baru", confirm_var, show="*", padx=25)

        strength_var = tk.StringVar(value="Kekuatan password: -")
        strength_lbl = tk.Label(
            security_tab,
            textvariable=strength_var,
            bg=WHITE,
            fg=GRAY,
            font=(FONT, 9, "bold"),
        )
        strength_lbl.pack(anchor="w", padx=25, pady=(8, 0))

        def check_strength(*args):
            pw = new_var.get()
            if not pw:
                strength_var.set("Kekuatan password: -")
                strength_lbl.configure(fg=GRAY)
                return
            score = sum([
                len(pw) >= 8,
                any(c.isupper() for c in pw),
                any(c.isdigit() for c in pw),
                any(not c.isalnum() for c in pw),
            ])
            if score >= 3:
                strength_var.set("Kekuatan password: Kuat")
                strength_lbl.configure(fg=GREEN)
            elif score == 2:
                strength_var.set("Kekuatan password: Sedang")
                strength_lbl.configure(fg=AMBER)
            else:
                strength_var.set("Kekuatan password: Lemah (gunakan huruf besar, angka, atau simbol)")
                strength_lbl.configure(fg=RED)

        new_var.trace_add("write", check_strength)

        def update_password():
            if len(new_var.get()) < 8:
                messagebox.showwarning("Peringatan", "Password minimal 8 karakter.")
                return

            if new_var.get() != confirm_var.get():
                messagebox.showerror("Peringatan", "Konfirmasi password tidak sama.")
                return

            if new_var.get() == old_var.get():
                messagebox.showwarning("Peringatan", "Password baru harus berbeda.")
                return

            success = change_password(user["id"], old_var.get(), new_var.get())

            if success:
                messagebox.showinfo("Berhasil", "Password berhasil diperbarui.")
                old_var.set("")
                new_var.set("")
                confirm_var.set("")
            else:
                messagebox.showerror("Gagal", "Password saat ini salah.")

        self.make_button(security_tab, "🔒 PERBARUI PASSWORD", update_password).pack(
            anchor="w", padx=25, pady=18
        )

        # --- TAB 3: STATISTIK & AKTIVITAS ---
        records = get_all_applicants(user["id"])
        histories = get_calculation_history(user["id"])
        kat_counts = {"Prioritas Utama": 0, "Prioritas Sedang": 0, "Prioritas Rendah": 0}
        for r in records:
            k = resolve_category_label(r)
            kat_counts[k] = kat_counts.get(k, 0) + 1

        stat_cards = tk.Frame(stats_tab, bg=WHITE)
        stat_cards.pack(fill="x", padx=20, pady=20)
        stat_cards.grid_columnconfigure((0, 1, 2), weight=1)

        self.make_card(stat_cards, "DATA DIINPUT", len(records), "Total calon penerima", TEAL).grid(
            row=0, column=0, sticky="nsew", padx=8
        )
        self.make_card(stat_cards, "RIWAYAT SAW", len(histories), "Perhitungan tersimpan", LIGHT).grid(
            row=0, column=1, sticky="nsew", padx=8
        )
        self.make_card(stat_cards, "PRIORITAS UTAMA", kat_counts["Prioritas Utama"], "Perlu perhatian utama", RED).grid(
            row=0, column=2, sticky="nsew", padx=8
        )

        tk.Label(
            stats_tab,
            text=(
                f"Ringkasan Kategori:  Prioritas Utama ({kat_counts['Prioritas Utama']})  •  "
                f"Prioritas Sedang ({kat_counts['Prioritas Sedang']})  •  "
                f"Prioritas Rendah ({kat_counts['Prioritas Rendah']})"
            ),
            bg=WHITE,
            fg=TEXT,
            font=(FONT, 10, "bold"),
        ).pack(anchor="w", padx=28, pady=(4, 16))

        quick_btns = tk.Frame(stats_tab, bg=WHITE)
        quick_btns.pack(anchor="w", padx=25, pady=8)
        self.make_button(quick_btns, "+ INPUT DATA", lambda: self.navigate("Input Data")).pack(
            side="left", padx=(0, 10)
        )
        self.make_button(quick_btns, "LIHAT DATA TERSIMPAN", lambda: self.navigate("Data Tersimpan"), color=DARK).pack(
            side="left", padx=(0, 10)
        )
        self.make_button(quick_btns, "BUKA PERHITUNGAN SAW", lambda: self.navigate("Perhitungan SAW"), color=LIGHT).pack(
            side="left"
        )

        # --- TAB 4: TENTANG & SESI ---
        info = [
            ("Nama aplikasi", APP_NAME),
            ("Username", user.get("username") or "-"),
            ("Nama lengkap", user.get("full_name") or "-"),
            ("Email", user.get("email") or "-"),
            ("Jabatan / Peran", user.get("role_title") or "Petugas Verifikasi"),
            ("Nomor telepon", user.get("phone") or "-"),
            ("Wilayah / Unit kerja", user.get("wilayah") or "-"),
            ("ID pengguna", user.get("id")),
            ("Login terakhir", user.get("last_login") or "-"),
            ("Tanggal pembuatan", user.get("created_at") or "-"),
            ("Metode SPK", "Simple Additive Weighting (SAW)"),
        ]

        for label, value in info:
            tk.Label(
                about_tab,
                text=f"{label}:  {value}",
                bg=WHITE,
                fg=TEXT,
                font=(FONT, 10),
                anchor="w",
            ).pack(fill="x", padx=25, pady=5)

        self.make_button(about_tab, "↪ KELUAR DARI SESI", self.logout, color="#8D3333").pack(
            anchor="w", padx=25, pady=16
        )

    # =====================================================
    # PENGATURAN BOBOT
    # =====================================================

    def show_settings_page(self):
        self.make_title(
            self.content,
            "Pengaturan Sistem",
            "Atur bobot kriteria untuk perhitungan SAW.",
        )

        current = load_weights(self.current_user["id"])

        form = tk.Frame(self.content, bg=WHITE)
        form.pack(fill="both", expand=True, padx=30, pady=10)

        tk.Label(
            form,
            text="BOBOT KRITERIA",
            bg=WHITE,
            fg=TEAL,
            font=(FONT, 14, "bold"),
        ).pack(anchor="w", padx=20, pady=20)

        variables = {}

        grid = tk.Frame(form, bg=WHITE)
        grid.pack(fill="x", padx=20)

        for index, (key, label) in enumerate(CRITERIA_LABELS.items()):
            row = index // 2
            col = (index % 2) * 2

            tk.Label(
                grid,
                text=label,
                bg=WHITE,
                fg=TEXT,
                font=(FONT, 10, "bold"),
            ).grid(row=row, column=col, sticky="w", padx=10, pady=13)

            var = tk.StringVar(value=str(current[key]))

            entry = tk.Entry(
                grid,
                textvariable=var,
                width=12,
                font=(FONT, 10),
                relief="solid",
                bd=1,
            )

            entry.grid(row=row, column=col + 1, sticky="w", padx=10, pady=13, ipady=5)

            variables[key] = var

        total_label = tk.Label(
            form,
            text="Total bobot: 1.00",
            bg=WHITE,
            fg=TEAL,
            font=(FONT, 12, "bold"),
        )

        total_label.pack(anchor="w", padx=30, pady=20)

        def calculate_total():
            try:
                total = sum(float(var.get()) for var in variables.values())
                total_label.config(text=f"Total bobot: {total:.2f}")
            except ValueError:
                total_label.config(text="Total bobot: input tidak valid")

        for var in variables.values():
            var.trace_add("write", lambda *args: calculate_total())

        calculate_total()

        def save():
            try:
                weights = {key: float(var.get()) for key, var in variables.items()}

                if any(value < 0 for value in weights.values()):
                    raise ValueError("Bobot tidak boleh negatif.")

                if sum(weights.values()) <= 0:
                    raise ValueError("Total bobot harus lebih besar dari nol.")

                save_setting(
                    self.current_user["id"], "saw_weights", json.dumps(weights)
                )

                messagebox.showinfo("Berhasil", "Bobot kriteria berhasil disimpan.")

            except ValueError as error:
                message = str(error)

                if "could not convert" in message:
                    message = "Bobot harus berupa angka (contoh: 0.10)."

                messagebox.showerror("Kesalahan", message)

        self.make_button(form, "SIMPAN BOBOT", save).pack(
            anchor="w", padx=30, pady=10
        )

        tk.Label(
            form,
            text=(
                "Bobot awal merupakan contoh untuk simulasi akademik. "
                "Sesuaikan dengan pedoman bantuan yang berlaku."
            ),
            bg=WHITE,
            fg=GRAY,
            font=(FONT, 9),
            wraplength=700,
            justify="left",
        ).pack(anchor="w", padx=30, pady=10)

    # =====================================================
    # LOGOUT
    # =====================================================

    def logout(self):
        confirm = messagebox.askyesno(
            "Konfirmasi Logout",
            "Apakah kamu yakin ingin keluar dari aplikasi?",
        )

        if confirm:
            self.current_user = None
            self.current_page = None
            self.show_login()


# =========================================================
# 9. JALANKAN APLIKASI
# =========================================================

if __name__ == "__main__":
    init_database()

    root = tk.Tk()
    app = SPKBansosApp(root)
    root.mainloop()