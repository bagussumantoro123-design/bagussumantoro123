import sqlite3, hashlib, os, json
from pathlib import Path

DB_PATH = Path(__file__).with_name("spk_bansos.db")

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000)
    return salt.hex() + "$" + digest.hex()

def check_password(password, stored):
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        return hash_password(password, bytes.fromhex(salt_hex)) == stored
    except Exception:
        return False

def init_db():
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL, email TEXT, password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS applicants(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            nama TEXT NOT NULL, kode_keluarga TEXT, umur INTEGER, pendapatan REAL,
            pekerjaan TEXT, perkawinan TEXT, desil INTEGER, tempat_tinggal TEXT,
            tanggungan INTEGER, pendidikan TEXT, disabilitas TEXT, aset TEXT,
            catatan TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)""")
        c.execute("""CREATE TABLE IF NOT EXISTS calculations(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            result_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)""")
        c.execute("""CREATE TABLE IF NOT EXISTS settings(
            user_id INTEGER NOT NULL, setting_key TEXT NOT NULL, setting_value TEXT,
            PRIMARY KEY(user_id, setting_key),
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)""")

def create_user(username, full_name, email, password):
    try:
        with connect() as c:
            c.execute("INSERT INTO users(username,full_name,email,password_hash) VALUES(?,?,?,?)",
                      (username, full_name, email, hash_password(password)))
        return True, "Akun berhasil dibuat."
    except sqlite3.IntegrityError:
        return False, "Username sudah digunakan."

def verify_user(username, password):
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row and check_password(password, row["password_hash"]):
        return dict(row)
    return None

def get_user(user_id):
    with connect() as c:
        row = c.execute("SELECT id,username,full_name,email,created_at FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None

def update_profile(user_id, full_name, email):
    with connect() as c:
        c.execute("UPDATE users SET full_name=?,email=? WHERE id=?", (full_name,email,user_id))

def add_applicant(user_id, d):
    keys = ["nama","kode_keluarga","umur","pendapatan","pekerjaan","perkawinan","desil","tempat_tinggal","tanggungan","pendidikan","disabilitas","aset","catatan"]
    with connect() as c:
        c.execute(f"INSERT INTO applicants(user_id,{','.join(keys)}) VALUES({','.join(['?']*(len(keys)+1))})",
                  [user_id]+[d.get(k) for k in keys])

def get_applicants(user_id):
    with connect() as c:
        rows = c.execute("SELECT * FROM applicants WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()
    return [dict(r) for r in rows]

def get_applicant(user_id, applicant_id):
    with connect() as c:
        row = c.execute("SELECT * FROM applicants WHERE user_id=? AND id=?", (user_id,applicant_id)).fetchone()
    return dict(row) if row else None

def update_applicant(user_id, applicant_id, d):
    keys = ["nama","kode_keluarga","umur","pendapatan","pekerjaan","perkawinan","desil","tempat_tinggal","tanggungan","pendidikan","disabilitas","aset","catatan"]
    with connect() as c:
        c.execute(f"UPDATE applicants SET {','.join(k+'=?' for k in keys)},updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND id=?",
                  [d.get(k) for k in keys]+[user_id,applicant_id])

def delete_applicant(user_id, applicant_id):
    with connect() as c:
        c.execute("DELETE FROM applicants WHERE user_id=? AND id=?", (user_id,applicant_id))

def save_calculation(user_id, results):
    with connect() as c:
        c.execute("INSERT INTO calculations(user_id,result_json) VALUES(?,?)",
                  (user_id,json.dumps(results,ensure_ascii=False,default=str)))

def get_calculations(user_id, limit=None):
    query = "SELECT * FROM calculations WHERE user_id=? ORDER BY id DESC"
    params = [user_id]
    if limit:
        query += " LIMIT ?"
        params.append(limit)
    with connect() as c:
        rows = c.execute(query, params).fetchall()
    return [dict(r) for r in rows]

def get_setting(user_id, key):
    with connect() as c:
        row = c.execute("SELECT setting_value FROM settings WHERE user_id=? AND setting_key=?", (user_id,key)).fetchone()
    return row["setting_value"] if row else None

def set_setting(user_id, key, value):
    with connect() as c:
        c.execute("INSERT INTO settings(user_id,setting_key,setting_value) VALUES(?,?,?) "
                  "ON CONFLICT(user_id,setting_key) DO UPDATE SET setting_value=excluded.setting_value",
                  (user_id,key,value))
