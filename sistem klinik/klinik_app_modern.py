#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=====================================================================
  KLINIK SEHAT SENTOSA - Sistem Informasi Klinik
=====================================================================
"""

import os
import random
import sqlite3
from datetime import datetime, timedelta, date
from functools import wraps

from flask import (Flask, g, request, redirect, url_for, session, flash,
                   render_template, Response, abort)
from jinja2 import DictLoader
from markupsafe import Markup
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "klinik.db")

app = Flask(__name__)
app.secret_key = os.environ.get("KLINIK_SECRET", "dev-only-change-this-secret-before-deploying")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("KLINIK_HTTPS", "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)

SLOTS = ["08:00", "09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00"]
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
STATUS_KONSUL = ["Menunggu", "Dikonfirmasi", "Selesai", "Dibatalkan"]

PACKAGES = [
    ("Basic", "Pemeriksaan fisik, tekanan darah, gula darah, kolesterol", 250000, "🩺"),
    ("Lengkap", "Basic + darah lengkap, fungsi hati & ginjal, EKG, urin", 750000, "🧪"),
    ("Jantung", "EKG, treadmill, profil lipid, konsultasi kardiologi", 950000, "❤️"),
    ("Diabetes", "HbA1c, gula puasa & 2 jam PP, fungsi ginjal, konsultasi", 450000, "🍬"),
    ("Lansia", "Tulang, mata, jantung, gula darah, kolesterol, asam urat", 600000, "🧓"),
    ("Ibu Hamil", "USG, darah lengkap, urin, gula darah, konsultasi kandungan", 500000, "🤰"),
]

TIPS = [
    ("💧", "Cukupi cairan", "Minum air putih minimal 8 gelas sehari agar tubuh tetap terhidrasi."),
    ("🥗", "Makan seimbang", "Perbanyak sayur, buah dan protein; kurangi gula, garam, dan gorengan."),
    ("🏃", "Aktif bergerak", "Olahraga ringan 30 menit, minimal 5 kali seminggu."),
    ("😴", "Tidur cukup", "Orang dewasa butuh tidur 7-8 jam setiap malam."),
    ("🧼", "Cuci tangan", "Cuci tangan dengan sabun selama 20 detik sebelum makan dan setelah dari toilet."),
    ("🩺", "Check up rutin", "Periksa kesehatan minimal setahun sekali, walau merasa sehat."),
]

# ------------------------------------------------------------------ DATABASE
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=20)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db:
        db.close()


def q(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def ex(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, username TEXT UNIQUE, email TEXT UNIQUE,
  phone TEXT, address TEXT, password TEXT, role TEXT DEFAULT 'pasien', created TEXT);
CREATE TABLE IF NOT EXISTS doctors(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, specialty TEXT, experience INTEGER,
  schedule TEXT, fee INTEGER, phone TEXT, gender TEXT, rating REAL, bio TEXT);
CREATE TABLE IF NOT EXISTS medicines(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, category TEXT, price INTEGER, stock INTEGER,
  description TEXT, shape TEXT, color TEXT, image_url TEXT);
CREATE TABLE IF NOT EXISTS consultations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, doctor_id INTEGER, date TEXT, time TEXT,
  complaint TEXT, status TEXT, notes TEXT, fee INTEGER, created TEXT);
CREATE TABLE IF NOT EXISTS purchases(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, med_id INTEGER, med_name TEXT, qty INTEGER,
  price INTEGER, total INTEGER, pay TEXT, date TEXT, status TEXT DEFAULT 'Selesai');
CREATE TABLE IF NOT EXISTS checkups(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, package TEXT, price INTEGER, date TEXT,
  time TEXT, notes TEXT, status TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""

DOCTORS = [
    ("dr. Andi Pratama, Sp.PD", "Penyakit Dalam", 15, "Senin - Rabu, 08:00 - 14:00", 200000, "0812-1000-0001", "L", 4.8,
     "Menangani gangguan organ dalam, diabetes, hipertensi, dan penyakit metabolik."),
    ("dr. Siti Nurhaliza, Sp.A", "Anak", 12, "Senin - Jumat, 09:00 - 15:00", 180000, "0812-1000-0002", "P", 4.9,
     "Spesialis tumbuh kembang, imunisasi, dan penyakit anak."),
    ("dr. Budi Santoso, Sp.JP", "Jantung", 18, "Selasa - Kamis, 10:00 - 16:00", 300000, "0812-1000-0003", "L", 4.9,
     "Ahli penyakit jantung dan pembuluh darah, EKG, serta ekokardiografi."),
    ("dr. Rina Kartika, Sp.OG", "Kandungan", 14, "Senin - Sabtu, 08:00 - 13:00", 250000, "0812-1000-0004", "P", 4.8,
     "Perawatan kehamilan, persalinan, dan kesehatan reproduksi wanita."),
    ("dr. Dewi Lestari, Sp.KK", "Kulit & Kelamin", 10, "Rabu - Jumat, 13:00 - 19:00", 220000, "0812-1000-0005", "P", 4.7,
     "Menangani jerawat, alergi kulit, infeksi kulit, dan estetika medis."),
    ("dr. Hendra Wijaya, Sp.N", "Saraf", 16, "Senin - Kamis, 08:00 - 12:00", 275000, "0812-1000-0006", "L", 4.8,
     "Spesialis migrain, stroke, saraf kejepit, dan gangguan tidur."),
    ("dr. Maya Anggraini, Sp.M", "Mata", 9, "Selasa - Sabtu, 09:00 - 15:00", 230000, "0812-1000-0007", "P", 4.7,
     "Pemeriksaan mata, katarak, glaukoma, dan gangguan refraksi."),
    ("dr. Fajar Ramadhan, Sp.THT-KL", "THT", 11, "Senin - Jumat, 14:00 - 20:00", 210000, "0812-1000-0008", "L", 4.6,
     "Menangani sinusitis, radang amandel, gangguan pendengaran, dan vertigo."),
    ("dr. Agus Salim, Sp.OT", "Ortopedi", 17, "Senin, Rabu, Jumat, 08:00 - 14:00", 285000, "0812-1000-0009", "L", 4.8,
     "Cedera tulang, sendi, olahraga, serta rehabilitasi pasca operasi."),
    ("dr. Putri Handayani, Sp.P", "Paru", 13, "Selasa - Jumat, 10:00 - 16:00", 240000, "0812-1000-0010", "P", 4.7,
     "Menangani asma, bronkitis, TBC, dan gangguan pernapasan lainnya."),
]

# nama, kategori, harga, stok, deskripsi, bentuk, warna
MEDS = [
    ("Paracetamol 500 mg", "Demam & Nyeri", 8000, 200, "Menurunkan demam dan meredakan nyeri ringan hingga sedang.", "tablet", "#0ea5e9"),
    ("Ibuprofen 400 mg", "Demam & Nyeri", 12000, 150, "Antiradang untuk nyeri otot, sakit gigi, dan demam. Minum sesudah makan.", "tablet", "#f97316"),
    ("Asam Mefenamat 500 mg", "Demam & Nyeri", 10000, 120, "Meredakan nyeri haid, sakit kepala, dan nyeri gigi.", "tablet", "#eab308"),
    ("Natrium Diklofenak 50 mg", "Demam & Nyeri", 15000, 90, "Antiradang untuk nyeri sendi dan peradangan.", "tablet", "#ef4444"),
    ("Amoxicillin 500 mg", "Antibiotik", 25000, 80, "Antibiotik untuk infeksi bakteri. Wajib dengan resep dokter.", "capsule", "#ef4444"),
    ("Ciprofloxacin 500 mg", "Antibiotik", 30000, 60, "Antibiotik spektrum luas untuk infeksi saluran kemih dan pencernaan.", "tablet", "#6366f1"),
    ("Cetirizine 10 mg", "Alergi", 9000, 140, "Meredakan bersin, gatal, dan hidung berair akibat alergi.", "tablet", "#14b8a6"),
    ("Loratadine 10 mg", "Alergi", 11000, 130, "Antihistamin yang tidak terlalu menyebabkan kantuk.", "tablet", "#22c55e"),
    ("Dexamethasone 0.5 mg", "Alergi", 7000, 70, "Kortikosteroid untuk peradangan dan alergi berat. Dengan resep.", "tablet", "#8b5cf6"),
    ("Omeprazole 20 mg", "Lambung", 18000, 110, "Mengurangi produksi asam lambung untuk maag dan GERD.", "capsule", "#ec4899"),
    ("Antasida Doen", "Lambung", 6000, 180, "Menetralkan asam lambung. Kunyah sebelum ditelan.", "tablet", "#a3e635"),
    ("Domperidone 10 mg", "Lambung", 13000, 100, "Meredakan mual dan muntah.", "tablet", "#06b6d4"),
    ("Loperamide 2 mg", "Pencernaan", 9500, 95, "Menghentikan diare akut.", "capsule", "#f43f5e"),
    ("Oralit Sachet", "Pencernaan", 3500, 300, "Mengganti cairan dan elektrolit saat diare atau dehidrasi.", "sachet", "#f59e0b"),
    ("Probiotik Sachet", "Pencernaan", 22000, 85, "Menjaga keseimbangan bakteri baik dalam usus.", "sachet", "#84cc16"),
    ("Ambroxol Sirup", "Batuk & Flu", 21000, 75, "Mengencerkan dahak pada batuk berdahak.", "syrup", "#f97316"),
    ("Guaifenesin Sirup", "Batuk & Flu", 19000, 70, "Ekspektoran untuk melegakan batuk berdahak.", "syrup", "#a855f7"),
    ("Salbutamol 2 mg", "Pernapasan", 8500, 90, "Pelega napas untuk asma dan sesak.", "tablet", "#3b82f6"),
    ("NaCl Nasal Spray", "Batuk & Flu", 35000, 60, "Membersihkan hidung tersumbat dengan larutan garam steril.", "drops", "#0ea5e9"),
    ("Metformin 500 mg", "Diabetes", 14000, 120, "Menurunkan kadar gula darah pada diabetes tipe 2.", "tablet", "#10b981"),
    ("Amlodipine 5 mg", "Jantung & Tekanan Darah", 12000, 110, "Obat tekanan darah tinggi, diminum sekali sehari.", "tablet", "#e11d48"),
    ("Captopril 25 mg", "Jantung & Tekanan Darah", 9000, 100, "Menurunkan tekanan darah dan melindungi jantung.", "tablet", "#7c3aed"),
    ("Simvastatin 20 mg", "Jantung & Tekanan Darah", 17000, 95, "Menurunkan kolesterol jahat (LDL). Minum malam hari.", "tablet", "#f59e0b"),
    ("Vitamin C 500 mg", "Vitamin & Suplemen", 15000, 250, "Menjaga daya tahan tubuh dan antioksidan.", "tablet", "#f97316"),
    ("Vitamin D3 1000 IU", "Vitamin & Suplemen", 38000, 130, "Mendukung kesehatan tulang dan sistem imun.", "capsule", "#facc15"),
    ("Zinc 20 mg", "Vitamin & Suplemen", 16000, 140, "Membantu penyembuhan dan pendukung terapi diare anak.", "tablet", "#38bdf8"),
    ("Multivitamin Anak Sirup", "Vitamin & Suplemen", 42000, 65, "Melengkapi kebutuhan vitamin harian anak.", "syrup", "#ec4899"),
    ("Salep Hidrokortison 1%", "Kulit", 24000, 80, "Meredakan gatal dan radang kulit ringan.", "tube", "#14b8a6"),
    ("Salep Gentamicin", "Kulit", 20000, 75, "Antibiotik oles untuk infeksi kulit ringan dan luka.", "tube", "#22c55e"),
    ("Povidone Iodine 10%", "Antiseptik", 14000, 150, "Cairan antiseptik untuk membersihkan luka.", "bottle", "#b45309"),
]


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        random.seed(7)
        now = datetime.now()
        for k, v in [("clinic_name", "Klinik Sehat Sentosa"), ("clinic_phone", "(061) 555-0123"),
                     ("clinic_hours", "Senin - Sabtu, 08:00 - 20:00"),
                     ("clinic_address", "Jl. Kesehatan No. 123")]:
            db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, v))
        db.execute("INSERT INTO users(name,username,email,phone,address,password,role,created) VALUES(?,?,?,?,?,?,?,?)",
                   ("Administrator", "admin", "admin@klinik.id", "0811-0000-0000", "Kantor Klinik",
                    generate_password_hash("admin123"), "admin", now.strftime("%Y-%m-%d")))
        pw = generate_password_hash("pasien123")
        names = ["Pasien Demo", "Rizky Maulana", "Annisa Putri", "Dimas Saputra", "Lestari Wulandari",
                 "Bagas Permana", "Nadia Safitri", "Yoga Pranata", "Intan Permata"]
        for i, nm in enumerate(names):
            un = "pasien" if i == 0 else nm.split()[0].lower()
            db.execute("INSERT INTO users(name,username,email,phone,address,password,role,created) VALUES(?,?,?,?,?,?,?,?)",
                       (nm, un, f"{un}@mail.com", f"0813-2000-{1000 + i}", "Alamat contoh",
                        pw, "pasien", (now - timedelta(days=random.randint(5, 170))).strftime("%Y-%m-%d")))
        for d in DOCTORS:
            db.execute("INSERT INTO doctors(name,specialty,experience,schedule,fee,phone,gender,rating,bio) VALUES(?,?,?,?,?,?,?,?,?)", (
                d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7], d[8]))
        for m in MEDS:
            db.execute("INSERT INTO medicines(name,category,price,stock,description,shape,color,image_url) VALUES(?,?,?,?,?,?,?,'')", m)
        pats = [1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9]
        pats = [p + 1 for p in pats]  # id 1 = admin
        today = date.today()
        for _ in range(48):
            doc = random.choice(DOCTORS)
            did = DOCTORS.index(doc) + 1
            d = today + timedelta(days=random.randint(-170, 12))
            if d < today:
                st = random.choice(["Selesai"] * 8 + ["Dibatalkan"])
            else:
                st = random.choice(["Menunggu", "Dikonfirmasi"])
            note = "Pemeriksaan selesai. Ikuti anjuran dokter dan minum obat teratur." if st == "Selesai" else ""
            db.execute("INSERT INTO consultations(user_id,doctor_id,date,time,complaint,status,notes,fee,created) VALUES(?,?,?,?,?,?,?,?,?)",
                       (random.choice(pats), did, d.isoformat(), random.choice(SLOTS),
                        random.choice(["Demam dan batuk", "Sakit kepala berulang", "Kontrol rutin", "Nyeri sendi",
                                       "Gatal di kulit", "Sesak napas ringan", "Nyeri ulu hati"]),
                        st, note, doc[4], now.strftime("%Y-%m-%d %H:%M")))
        for _ in range(75):
            mi = random.randint(1, len(MEDS))
            m = MEDS[mi - 1]
            qty = random.randint(1, 4)
            dt = now - timedelta(days=random.randint(0, 170), hours=random.randint(0, 8))
            db.execute("INSERT INTO purchases(user_id,med_id,med_name,qty,price,total,pay,date,status) VALUES(?,?,?,?,?,?,?,?,?)",
                       (random.choice(pats), mi, m[0], qty, m[2], m[2] * qty,
                        random.choice(["Tunai", "Transfer", "QRIS"]), dt.strftime("%Y-%m-%d %H:%M"), "Selesai"))
        for _ in range(12):
            pk = random.choice(PACKAGES)
            d = today + timedelta(days=random.randint(-150, 20))
            st = random.choice(["Selesai", "Selesai", "Dibatalkan"]) if d < today else random.choice(["Menunggu", "Dikonfirmasi"])
            db.execute("INSERT INTO checkups(user_id,package,price,date,time,notes,status,created) VALUES(?,?,?,?,?,?,?,?)",
                       (random.choice(pats), pk[0], pk[2], d.isoformat(), random.choice(SLOTS), "", st,
                        now.strftime("%Y-%m-%d %H:%M")))
        db.commit()
    db.close()


# ------------------------------------------------------------------ ILUSTRASI SVG
def med_svg(shape, c):
    bg = (f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c}" stop-opacity=".22"/>'
          f'<stop offset="1" stop-color="{c}" stop-opacity=".05"/></linearGradient></defs>'
          f'<rect width="200" height="200" rx="24" fill="url(#g)"/><circle cx="100" cy="100" r="74" fill="#fff" opacity=".55"/>')
    shapes = {
        "tablet": (f'<g transform="rotate(-20 100 100)"><circle cx="85" cy="105" r="42" fill="#fff" stroke="{c}" stroke-width="5"/>'
                   f'<line x1="55" y1="105" x2="115" y2="105" stroke="{c}" stroke-width="4" stroke-linecap="round"/>'
                   f'<path d="M62 85a30 30 0 0 1 20-14" stroke="#e5e7eb" stroke-width="5" fill="none" stroke-linecap="round"/></g>'
                   f'<circle cx="142" cy="142" r="22" fill="{c}"/><circle cx="135" cy="135" r="6" fill="#fff" opacity=".5"/>'),
        "capsule": (f'<g transform="rotate(-35 100 100)"><rect x="40" y="70" width="120" height="60" rx="30" fill="#fff" stroke="{c}" stroke-width="4"/>'
                    f'<path d="M100 70h-30a30 30 0 0 0 0 60h30z" fill="{c}"/><rect x="52" y="78" width="60" height="8" rx="4" fill="#fff" opacity=".4"/></g>'
                    f'<circle cx="150" cy="148" r="14" fill="{c}" opacity=".35"/>'),
        "syrup": (f'<rect x="70" y="58" width="60" height="110" rx="14" fill="#fff" stroke="{c}" stroke-width="4"/>'
                  f'<rect x="72" y="104" width="56" height="62" rx="12" fill="{c}" opacity=".35"/>'
                  f'<rect x="82" y="34" width="36" height="26" rx="6" fill="{c}"/>'
                  f'<rect x="78" y="92" width="44" height="46" rx="6" fill="#fff"/>'
                  f'<path d="M100 100v30M85 115h30" stroke="{c}" stroke-width="6" stroke-linecap="round"/>'),
        "tube": (f'<g transform="rotate(-25 100 100)"><rect x="40" y="80" width="105" height="46" rx="8" fill="#fff" stroke="{c}" stroke-width="4"/>'
                 f'<path d="M145 82l22 9v28l-22 9z" fill="{c}"/><rect x="24" y="86" width="18" height="34" rx="3" fill="{c}"/>'
                 f'<rect x="56" y="92" width="64" height="8" rx="4" fill="{c}"/><rect x="56" y="107" width="40" height="6" rx="3" fill="{c}" opacity=".5"/></g>'),
        "bottle": (f'<rect x="66" y="64" width="68" height="104" rx="14" fill="{c}"/>'
                   f'<rect x="76" y="38" width="48" height="28" rx="6" fill="#fff" stroke="{c}" stroke-width="4"/>'
                   f'<rect x="74" y="92" width="52" height="52" rx="6" fill="#fff"/>'
                   f'<circle cx="92" cy="118" r="8" fill="{c}"/><circle cx="110" cy="118" r="8" fill="{c}" opacity=".5"/>'
                   f'<path d="M70 72v86" stroke="#fff" stroke-width="4" opacity=".35" stroke-linecap="round"/>'),
        "sachet": (f'<g transform="rotate(-10 100 100)"><rect x="56" y="44" width="88" height="122" rx="6" fill="#fff" stroke="{c}" stroke-width="4"/>'
                   f'<path d="M56 56h88" stroke="{c}" stroke-width="3" stroke-dasharray="4 4"/><rect x="56" y="44" width="88" height="14" fill="{c}"/>'
                   f'<path d="M100 82v44M78 104h44" stroke="{c}" stroke-width="9" stroke-linecap="round"/></g>'),
        "drops": (f'<rect x="72" y="88" width="56" height="80" rx="14" fill="{c}"/>'
                  f'<rect x="88" y="56" width="24" height="34" rx="4" fill="#fff" stroke="{c}" stroke-width="4"/>'
                  f'<path d="M86 56q14-36 28 0z" fill="{c}" opacity=".7"/>'
                  f'<rect x="80" y="112" width="40" height="34" rx="5" fill="#fff"/>'
                  f'<path d="M100 120c-8 10-10 13-10 17a10 10 0 0 0 20 0c0-4-2-7-10-17z" fill="{c}"/>'),
    }
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">{bg}'
            f'{shapes.get(shape, shapes["tablet"])}</svg>')


def doc_svg(did, gender):
    cols = ["#0d9488", "#2563eb", "#7c3aed", "#db2777", "#ea580c", "#0891b2", "#16a34a", "#4f46e5", "#0284c7", "#c026d3"]
    c = cols[(did - 1) % len(cols)]
    skin = ["#f2c7a5", "#e8b48f", "#d9a07a", "#f6d3b8"][did % 4]
    hair = "#2b2118" if did % 2 else "#4a3424"
    if gender == "P":
        hair_svg = (f'<path d="M62 80c-6-40 22-52 38-52s44 12 38 52c-4 30-6 50-14 56l-48 0c-8-6-10-26-14-56z" fill="{hair}"/>')
        face_fix = f'<path d="M66 70c14-4 28-18 34-24 8 10 22 20 34 24" fill="{hair}"/>'
    else:
        hair_svg = ""
        face_fix = f'<path d="M64 76a36 36 0 0 1 72 0c-8-14-22-22-36-22s-28 8-36 22z" fill="{hair}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><defs><linearGradient id="a" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{c}"/><stop offset="1" stop-color="#e0f7fa"/></linearGradient></defs>'
            f'<rect width="200" height="200" rx="24" fill="url(#a)"/>{hair_svg}'
            f'<path d="M36 200c0-46 28-68 64-68s64 22 64 68z" fill="#fff"/>'
            f'<path d="M84 134l16 26 16-26" fill="{skin}"/><path d="M84 134l16 40 16-40" fill="none" stroke="#cbd5e1" stroke-width="3"/>'
            f'<circle cx="100" cy="86" r="34" fill="{skin}"/>{face_fix}'
            f'<circle cx="88" cy="88" r="3.5" fill="#1f2937"/><circle cx="112" cy="88" r="3.5" fill="#1f2937"/>'
            f'<path d="M91 102q9 8 18 0" stroke="#9a3412" stroke-width="3" fill="none" stroke-linecap="round"/>'
            f'<path d="M78 138q-10 30 22 40q32-10 22-40" stroke="#334155" stroke-width="4" fill="none"/>'
            f'<circle cx="100" cy="180" r="7" fill="#334155"/>'
            f'<rect x="140" y="150" width="22" height="22" rx="5" fill="#e11d48"/>'
            f'<path d="M151 154v14M144 161h14" stroke="#fff" stroke-width="4"/></svg>')


def _hospital_svg():
    wins = ""
    for r in range(3):
        for cidx in range(5):
            wins += f'<rect x="{166 + cidx * 32}" y="{108 + r * 36}" width="18" height="22" rx="3" fill="#bfe9f5" stroke="#0e7c86" stroke-width="2"/>'
    side = ""
    for x in (122, 342):
        for r in range(2):
            side += f'<rect x="{x}" y="{158 + r * 36}" width="18" height="22" rx="3" fill="#bfe9f5" stroke="#0e7c86" stroke-width="2"/>'
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 300" class="hsvg">'
        '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9bdcf2"/><stop offset="1" stop-color="#e9fbf8"/></linearGradient>'
        '<linearGradient id="bl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#dff3f6"/></linearGradient></defs>'
        '<rect width="480" height="300" rx="26" fill="url(#sky)"/>'
        '<circle cx="410" cy="58" r="28" fill="#fff6c4"/>'
        '<g fill="#fff" opacity=".9"><ellipse cx="90" cy="60" rx="40" ry="13"/><ellipse cx="116" cy="50" rx="26" ry="12"/>'
        '<ellipse cx="330" cy="40" rx="34" ry="10"/></g>'
        '<rect x="0" y="246" width="480" height="54" fill="#7fd1b9"/><rect x="0" y="262" width="480" height="38" fill="#4ab59a"/>'
        '<rect x="104" y="136" width="64" height="112" rx="4" fill="url(#bl)" stroke="#0e7c86" stroke-width="3"/>'
        '<rect x="312" y="136" width="64" height="112" rx="4" fill="url(#bl)" stroke="#0e7c86" stroke-width="3"/>'
        '<rect x="152" y="84" width="176" height="164" rx="6" fill="url(#bl)" stroke="#0e7c86" stroke-width="3"/>'
        f'{wins}{side}'
        '<rect x="204" y="44" width="72" height="44" rx="10" fill="#e11d48"/>'
        '<rect x="236" y="51" width="8" height="30" rx="2" fill="#fff"/><rect x="225" y="62" width="30" height="8" rx="2" fill="#fff"/>'
        '<rect x="222" y="192" width="36" height="56" rx="4" fill="#0e7c86"/><line x1="240" y1="192" x2="240" y2="248" stroke="#fff" stroke-width="2"/>'
        '<rect x="214" y="180" width="52" height="10" rx="3" fill="#0b6477"/>'
        '<g><rect x="20" y="214" width="76" height="32" rx="6" fill="#fff" stroke="#0b6477" stroke-width="2"/>'
        '<rect x="70" y="198" width="26" height="18" rx="4" fill="#fff" stroke="#0b6477" stroke-width="2"/>'
        '<rect x="20" y="226" width="76" height="6" fill="#e11d48"/>'
        '<rect x="40" y="219" width="4" height="14" fill="#e11d48"/><rect x="35" y="224" width="14" height="4" fill="#e11d48"/>'
        '<circle cx="38" cy="248" r="8" fill="#334155"/><circle cx="80" cy="248" r="8" fill="#334155"/></g>'
        '<g><rect x="428" y="212" width="8" height="38" fill="#7c4a1e"/><circle cx="432" cy="204" r="24" fill="#2f9e6e"/>'
        '<circle cx="416" cy="214" r="16" fill="#3dbb84"/></g>'
        '</svg>')


HOSPITAL_SVG = _hospital_svg()

# ------------------------------------------------------------------ HELPERS
def rp(v):
    try:
        return "Rp " + f"{int(v):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "Rp 0"


def tgl(s):
    try:
        d = datetime.strptime(str(s)[:10], "%Y-%m-%d")
        return f"{d.day} {BULAN[d.month - 1]} {d.year}"
    except ValueError:
        return s


app.jinja_env.filters["rp"] = rp
app.jinja_env.filters["tgl"] = tgl


def csrf_field():
    if "csrf" not in session:
        session["csrf"] = os.urandom(16).hex()
    return Markup(f'<input type="hidden" name="csrf" value="{session["csrf"]}">')


@app.before_request
def csrf_check():
    if request.method == "POST":
        if not session.get("csrf") or request.form.get("csrf") != session.get("csrf"):
            abort(400, "Sesi formulir tidak valid. Muat ulang halaman lalu coba lagi.")


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    return q("SELECT * FROM users WHERE id=?", (uid,), one=True)


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not current_user():
            flash("Silakan masuk terlebih dahulu.", "err")
            return redirect(url_for("login"))
        return f(*a, **k)
    return w


def admin_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if current_user()["role"] != "admin":
            flash("Halaman ini hanya untuk admin.", "err")
            return redirect(url_for("dashboard"))
        return f(*a, **k)
    return w


def get_settings():
    defaults = {
        "clinic_name": "Klinik Sehat Sentosa",
        "clinic_phone": "(061) 555-0123",
        "clinic_hours": "Senin - Sabtu, 08:00 - 20:00",
        "clinic_address": "Jl. Kesehatan No. 123",
    }
    defaults.update({r["key"]: r["value"] for r in q("SELECT * FROM settings")})
    return defaults


def nav_for(u):
    if not u:
        return []
    if u["role"] == "admin":
        return [("dashboard", "🏠", "Dashboard"), ("doctors", "👨‍⚕️", "Kelola Dokter"), ("medicines", "💊", "Kelola Obat"),
                ("admin_consults", "🗓️", "Konsultasi"), ("admin_checkups", "🧪", "Check Up"),
                ("admin_purchases", "🧾", "Transaksi Obat"), ("admin_patients", "🧑‍🤝‍🧑", "Data Pasien"),
                ("hospitals", "🏥", "Rumah Sakit"), ("settings", "⚙️", "Pengaturan")]
    return [("dashboard", "🏠", "Dashboard"), ("doctors", "👨‍⚕️", "Daftar Dokter"), ("medicines", "💊", "Apotek / Obat"),
            ("consult_new", "📝", "Buat Janji"), ("checkups", "🧪", "Jadwal Check Up"),
            ("hospitals", "🏥", "RS Terdekat"), ("history", "📜", "Riwayat"),
            ("health", "💚", "Info Kesehatan"), ("settings", "⚙️", "Pengaturan")]


@app.context_processor
def inject():
    u = current_user()
    return dict(user=u, clinic=get_settings(), css=CSS, nav=nav_for(u), csrf_field=csrf_field,
                hospital_svg=Markup(HOSPITAL_SVG), today=date.today().isoformat(), slots=SLOTS,
                status_list=STATUS_KONSUL)


def last_months(n=6):
    d = date.today().replace(day=1)
    out = []
    for _ in range(n):
        out.append((d.strftime("%Y-%m"), BULAN[d.month - 1]))
        d = (d - timedelta(days=1)).replace(day=1)
    out.reverse()
    return [o[0] for o in out], [o[1] for o in out]


def series(keys, table, datecol, expr, where="1=1", args=()):
    rows = q(f"SELECT strftime('%Y-%m',{datecol}) m, {expr} v FROM {table} WHERE {where} GROUP BY m", args)
    dct = {r["m"]: (r["v"] or 0) for r in rows}
    return [dct.get(k, 0) for k in keys]


# ------------------------------------------------------------------ GAMBAR
@app.route("/img/med/<int:id>.svg")
def med_img(id):
    m = q("SELECT shape,color FROM medicines WHERE id=?", (id,), one=True)
    if not m:
        abort(404)
    return Response(med_svg(m["shape"], m["color"]), mimetype="image/svg+xml")


@app.route("/img/doc/<int:id>.svg")
def doc_img(id):
    d = q("SELECT gender FROM doctors WHERE id=?", (id,), one=True)
    if not d:
        abort(404)
    return Response(doc_svg(id, d["gender"]), mimetype="image/svg+xml")


# ------------------------------------------------------------------ AUTH
@app.route("/")
def index():
    return redirect(url_for("dashboard" if session.get("uid") else "login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        ident = request.form.get("username", "").strip().lower()
        u = q("SELECT * FROM users WHERE lower(username)=? OR lower(email)=?", (ident, ident), one=True)
        if u and check_password_hash(u["password"], request.form.get("password", "")):
            session.clear()
            session["uid"] = u["id"]
            flash(f"Selamat datang kembali, {u['name']}!", "ok")
            return redirect(url_for("dashboard"))
        flash("Username/email atau kata sandi salah.", "err")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        name, un, em = f.get("name", "").strip(), f.get("username", "").strip().lower(), f.get("email", "").strip().lower()
        pw, pw2 = f.get("password", ""), f.get("password2", "")
        if not (name and un and em and pw):
            flash("Lengkapi semua kolom wajib.", "err")
        elif len(pw) < 6:
            flash("Kata sandi minimal 6 karakter.", "err")
        elif pw != pw2:
            flash("Konfirmasi kata sandi tidak cocok.", "err")
        elif q("SELECT 1 FROM users WHERE lower(username)=? OR lower(email)=?", (un, em), one=True):
            flash("Username atau email sudah terdaftar.", "err")
        else:
            ex("INSERT INTO users(name,username,email,phone,address,password,role,created) VALUES(?,?,?,?,?,?,?,?)",
               (name, un, em, f.get("phone", "").strip(), "", generate_password_hash(pw), "pasien",
                date.today().isoformat()))
            flash("Pendaftaran berhasil! Silakan masuk.", "ok")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Anda sudah keluar. Sampai jumpa!", "ok")
    return redirect(url_for("login"))


# ------------------------------------------------------------------ DASHBOARD
@app.route("/dashboard")
@login_required
def dashboard():
    u = current_user()
    keys, labels = last_months(6)
    t = date.today().isoformat()
    if u["role"] == "admin":
        cons_m = series(keys, "consultations", "date", "count(*)", "status!='Dibatalkan'")
        rev_p = series(keys, "purchases", "date", "sum(total)")
        rev_c = series(keys, "consultations", "date", "sum(fee)", "status='Selesai'")
        rev_k = series(keys, "checkups", "date", "sum(price)", "status='Selesai'")
        revenue = [a + b + c for a, b, c in zip(rev_p, rev_c, rev_k)]
        spec = q("SELECT d.specialty s, count(*) n FROM consultations c JOIN doctors d ON d.id=c.doctor_id GROUP BY s ORDER BY n DESC")
        top = q("SELECT med_name n, sum(qty) v FROM purchases GROUP BY med_name ORDER BY v DESC LIMIT 6")
        stat = q("SELECT status s, count(*) n FROM consultations GROUP BY s")
        data = dict(labels=labels, cons=cons_m, revenue=revenue,
                    spec=[[r["s"] for r in spec], [r["n"] for r in spec]],
                    top=[[r["n"] for r in top], [r["v"] for r in top]],
                    stat=[[r["s"] for r in stat], [r["n"] for r in stat]],
                    newusers=series(keys, "users", "created", "count(*)", "role='pasien'"))
        stats = dict(
            patients=q("SELECT count(*) c FROM users WHERE role='pasien'", one=True)["c"],
            doctors=q("SELECT count(*) c FROM doctors", one=True)["c"],
            meds=q("SELECT count(*) c FROM medicines", one=True)["c"],
            revenue=sum(revenue), pending=q("SELECT count(*) c FROM consultations WHERE status='Menunggu'", one=True)["c"],
            today=q("SELECT count(*) c FROM consultations WHERE date=? AND status!='Dibatalkan'", (t,), one=True)["c"])
        recent = q("""SELECT c.*, u.name pname, COALESCE(d.name,'(dihapus)') dname FROM consultations c
                      LEFT JOIN users u ON u.id=c.user_id LEFT JOIN doctors d ON d.id=c.doctor_id
                      ORDER BY c.id DESC LIMIT 6""")
        low = q("SELECT * FROM medicines WHERE stock<=70 ORDER BY stock LIMIT 6")
        return render_template("dash_admin.html", data=data, stats=stats, recent=recent, low=low)
    uid = u["id"]
    data = dict(labels=labels,
                cons=series(keys, "consultations", "date", "count(*)", "user_id=? AND status!='Dibatalkan'", (uid,)),
                spend=series(keys, "purchases", "date", "sum(total)", "user_id=?", (uid,)))
    stats = dict(
        cons=q("SELECT count(*) c FROM consultations WHERE user_id=? AND status!='Dibatalkan'", (uid,), one=True)["c"],
        upcoming=q("SELECT count(*) c FROM consultations WHERE user_id=? AND date>=? AND status IN ('Menunggu','Dikonfirmasi')", (uid, t), one=True)["c"],
        buys=q("SELECT count(*) c FROM purchases WHERE user_id=?", (uid,), one=True)["c"],
        spend=q("SELECT coalesce(sum(total),0) s FROM purchases WHERE user_id=?", (uid,), one=True)["s"])
    up_c = q("""SELECT c.*, COALESCE(d.name,'(dihapus)') dname, d.specialty sp FROM consultations c LEFT JOIN doctors d ON d.id=c.doctor_id
                WHERE c.user_id=? AND c.date>=? AND c.status IN ('Menunggu','Dikonfirmasi') ORDER BY c.date,c.time LIMIT 4""", (uid, t))
    up_k = q("SELECT * FROM checkups WHERE user_id=? AND date>=? AND status IN ('Menunggu','Dikonfirmasi') ORDER BY date LIMIT 3", (uid, t))
    tip = TIPS[date.today().toordinal() % len(TIPS)]
    return render_template("dash_user.html", data=data, stats=stats, up_c=up_c, up_k=up_k, tip=tip)


# ------------------------------------------------------------------ DOKTER
@app.route("/doctors")
@login_required
def doctors():
    s, sp = request.args.get("q", "").strip(), request.args.get("sp", "")
    sql, args = "SELECT * FROM doctors WHERE 1=1", []
    if s:
        sql += " AND (name LIKE ? OR specialty LIKE ?)"
        args += [f"%{s}%"] * 2
    if sp:
        sql += " AND specialty=?"
        args.append(sp)
    specs = [r["specialty"] for r in q("SELECT DISTINCT specialty FROM doctors ORDER BY specialty")]
    return render_template("doctors.html", doctors=q(sql + " ORDER BY id", args), specs=specs, qs=s, sp=sp)


@app.route("/doctors/form", methods=["GET", "POST"])
@app.route("/doctors/<int:id>/edit", methods=["GET", "POST"])
@admin_required
def doctor_form(id=None):
    d = q("SELECT * FROM doctors WHERE id=?", (id,), one=True) if id else None
    if id and not d:
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            vals = (f["name"].strip(), f["specialty"].strip(), int(f.get("experience") or 0), f.get("schedule", "").strip(),
                    int(f.get("fee") or 0), f.get("phone", "").strip(), f.get("gender", "L"),
                    float(f.get("rating") or 4.5), f.get("bio", "").strip())
            if not vals[0] or not vals[1]:
                raise ValueError
        except (ValueError, KeyError):
            flash("Data tidak valid. Periksa kembali isian Anda.", "err")
            return render_template("doctor_form.html", d=f)
        if d:
            ex("UPDATE doctors SET name=?,specialty=?,experience=?,schedule=?,fee=?,phone=?,gender=?,rating=?,bio=? WHERE id=?", vals + (id,))
            flash("Data dokter diperbarui.", "ok")
        else:
            ex("INSERT INTO doctors(name,specialty,experience,schedule,fee,phone,gender,rating,bio) VALUES(?,?,?,?,?,?,?,?,?)", vals)
            flash("Dokter baru ditambahkan.", "ok")
        return redirect(url_for("doctors"))
    return render_template("doctor_form.html", d=d)


@app.route("/doctors/<int:id>/delete", methods=["POST"])
@admin_required
def doctor_delete(id):
    ex("DELETE FROM doctors WHERE id=?", (id,))
    flash("Dokter dihapus.", "ok")
    return redirect(url_for("doctors"))


# ------------------------------------------------------------------ OBAT
@app.route("/medicines")
@login_required
def medicines():
    s, cat = request.args.get("q", "").strip(), request.args.get("cat", "")
    sql, args = "SELECT * FROM medicines WHERE 1=1", []
    if s:
        sql += " AND (name LIKE ? OR description LIKE ?)"
        args += [f"%{s}%"] * 2
    if cat:
        sql += " AND category=?"
        args.append(cat)
    cats = [r["category"] for r in q("SELECT DISTINCT category FROM medicines ORDER BY category")]
    return render_template("medicines.html", meds=q(sql + " ORDER BY name", args), cats=cats, qs=s, cat=cat)


@app.route("/medicines/form", methods=["GET", "POST"])
@app.route("/medicines/<int:id>/edit", methods=["GET", "POST"])
@admin_required
def med_form(id=None):
    m = q("SELECT * FROM medicines WHERE id=?", (id,), one=True) if id else None
    if id and not m:
        abort(404)
    cats = [r["category"] for r in q("SELECT DISTINCT category FROM medicines ORDER BY category")]
    if request.method == "POST":
        f = request.form
        try:
            vals = (f["name"].strip(), f["category"].strip(), int(f["price"]), int(f["stock"]), f.get("description", "").strip(),
                    f.get("shape", "tablet"), f.get("color", "#0d9488"), f.get("image_url", "").strip())
            if not vals[0] or not vals[1] or vals[2] < 0 or vals[3] < 0:
                raise ValueError
        except (ValueError, KeyError):
            flash("Data tidak valid. Periksa kembali isian Anda.", "err")
            return render_template("med_form.html", m=f, cats=cats)
        if m:
            ex("UPDATE medicines SET name=?,category=?,price=?,stock=?,description=?,shape=?,color=?,image_url=? WHERE id=?", vals + (id,))
            flash("Data obat diperbarui.", "ok")
        else:
            ex("INSERT INTO medicines(name,category,price,stock,description,shape,color,image_url) VALUES(?,?,?,?,?,?,?,?)", vals)
            flash("Obat baru ditambahkan.", "ok")
        return redirect(url_for("medicines"))
    return render_template("med_form.html", m=m, cats=cats)


@app.route("/medicines/<int:id>/delete", methods=["POST"])
@admin_required
def med_delete(id):
    ex("DELETE FROM medicines WHERE id=?", (id,))
    flash("Obat dihapus.", "ok")
    return redirect(url_for("medicines"))


@app.route("/medicines/<int:id>/buy", methods=["POST"])
@login_required
def med_buy(id):
    u = current_user()
    m = q("SELECT * FROM medicines WHERE id=?", (id,), one=True)
    try:
        qty = int(request.form.get("qty", 1))
    except ValueError:
        qty = 0
    if not m or qty < 1:
        flash("Jumlah tidak valid.", "err")
    elif qty > m["stock"]:
        flash(f"Stok {m['name']} tidak cukup (tersisa {m['stock']}).", "err")
    else:
        pay = request.form.get("pay", "Tunai")
        ex("UPDATE medicines SET stock=stock-? WHERE id=?", (qty, id))
        ex("INSERT INTO purchases(user_id,med_id,med_name,qty,price,total,pay,date,status) VALUES(?,?,?,?,?,?,?,?,?)",
           (u["id"], id, m["name"], qty, m["price"], m["price"] * qty, pay, datetime.now().strftime("%Y-%m-%d %H:%M"), "Selesai"))
        flash(f"Pembelian {qty} x {m['name']} berhasil ({rp(m['price'] * qty)}).", "ok")
    return redirect(request.referrer or url_for("medicines"))


# ------------------------------------------------------------------ KONSULTASI
@app.route("/consult/new", methods=["GET", "POST"])
@login_required
def consult_new():
    u = current_user()
    if u["role"] == "admin":
        return redirect(url_for("admin_consults"))
    docs = q("SELECT * FROM doctors ORDER BY name")
    if request.method == "POST":
        f = request.form
        doc = q("SELECT * FROM doctors WHERE id=?", (f.get("doctor_id"),), one=True)
        d, t = f.get("date", ""), f.get("time", "")
        try:
            ok_date = datetime.strptime(d, "%Y-%m-%d").date() >= date.today()
        except ValueError:
            ok_date = False
        if not doc or not ok_date or t not in SLOTS or not f.get("complaint", "").strip():
            flash("Lengkapi data dengan benar (tanggal tidak boleh lewat).", "err")
        elif q("SELECT 1 FROM consultations WHERE doctor_id=? AND date=? AND time=? AND status!='Dibatalkan'", (doc["id"], d, t), one=True):
            flash("Jam tersebut sudah terisi. Pilih jam lain.", "err")
        else:
            ex("INSERT INTO consultations(user_id,doctor_id,date,time,complaint,status,notes,fee,created) VALUES(?,?,?,?,?,?,?,?,?)",
               (u["id"], doc["id"], d, t, f["complaint"].strip(), "Menunggu", "", doc["fee"], datetime.now().strftime("%Y-%m-%d %H:%M")))
            flash("Janji konsultasi berhasil dibuat. Menunggu konfirmasi klinik.", "ok")
            return redirect(url_for("history"))
    return render_template("consult_new.html", docs=docs, sel=request.args.get("doctor_id", type=int))


@app.route("/consult/<int:id>/cancel", methods=["POST"])
@login_required
def consult_cancel(id):
    u = current_user()
    ex("UPDATE consultations SET status='Dibatalkan' WHERE id=? AND user_id=? AND status IN ('Menunggu','Dikonfirmasi')", (id, u["id"]))
    flash("Janji konsultasi dibatalkan.", "ok")
    return redirect(url_for("history"))


@app.route("/history")
@login_required
def history():
    u = current_user()
    if u["role"] == "admin":
        return redirect(url_for("admin_consults"))
    cons = q("""SELECT c.*, COALESCE(d.name,'(dihapus)') dname, d.specialty sp FROM consultations c LEFT JOIN doctors d ON d.id=c.doctor_id
                WHERE c.user_id=? ORDER BY c.date DESC, c.time DESC""", (u["id"],))
    buys = q("SELECT * FROM purchases WHERE user_id=? ORDER BY date DESC", (u["id"],))
    return render_template("history.html", cons=cons, buys=buys, tab=request.args.get("tab", "konsul"),
                           total=sum(b["total"] for b in buys))


# ------------------------------------------------------------------ CHECK UP
@app.route("/checkups", methods=["GET", "POST"])
@login_required
def checkups():
    u = current_user()
    if u["role"] == "admin":
        return redirect(url_for("admin_checkups"))
    if request.method == "POST":
        f = request.form
        try:
            pk = PACKAGES[int(f.get("package", -1))]
            ok_date = datetime.strptime(f.get("date", ""), "%Y-%m-%d").date() >= date.today()
        except (ValueError, IndexError):
            pk, ok_date = None, False
        if not pk or not ok_date or f.get("time") not in SLOTS:
            flash("Pilih paket, tanggal (hari ini atau setelahnya), dan jam dengan benar.", "err")
        else:
            ex("INSERT INTO checkups(user_id,package,price,date,time,notes,status,created) VALUES(?,?,?,?,?,?,?,?)",
               (u["id"], pk[0], pk[2], f["date"], f["time"], f.get("notes", "").strip(), "Menunggu",
                datetime.now().strftime("%Y-%m-%d %H:%M")))
            flash(f"Jadwal check up paket {pk[0]} berhasil dibuat.", "ok")
            return redirect(url_for("checkups"))
    mine = q("SELECT * FROM checkups WHERE user_id=? ORDER BY date DESC", (u["id"],))
    return render_template("checkups.html", packages=PACKAGES, mine=mine)


@app.route("/checkups/<int:id>/cancel", methods=["POST"])
@login_required
def checkup_cancel(id):
    ex("UPDATE checkups SET status='Dibatalkan' WHERE id=? AND user_id=? AND status IN ('Menunggu','Dikonfirmasi')", (id, current_user()["id"]))
    flash("Jadwal check up dibatalkan.", "ok")
    return redirect(url_for("checkups"))


# ------------------------------------------------------------------ RUMAH SAKIT & INFO
@app.route("/hospitals")
@login_required
def hospitals():
    return render_template("hospitals.html")


@app.route("/health")
@login_required
def health():
    return render_template("health.html", tips=TIPS)


# ------------------------------------------------------------------ ADMIN
@app.route("/admin/consultations", methods=["GET", "POST"])
@admin_required
def admin_consults():
    if request.method == "POST":
        st = request.form.get("status")
        if st in STATUS_KONSUL:
            ex("UPDATE consultations SET status=?, notes=? WHERE id=?", (st, request.form.get("notes", "").strip(), request.form.get("id")))
            flash("Status konsultasi diperbarui.", "ok")
        return redirect(url_for("admin_consults", f=request.args.get("f", "")))
    f = request.args.get("f", "")
    sql = """SELECT c.*, u.name pname, COALESCE(d.name,'(dihapus)') dname FROM consultations c
             LEFT JOIN users u ON u.id=c.user_id LEFT JOIN doctors d ON d.id=c.doctor_id"""
    rows = q(sql + (" WHERE c.status=?" if f else "") + " ORDER BY c.date DESC, c.time DESC", (f,) if f else ())
    return render_template("admin_consults.html", rows=rows, f=f)


@app.route("/admin/checkups", methods=["GET", "POST"])
@admin_required
def admin_checkups():
    if request.method == "POST":
        st = request.form.get("status")
        if st in STATUS_KONSUL:
            ex("UPDATE checkups SET status=? WHERE id=?", (st, request.form.get("id")))
            flash("Status check up diperbarui.", "ok")
        return redirect(url_for("admin_checkups"))
    rows = q("SELECT k.*, u.name pname FROM checkups k LEFT JOIN users u ON u.id=k.user_id ORDER BY k.date DESC")
    return render_template("admin_checkups.html", rows=rows)


@app.route("/admin/purchases")
@admin_required
def admin_purchases():
    rows = q("SELECT p.*, u.name pname FROM purchases p LEFT JOIN users u ON u.id=p.user_id ORDER BY p.date DESC")
    return render_template("admin_purchases.html", rows=rows, total=sum(r["total"] for r in rows))


@app.route("/admin/patients")
@admin_required
def admin_patients():
    rows = q("""SELECT u.*, (SELECT count(*) FROM consultations WHERE user_id=u.id) nc,
                (SELECT count(*) FROM purchases WHERE user_id=u.id) np FROM users u WHERE role='pasien' ORDER BY u.id DESC""")
    return render_template("admin_patients.html", rows=rows)


@app.route("/admin/patients/<int:id>/delete", methods=["POST"])
@admin_required
def patient_delete(id):
    ex("DELETE FROM users WHERE id=? AND role='pasien'", (id,))
    ex("DELETE FROM consultations WHERE user_id=?", (id,))
    ex("DELETE FROM purchases WHERE user_id=?", (id,))
    ex("DELETE FROM checkups WHERE user_id=?", (id,))
    flash("Data pasien beserta riwayatnya dihapus.", "ok")
    return redirect(url_for("admin_patients"))


# ------------------------------------------------------------------ PENGATURAN
@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    u = current_user()
    if request.method == "POST":
        f, act = request.form, request.form.get("action")
        if act == "profile":
            em = f.get("email", "").strip().lower()
            if not f.get("name", "").strip() or not em:
                flash("Nama dan email wajib diisi.", "err")
            elif q("SELECT 1 FROM users WHERE lower(email)=? AND id!=?", (em, u["id"]), one=True):
                flash("Email sudah dipakai akun lain.", "err")
            else:
                ex("UPDATE users SET name=?,email=?,phone=?,address=? WHERE id=?",
                   (f["name"].strip(), em, f.get("phone", "").strip(), f.get("address", "").strip(), u["id"]))
                flash("Profil berhasil disimpan.", "ok")
        elif act == "password":
            if not check_password_hash(u["password"], f.get("old", "")):
                flash("Kata sandi lama salah.", "err")
            elif len(f.get("new", "")) < 6 or f.get("new") != f.get("new2"):
                flash("Kata sandi baru minimal 6 karakter dan harus sama dengan konfirmasinya.", "err")
            else:
                ex("UPDATE users SET password=? WHERE id=?", (generate_password_hash(f["new"]), u["id"]))
                flash("Kata sandi berhasil diganti.", "ok")
        elif act == "clinic" and u["role"] == "admin":
            for k in ("clinic_name", "clinic_phone", "clinic_hours", "clinic_address"):
                ex("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, f.get(k, "").strip()))
            flash("Informasi klinik diperbarui.", "ok")
        return redirect(url_for("settings"))
    return render_template("settings.html")


@app.errorhandler(404)
def nf(_):
    return render_template("error.html", code=404, msg="Halaman yang Anda cari tidak ditemukan."), 404


@app.errorhandler(400)
def bad(e):
    return render_template("error.html", code=400, msg=getattr(e, "description", "Permintaan tidak valid.")), 400


# ------------------------------------------------------------------ CSS
CSS = r"""
:root{--p:#0d9488;--p2:#2563eb;--grad:linear-gradient(135deg,#0d9488 0%,#0891b2 48%,#2563eb 100%);
--bg:#eaf6f8;--card:#fff;--tx:#0f2a3a;--mut:#62809a;--bd:#d8e8ee;--soft:#f1f9fb;
--sb:linear-gradient(185deg,#0a3d62 0%,#0b6477 58%,#0d9488 100%);--sh:0 12px 32px rgba(13,74,110,.10);--r:18px}
[data-theme=dark]{--bg:#0a1822;--card:#11283a;--tx:#e6f1f7;--mut:#8fa9bd;--bd:#1f3b52;--soft:#0e2233;--sh:0 12px 32px rgba(0,0,0,.4)}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:'Poppins',system-ui,-apple-system,'Segoe UI',sans-serif;background:var(--bg);color:var(--tx);font-size:14.5px;line-height:1.55;
background-image:radial-gradient(900px 420px at 100% -10%,rgba(13,148,136,.16),transparent 60%),radial-gradient(700px 400px at -10% 110%,rgba(37,99,235,.13),transparent 60%);background-attachment:fixed}
a{color:var(--p);text-decoration:none}
:focus-visible{outline:3px solid rgba(37,99,235,.55);outline-offset:2px;border-radius:8px}
.app{display:flex;min-height:100vh}
.sb{width:262px;background:var(--sb);color:#fff;position:fixed;inset:0 auto 0 0;display:flex;flex-direction:column;padding:22px 14px;z-index:50;transition:transform .25s}
.brand{display:flex;gap:12px;align-items:center;padding:4px 10px 18px;border-bottom:1px solid rgba(255,255,255,.15);margin-bottom:14px}
.logo{width:44px;height:44px;border-radius:14px;background:#fff;display:grid;place-items:center;box-shadow:0 6px 16px rgba(0,0,0,.2)}
.logo i{display:block;position:relative;width:22px;height:22px}
.logo i:before,.logo i:after{content:"";position:absolute;background:#e11d48;border-radius:3px}
.logo i:before{left:8px;top:0;width:6px;height:22px}.logo i:after{left:0;top:8px;width:22px;height:6px}
.brand b{display:block;font-size:15px;line-height:1.2}.brand small{opacity:.75;font-size:11.5px}
.menu{flex:1;overflow:auto;display:flex;flex-direction:column;gap:3px}
.menu a{display:flex;gap:12px;align-items:center;padding:11px 14px;border-radius:12px;color:rgba(255,255,255,.88);font-weight:500;transition:.18s}
.menu a:hover{background:rgba(255,255,255,.12);color:#fff}
.menu a.on{background:#fff;color:#0b6477;font-weight:600;box-shadow:0 8px 18px rgba(0,0,0,.18)}
.menu .ic{width:22px;text-align:center}
.sbf{margin-top:12px;padding-top:12px;border-top:1px solid rgba(255,255,255,.15)}
.sbf a{display:flex;gap:12px;padding:11px 14px;border-radius:12px;color:#ffd7d7;font-weight:600}
.sbf a:hover{background:rgba(225,29,72,.35);color:#fff}
.main{flex:1;margin-left:262px;padding:26px 32px 40px;min-width:0}
.top{display:flex;justify-content:space-between;align-items:center;gap:14px;margin-bottom:22px}
.burger{display:none;border:0;background:var(--card);box-shadow:var(--sh);width:44px;height:44px;border-radius:12px;font-size:20px;cursor:pointer;color:var(--tx)}
.who{display:flex;align-items:center;gap:12px;background:var(--card);padding:7px 16px 7px 8px;border-radius:40px;box-shadow:var(--sh)}
.av{width:38px;height:38px;border-radius:50%;background:var(--grad);color:#fff;display:grid;place-items:center;font-weight:700}
.who small{display:block;color:var(--mut);font-size:11.5px;line-height:1.1}
.tclock{color:var(--mut);font-size:13px}
.ph{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:20px}
.ph h1{font-size:25px;line-height:1.25}.ph p{color:var(--mut)}
.card{background:var(--card);border-radius:var(--r);box-shadow:var(--sh);padding:22px;border:1px solid var(--bd)}
.card h3{font-size:16px;margin-bottom:14px}
.grid{display:grid;gap:18px}.g2{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(4,1fr)}
.g21{grid-template-columns:2fr 1fr}.g12{grid-template-columns:1fr 1.4fr}
.hero{position:relative;overflow:hidden;background:var(--grad);color:#fff;border-radius:24px;padding:30px 34px;display:grid;grid-template-columns:1.2fr 1fr;gap:20px;align-items:center;margin-bottom:22px;box-shadow:0 18px 40px rgba(13,116,144,.3)}
.hero:before{content:"";position:absolute;width:340px;height:340px;border-radius:50%;background:rgba(255,255,255,.09);right:-90px;top:-130px}
.hero h2{font-size:26px;line-height:1.25;margin-bottom:8px}.hero p{opacity:.92;margin-bottom:18px;max-width:46ch}
.hero .hsvg{width:100%;max-height:230px;filter:drop-shadow(0 12px 18px rgba(0,0,0,.2));position:relative}
.stat{display:flex;gap:15px;align-items:center}
.sic{width:52px;height:52px;border-radius:16px;display:grid;place-items:center;font-size:24px;color:#fff;flex:none}
.stat b{font-size:22px;display:block;line-height:1.2}.stat span{color:var(--mut);font-size:12.5px}
.c1{background:linear-gradient(135deg,#0d9488,#2dd4bf)}.c2{background:linear-gradient(135deg,#2563eb,#60a5fa)}
.c3{background:linear-gradient(135deg,#f59e0b,#fbbf24)}.c4{background:linear-gradient(135deg,#e11d48,#fb7185)}.c5{background:linear-gradient(135deg,#7c3aed,#a78bfa)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:0;cursor:pointer;background:var(--grad);color:#fff;font:600 14px 'Poppins',sans-serif;padding:11px 20px;border-radius:12px;box-shadow:0 8px 18px rgba(13,116,144,.28);transition:.18s}
.btn:hover{transform:translateY(-2px);box-shadow:0 12px 22px rgba(13,116,144,.35)}
.btn.sec{background:transparent;color:var(--p);box-shadow:none;border:1.6px solid var(--p)}
.btn.sec:hover{background:var(--p);color:#fff}
.btn.red{background:linear-gradient(135deg,#e11d48,#fb7185);box-shadow:0 8px 18px rgba(225,29,72,.25)}
.btn.wh{background:#fff;color:#0b6477;box-shadow:0 8px 18px rgba(0,0,0,.15)}
.btn.sm{padding:7px 13px;font-size:12.5px;border-radius:10px}.btn.block{width:100%}
.bdg{display:inline-block;padding:3px 11px;border-radius:30px;font-size:11.5px;font-weight:600;background:rgba(13,148,136,.13);color:#0d7f75}
.bdg.Menunggu{background:#fef3c7;color:#b45309}.bdg.Dikonfirmasi{background:#dbeafe;color:#1d4ed8}
.bdg.Selesai{background:#d1fae5;color:#047857}.bdg.Dibatalkan{background:#fee2e2;color:#b91c1c}.bdg.info{background:#e0f2fe;color:#0369a1}
.bdg.low{background:#fee2e2;color:#b91c1c}
label{font-weight:600;font-size:13px;display:block;margin-bottom:6px}
input,select,textarea{width:100%;font:inherit;color:var(--tx);background:var(--soft);border:1.6px solid var(--bd);border-radius:12px;padding:11px 14px;transition:.15s}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--p);box-shadow:0 0 0 4px rgba(13,148,136,.14);background:var(--card)}
input[type=color]{padding:3px;height:44px}input[type=radio]{width:auto}
textarea{resize:vertical;min-height:90px}
.fg{margin-bottom:16px}.row2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.filters{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:20px}.filters input{flex:1;min-width:220px}.filters select{width:210px}
.flash{padding:13px 18px;border-radius:14px;margin-bottom:18px;font-weight:500;display:flex;gap:10px;align-items:center}
.flash.ok{background:#d1fae5;color:#065f46;border:1px solid #a7f3d0}.flash.err{background:#fee2e2;color:#991b1b;border:1px solid #fecaca}
.thumb{aspect-ratio:1;border-radius:16px;overflow:hidden;background:var(--soft);margin-bottom:14px}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.item{display:flex;flex-direction:column}.item h4{font-size:15.5px;line-height:1.35;margin:6px 0 4px}
.item .d{color:var(--mut);font-size:12.8px;flex:1;margin-bottom:12px}.price{font-weight:700;color:var(--p);font-size:16px}
.item .meta{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.buy{display:grid;grid-template-columns:62px 1fr auto;gap:8px}.buy input,.buy select{padding:8px 10px;border-radius:10px}
.acts{display:flex;gap:8px;flex-wrap:wrap}.acts form{display:inline}
.doc .thumb{aspect-ratio:1.25}.doc .info{font-size:13px;color:var(--mut);display:grid;gap:3px;margin:8px 0 14px}
.tbl{overflow-x:auto}table{width:100%;border-collapse:collapse}
th{text-align:left;font-size:12.5px;color:var(--mut);padding:11px 12px;border-bottom:2px solid var(--bd);white-space:nowrap}
td{padding:12px;border-bottom:1px solid var(--bd);vertical-align:middle}tr:hover td{background:var(--soft)}
td form.inl{display:flex;gap:8px;align-items:center;flex-wrap:wrap}td form.inl select{width:140px;padding:7px 10px}td form.inl input{width:190px;padding:7px 10px}
.tabs{display:flex;gap:8px;background:var(--card);padding:6px;border-radius:14px;width:max-content;max-width:100%;box-shadow:var(--sh);margin-bottom:18px;border:1px solid var(--bd)}
.tabs a{padding:9px 20px;border-radius:10px;font-weight:600;color:var(--mut)}.tabs a.on{background:var(--grad);color:#fff}
.chart{position:relative;height:270px}
.li{display:flex;gap:14px;align-items:center;padding:13px 0;border-bottom:1px dashed var(--bd)}.li:last-child{border:0}
.dt{width:52px;text-align:center;background:var(--grad);color:#fff;border-radius:14px;padding:6px 0;flex:none;line-height:1.15}
.dt b{display:block;font-size:19px}.dt small{font-size:10.5px;opacity:.9}
.li .t{flex:1;min-width:0}.li .t b{display:block}.li .t span{color:var(--mut);font-size:12.5px}
.empty{text-align:center;color:var(--mut);padding:28px 10px}
.pk{display:block;cursor:pointer;position:relative}.pk input{position:absolute;opacity:0}
.pk .in{border:2px solid var(--bd);border-radius:16px;padding:16px;background:var(--card);transition:.18s;height:100%}
.pk input:checked+.in{border-color:var(--p);background:rgba(13,148,136,.08);box-shadow:0 0 0 4px rgba(13,148,136,.13)}
.pk input:focus-visible+.in{outline:3px solid rgba(37,99,235,.55)}
.pk .em{font-size:28px}.pk b{display:block}.pk small{color:var(--mut);display:block;margin:4px 0 8px}
#map{height:430px;border-radius:16px;z-index:1}
.hosp{padding:13px 14px;border:1px solid var(--bd);border-radius:14px;margin-bottom:10px;background:var(--soft)}
.hosp b{display:block}.hosp span{color:var(--mut);font-size:12.5px}
.sw{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.tip{display:flex;gap:14px;align-items:flex-start}.tip .e{font-size:30px}
.bmi{font-size:40px;font-weight:700;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.foot{text-align:center;color:var(--mut);font-size:12.5px;margin-top:34px}
/* AUTH */
.auth{min-height:100vh;display:grid;grid-template-columns:1.1fr 1fr}
.aL{background:var(--grad);color:#fff;padding:48px 56px;display:flex;flex-direction:column;justify-content:center;position:relative;overflow:hidden}
.aL:before,.aL:after{content:"";position:absolute;border-radius:50%;background:rgba(255,255,255,.08)}
.aL:before{width:420px;height:420px;left:-140px;top:-160px}.aL:after{width:320px;height:320px;right:-100px;bottom:-110px}
.aL>*{position:relative}.aL h1{font-size:34px;line-height:1.2;margin:18px 0 12px;max-width:16ch}.aL p{opacity:.93;max-width:44ch}
.aL .hsvg{width:100%;max-width:520px;margin-top:26px;filter:drop-shadow(0 18px 26px rgba(0,0,0,.25))}
.ft{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}.ft span{background:rgba(255,255,255,.17);padding:6px 14px;border-radius:30px;font-size:13px;backdrop-filter:blur(4px)}
.aR{display:grid;place-items:center;padding:34px 24px}.box{width:100%;max-width:440px}
.box h2{font-size:27px;margin-bottom:4px}.box .sub{color:var(--mut);margin-bottom:22px}
.demo{margin-top:18px;padding:13px 16px;border-radius:14px;background:var(--soft);border:1px dashed var(--bd);font-size:12.8px;color:var(--mut)}
.err{text-align:center;padding:60px 20px}.err h1{font-size:70px;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
@media(max-width:1100px){.g4{grid-template-columns:repeat(2,1fr)}.g3{grid-template-columns:repeat(2,1fr)}.g21,.g12{grid-template-columns:1fr}.hero{grid-template-columns:1fr}.hero .hsvg{max-height:190px}}
@media(max-width:860px){.sb{transform:translateX(-100%)}.sb.open{transform:none}.main{margin-left:0;padding:18px 16px 34px}.burger{display:block}
.auth{grid-template-columns:1fr}.aL{padding:30px 24px}.aL .hsvg{max-width:340px}.tclock{display:none}}
@media(max-width:600px){.g2,.g3,.g4{grid-template-columns:1fr}.row2{grid-template-columns:1fr}.hero{padding:22px}.who div{display:none}.who{padding:6px}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}

/* MODERN UI REFINEMENT */
:root{--r:20px;--sh:0 14px 38px rgba(15,75,105,.09)}
body{letter-spacing:.01em}
.sb{box-shadow:10px 0 35px rgba(5,45,67,.12);backdrop-filter:blur(18px)}
.brand{padding-bottom:22px}.logo{border-radius:15px}
.menu a{min-height:46px;font-size:13.5px;position:relative}
.menu a.on{background:rgba(255,255,255,.97);box-shadow:0 10px 22px rgba(2,35,52,.2)}
.menu a.on:before{content:"";position:absolute;left:-14px;top:10px;bottom:10px;width:4px;border-radius:0 6px 6px 0;background:#fbbf24}
.main{padding-top:30px}
.top{position:sticky;top:0;z-index:30;padding:8px 0 14px;background:linear-gradient(180deg,var(--bg) 72%,transparent);backdrop-filter:blur(8px)}
.card{border-radius:20px;box-shadow:var(--sh);transition:transform .2s ease,box-shadow .2s ease}
.card:hover{box-shadow:0 18px 42px rgba(15,75,105,.13)}
.ph h1{font-size:clamp(22px,2.2vw,29px);font-weight:700;letter-spacing:-.035em}
.ph p{margin-top:5px;font-size:13.5px}
.hero{border-radius:26px;padding:clamp(22px,3vw,36px);box-shadow:0 22px 48px rgba(13,116,144,.22)}
.hero h2{font-size:clamp(23px,2.5vw,32px);letter-spacing:-.035em}
.btn{min-height:42px;border-radius:12px;font-weight:600;letter-spacing:.01em}
.btn:focus-visible,.burger:focus-visible{outline:3px solid rgba(37,99,235,.5);outline-offset:3px}
input,select,textarea{min-height:44px;border-radius:12px}
textarea{min-height:104px}
.tbl{border-radius:18px}
thead th,th{font-weight:700;letter-spacing:.02em}
tbody tr:last-child td{border-bottom:0}
.item .thumb,.doc .thumb{border-radius:18px}
.item .price{font-size:17px}
.flash{border-radius:14px;box-shadow:0 6px 18px rgba(15,75,105,.05)}
.tabs{overflow-x:auto;white-space:nowrap}
.auth{background:var(--bg)}
.aL{padding:clamp(28px,5vw,64px);background:linear-gradient(145deg,#087f8c 0%,#0d9488 42%,#2563eb 100%)}
.aL h1{letter-spacing:-.04em;font-size:clamp(28px,3.3vw,42px)}
.aR{background:radial-gradient(circle at 85% 15%,rgba(13,148,136,.09),transparent 32%),var(--bg)}
.box{background:var(--card);border:1px solid var(--bd);border-radius:24px;padding:clamp(22px,3vw,34px);box-shadow:0 22px 60px rgba(15,75,105,.10)}
.box h2{letter-spacing:-.035em}
.demo{line-height:1.9}
.foot{padding-bottom:8px}
@media(max-width:860px){
 .sb{box-shadow:18px 0 55px rgba(4,35,52,.25)}
 .main{padding:14px 14px 30px}
 .top{top:0;margin-bottom:16px}
 .auth{min-height:100svh}
 .aL{min-height:300px}
 .aL .hsvg{max-height:170px;object-fit:contain;object-position:left}
}
@media(max-width:600px){
 .main{padding-left:12px;padding-right:12px}
 .card{padding:17px;border-radius:17px}
 .hero{border-radius:20px}
 .hero h2{font-size:23px}
 .ph{margin-bottom:16px}
 .ph h1{font-size:22px}
 .stat b{font-size:20px}
 .buy{grid-template-columns:58px minmax(90px,1fr);}
 .buy button{grid-column:1/-1;width:100%}
 .auth{display:block}
 .aL{padding:26px 22px 18px;min-height:0}
 .aL h1{font-size:27px;margin:12px 0 8px}
 .aL .hsvg{display:none}
 .aR{padding:22px 14px 30px;min-height:55vh}
 .box{padding:22px 18px}
 #map{height:340px}
}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}.card,.btn{transition:none}}

"""

# ------------------------------------------------------------------ TEMPLATES
T = {}

T["layout.html"] = """<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{% block title %}{{ clinic.clinic_name }}{% endblock %} | {{ clinic.clinic_name }}</title>
<script>document.documentElement.dataset.theme=localStorage.getItem('theme')||'light'</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{{ css|safe }}</style></head><body>{% block body %}{% endblock %}</body></html>"""

T["app.html"] = """{% extends 'layout.html' %}{% block body %}
<div class="app">
<aside class="sb" id="sb">
 <div class="brand"><div class="logo"><i></i></div><div><b>{{ clinic.clinic_name }}</b><small>{{ 'Panel Admin' if user.role=='admin' else 'Portal Pasien' }}</small></div></div>
 <nav class="menu">{% for ep,ic,lb in nav %}<a href="{{ url_for(ep) }}" aria-current="{{ 'page' if request.endpoint==ep or (ep=='doctors' and request.endpoint=='doctor_form') or (ep=='medicines' and request.endpoint=='med_form') else 'false' }}" class="{{ 'on' if request.endpoint==ep or (ep=='doctors' and request.endpoint=='doctor_form') or (ep=='medicines' and request.endpoint=='med_form') }}" onclick="if(window.innerWidth<=860)document.getElementById('sb').classList.remove('open')"><span class="ic">{{ ic }}</span>{{ lb }}</a>{% endfor %}</nav>
 <div class="sbf"><a href="{{ url_for('logout') }}" onclick="return confirm('Yakin ingin keluar?')"><span class="ic">🚪</span>Keluar</a></div>
</aside>
<main class="main">
 <div class="top"><button class="burger" onclick="document.getElementById('sb').classList.toggle('open')" aria-label="Menu">☰</button>
  <div class="tclock" id="clock"></div>
  <div class="who"><div class="av">{{ user.name[0]|upper }}</div><div><b>{{ user.name }}</b><small>{{ 'Administrator' if user.role=='admin' else 'Pasien' }}</small></div></div></div>
 {% with m=get_flashed_messages(with_categories=true) %}{% for c,t in m %}<div class="flash {{ c }}">{{ '✅' if c=='ok' else '⚠️' }} {{ t }}</div>{% endfor %}{% endwith %}
 {% block content %}{% endblock %}
 <div class="foot">© {{ today[:4] }} {{ clinic.clinic_name }} · {{ clinic.clinic_phone }} · {{ clinic.clinic_hours }}</div>
</main></div>
<script>
const cl=document.getElementById('clock');function tick(){cl.textContent=new Date().toLocaleString('id-ID',{weekday:'long',day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'})}tick();setInterval(tick,30000);
document.addEventListener('click',e=>{const s=document.getElementById('sb');if(window.innerWidth<=860&&s.classList.contains('open')&&!s.contains(e.target)&&!e.target.closest('.burger'))s.classList.remove('open')});
</script>{% block scripts %}{% endblock %}{% endblock %}"""

T["auth.html"] = """{% extends 'layout.html' %}{% block body %}
<div class="auth">
 <section class="aL">
  <div class="brand" style="border:0"><div class="logo"><i></i></div><div><b style="font-size:18px">{{ clinic.clinic_name }}</b><small>Sehat bersama, setiap hari</small></div></div>
  <h1>Layanan kesehatan yang dekat dengan Anda</h1>
  <p>Buat janji dengan dokter spesialis, beli obat, jadwalkan check up, dan temukan rumah sakit terdekat dalam satu aplikasi.</p>
  <div class="ft"><span>👨‍⚕️ 10 dokter spesialis</span><span>💊 30 jenis obat</span><span>🏥 Peta RS terdekat</span></div>
  {{ hospital_svg }}
 </section>
 <section class="aR"><div class="box">
  {% with m=get_flashed_messages(with_categories=true) %}{% for c,t in m %}<div class="flash {{ c }}">{{ '✅' if c=='ok' else '⚠️' }} {{ t }}</div>{% endfor %}{% endwith %}
  {% block form %}{% endblock %}</div></section>
</div>{% endblock %}"""

T["login.html"] = """{% extends 'auth.html' %}{% block title %}Masuk{% endblock %}{% block form %}
<h2>Masuk ke akun Anda</h2><p class="sub">Gunakan username atau email yang terdaftar.</p>
<form method="post">{{ csrf_field() }}
 <div class="fg"><label for="u">Username atau email</label><input id="u" name="username" required autofocus placeholder="contoh: pasien"></div>
 <div class="fg"><label for="p">Kata sandi</label><input id="p" type="password" name="password" required placeholder="Masukkan kata sandi"></div>
 <button class="btn block">Masuk</button>
</form>
<p style="margin-top:18px;text-align:center">Belum punya akun? <a href="{{ url_for('register') }}"><b>Daftar sebagai pasien</b></a></p>
<div class="demo"><b>Akun demo</b><br>Admin: <code>admin</code> / <code>admin123</code><br>Pasien: <code>pasien</code> / <code>pasien123</code></div>
{% endblock %}"""

T["register.html"] = """{% extends 'auth.html' %}{% block title %}Daftar{% endblock %}{% block form %}
<h2>Buat akun pasien</h2><p class="sub">Gratis dan hanya butuh satu menit.</p>
<form method="post">{{ csrf_field() }}
 <div class="fg"><label>Nama lengkap</label><input name="name" required value="{{ request.form.name }}"></div>
 <div class="row2"><div class="fg"><label>Username</label><input name="username" required value="{{ request.form.username }}"></div>
 <div class="fg"><label>No. telepon</label><input name="phone" value="{{ request.form.phone }}"></div></div>
 <div class="fg"><label>Email</label><input type="email" name="email" required value="{{ request.form.email }}"></div>
 <div class="row2"><div class="fg"><label>Kata sandi</label><input type="password" name="password" required minlength="6"></div>
 <div class="fg"><label>Ulangi kata sandi</label><input type="password" name="password2" required minlength="6"></div></div>
 <button class="btn block">Daftar sekarang</button>
</form>
<p style="margin-top:18px;text-align:center">Sudah punya akun? <a href="{{ url_for('login') }}"><b>Masuk</b></a></p>
{% endblock %}"""

T["error.html"] = """{% extends 'layout.html' %}{% block body %}<div class="err"><h1>{{ code }}</h1><p style="margin:10px 0 20px">{{ msg }}</p>
<a class="btn" href="{{ url_for('index') }}">Kembali ke beranda</a></div>{% endblock %}"""

T["dash_admin.html"] = """{% extends 'app.html' %}{% block title %}Dashboard{% endblock %}{% block content %}
<div class="hero"><div><h2>Halo, {{ user.name }} 👋</h2><p>Ringkasan operasional klinik hari ini. Ada <b>{{ stats.pending }}</b> konsultasi yang menunggu konfirmasi dan <b>{{ stats.today }}</b> jadwal hari ini.</p>
<a class="btn wh" href="{{ url_for('admin_consults', f='Menunggu') }}">Tinjau konsultasi</a></div>{{ hospital_svg }}</div>
<div class="grid g4" style="margin-bottom:18px">
 <div class="card stat"><div class="sic c1">🧑‍🤝‍🧑</div><div><b>{{ stats.patients }}</b><span>Total pasien</span></div></div>
 <div class="card stat"><div class="sic c2">👨‍⚕️</div><div><b>{{ stats.doctors }}</b><span>Dokter spesialis</span></div></div>
 <div class="card stat"><div class="sic c3">💊</div><div><b>{{ stats.meds }}</b><span>Jenis obat</span></div></div>
 <div class="card stat"><div class="sic c4">💰</div><div><b>{{ stats.revenue|rp }}</b><span>Pendapatan 6 bulan</span></div></div>
</div>
<div class="grid g21" style="margin-bottom:18px">
 <div class="card"><h3>📈 Pendapatan per bulan</h3><div class="chart"><canvas id="c1"></canvas></div></div>
 <div class="card"><h3>🩺 Konsultasi per spesialis</h3><div class="chart"><canvas id="c2"></canvas></div></div>
</div>
<div class="grid g3" style="margin-bottom:18px">
 <div class="card"><h3>💊 Obat terlaris</h3><div class="chart"><canvas id="c3"></canvas></div></div>
 <div class="card"><h3>📊 Status konsultasi</h3><div class="chart"><canvas id="c4"></canvas></div></div>
 <div class="card"><h3>🧑‍🤝‍🧑 Pasien baru & konsultasi</h3><div class="chart"><canvas id="c5"></canvas></div></div>
</div>
<div class="grid g21">
 <div class="card"><h3>🗓️ Konsultasi terbaru</h3><div class="tbl"><table><tr><th>Pasien</th><th>Dokter</th><th>Jadwal</th><th>Status</th></tr>
 {% for r in recent %}<tr><td>{{ r.pname }}</td><td>{{ r.dname }}</td><td>{{ r.date|tgl }}, {{ r.time }}</td><td><span class="bdg {{ r.status }}">{{ r.status }}</span></td></tr>{% endfor %}</table></div></div>
 <div class="card"><h3>⚠️ Stok obat menipis</h3>{% for m in low %}<div class="li"><div class="t"><b>{{ m.name }}</b><span>{{ m.category }}</span></div><span class="bdg low">{{ m.stock }} sisa</span></div>{% else %}<div class="empty">Semua stok aman.</div>{% endfor %}
 <a class="btn sec sm" style="margin-top:12px" href="{{ url_for('medicines') }}">Kelola obat</a></div>
</div>{% endblock %}
{% block scripts %}<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script><script>
const D={{ data|tojson }};const P=['#0d9488','#2563eb','#f59e0b','#e11d48','#7c3aed','#06b6d4','#84cc16','#f97316','#ec4899','#64748b'];
Chart.defaults.font.family='Poppins';Chart.defaults.color=getComputedStyle(document.body).color;
const grid={color:'rgba(120,150,170,.18)'};
new Chart(c1,{type:'bar',data:{labels:D.labels,datasets:[{label:'Pendapatan (Rp)',data:D.revenue,backgroundColor:'#0d9488',borderRadius:10}]},options:{maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{grid,ticks:{callback:v=>(v/1000000).toFixed(1)+' jt'}},x:{grid:{display:false}}}}});
new Chart(c2,{type:'doughnut',data:{labels:D.spec[0],datasets:[{data:D.spec[1],backgroundColor:P,borderWidth:0}]},options:{maintainAspectRatio:false,cutout:'62%',plugins:{legend:{position:'bottom',labels:{boxWidth:10,font:{size:11}}}}}});
new Chart(c3,{type:'bar',data:{labels:D.top[0],datasets:[{data:D.top[1],backgroundColor:P,borderRadius:8}]},options:{indexAxis:'y',maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{grid},y:{grid:{display:false},ticks:{font:{size:10}}}}}});
new Chart(c4,{type:'pie',data:{labels:D.stat[0],datasets:[{data:D.stat[1],backgroundColor:['#f59e0b','#2563eb','#10b981','#e11d48'],borderWidth:0}]},options:{maintainAspectRatio:false,plugins:{legend:{position:'bottom',labels:{boxWidth:10}}}}});
new Chart(c5,{type:'line',data:{labels:D.labels,datasets:[{label:'Pasien baru',data:D.newusers,borderColor:'#2563eb',backgroundColor:'rgba(37,99,235,.12)',fill:true,tension:.4},{label:'Konsultasi',data:D.cons,borderColor:'#0d9488',backgroundColor:'rgba(13,148,136,.12)',fill:true,tension:.4}]},options:{maintainAspectRatio:false,plugins:{legend:{position:'bottom',labels:{boxWidth:10}}},scales:{y:{grid,beginAtZero:true,ticks:{precision:0}},x:{grid:{display:false}}}}});
</script>{% endblock %}"""

T["dash_user.html"] = """{% extends 'app.html' %}{% block title %}Dashboard{% endblock %}{% block content %}
<div class="hero"><div><h2>Halo, {{ user.name.split()[0] }}! Semoga sehat selalu 💙</h2><p>Kelola janji dokter, pembelian obat, dan jadwal check up Anda di sini.</p>
<div class="acts"><a class="btn wh" href="{{ url_for('consult_new') }}">📝 Buat janji dokter</a><a class="btn wh" href="{{ url_for('hospitals') }}">🏥 RS terdekat</a></div></div>{{ hospital_svg }}</div>
<div class="grid g4" style="margin-bottom:18px">
 <div class="card stat"><div class="sic c1">🩺</div><div><b>{{ stats.cons }}</b><span>Total konsultasi</span></div></div>
 <div class="card stat"><div class="sic c2">🗓️</div><div><b>{{ stats.upcoming }}</b><span>Jadwal mendatang</span></div></div>
 <div class="card stat"><div class="sic c3">💊</div><div><b>{{ stats.buys }}</b><span>Pembelian obat</span></div></div>
 <div class="card stat"><div class="sic c4">💳</div><div><b>{{ stats.spend|rp }}</b><span>Total belanja obat</span></div></div>
</div>
<div class="grid g2" style="margin-bottom:18px">
 <div class="card"><h3>📈 Konsultasi per bulan</h3><div class="chart"><canvas id="c1"></canvas></div></div>
 <div class="card"><h3>💸 Belanja obat per bulan</h3><div class="chart"><canvas id="c2"></canvas></div></div>
</div>
<div class="grid g21">
 <div class="card"><h3>📅 Jadwal mendatang</h3>
  {% for c in up_c %}<div class="li"><div class="dt"><b>{{ c.date[8:10] }}</b><small>{{ c.date|tgl|replace(c.date[8:10]|int|string~' ','') }}</small></div><div class="t"><b>{{ c.dname }}</b><span>{{ c.sp }} · {{ c.time }} · {{ c.complaint }}</span></div><span class="bdg {{ c.status }}">{{ c.status }}</span></div>{% endfor %}
  {% for k in up_k %}<div class="li"><div class="dt c2" style="background:linear-gradient(135deg,#2563eb,#60a5fa)"><b>{{ k.date[8:10] }}</b><small>CU</small></div><div class="t"><b>Check up paket {{ k.package }}</b><span>{{ k.date|tgl }} · {{ k.time }}</span></div><span class="bdg {{ k.status }}">{{ k.status }}</span></div>{% endfor %}
  {% if not up_c and not up_k %}<div class="empty">Belum ada jadwal. <a href="{{ url_for('consult_new') }}"><b>Buat janji sekarang</b></a></div>{% endif %}</div>
 <div class="card"><h3>💡 Tips kesehatan hari ini</h3><div class="tip"><div class="e">{{ tip[0] }}</div><div><b>{{ tip[1] }}</b><p style="color:var(--mut)">{{ tip[2] }}</p></div></div>
  <hr style="border:0;border-top:1px dashed var(--bd);margin:18px 0"><h3>🚑 Darurat?</h3><p style="color:var(--mut)">Hubungi <b>119</b> (gawat darurat) atau <b>112</b>. Telepon klinik: <b>{{ clinic.clinic_phone }}</b></p></div>
</div>{% endblock %}
{% block scripts %}<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script><script>
const D={{ data|tojson }};Chart.defaults.font.family='Poppins';Chart.defaults.color=getComputedStyle(document.body).color;const grid={color:'rgba(120,150,170,.18)'};
new Chart(c1,{type:'line',data:{labels:D.labels,datasets:[{label:'Konsultasi',data:D.cons,borderColor:'#0d9488',backgroundColor:'rgba(13,148,136,.15)',fill:true,tension:.4,pointRadius:5}]},options:{maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true,grid,ticks:{precision:0}},x:{grid:{display:false}}}}});
new Chart(c2,{type:'bar',data:{labels:D.labels,datasets:[{label:'Belanja (Rp)',data:D.spend,backgroundColor:'#2563eb',borderRadius:10}]},options:{maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{grid,beginAtZero:true},x:{grid:{display:false}}}}});
</script>{% endblock %}"""

T["doctors.html"] = """{% extends 'app.html' %}{% block title %}Dokter{% endblock %}{% block content %}
<div class="ph"><div><h1>👨‍⚕️ {{ 'Kelola Dokter' if user.role=='admin' else 'Daftar Dokter Spesialis' }}</h1><p>{{ doctors|length }} dokter ditampilkan</p></div>
{% if user.role=='admin' %}<a class="btn" href="{{ url_for('doctor_form') }}">＋ Tambah dokter</a>{% endif %}</div>
<form class="filters" method="get"><input name="q" value="{{ qs }}" placeholder="Cari nama atau spesialis…" aria-label="Cari dokter">
<select name="sp" onchange="this.form.submit()" aria-label="Spesialis"><option value="">Semua spesialis</option>{% for s in specs %}<option {{ 'selected' if s==sp }}>{{ s }}</option>{% endfor %}</select><button class="btn">Cari</button></form>
<div class="grid g3">{% for d in doctors %}<div class="card doc item">
 <div class="thumb"><img src="{{ url_for('doc_img', id=d.id) }}" alt="Foto {{ d.name }}" loading="lazy"></div>
 <span class="bdg info" style="align-self:flex-start">{{ d.specialty }}</span><h4>{{ d.name }}</h4>
 <div class="info"><span>⭐ {{ d.rating }} · {{ d.experience }} tahun pengalaman</span><span>🗓️ {{ d.schedule }}</span><span>📞 {{ d.phone }}</span><span class="d">{{ d.bio }}</span></div>
 <div class="meta"><span class="price">{{ d.fee|rp }}</span><span style="color:var(--mut);font-size:12px">per konsultasi</span></div>
 {% if user.role=='admin' %}<div class="acts"><a class="btn sec sm" href="{{ url_for('doctor_form', id=d.id) }}">✏️ Edit</a>
 <form method="post" action="{{ url_for('doctor_delete', id=d.id) }}" onsubmit="return confirm('Hapus {{ d.name }}?')">{{ csrf_field() }}<button class="btn red sm">🗑️ Hapus</button></form></div>
 {% else %}<a class="btn block" href="{{ url_for('consult_new', doctor_id=d.id) }}">📝 Buat janji</a>{% endif %}
</div>{% else %}<div class="card empty" style="grid-column:1/-1">Dokter tidak ditemukan. Coba kata kunci lain.</div>{% endfor %}</div>{% endblock %}"""

T["doctor_form.html"] = """{% extends 'app.html' %}{% block title %}Form Dokter{% endblock %}{% block content %}
<div class="ph"><div><h1>{{ 'Edit' if d and d.id is defined else 'Tambah' }} dokter</h1><p>Isi data dokter dengan lengkap.</p></div><a class="btn sec" href="{{ url_for('doctors') }}">← Kembali</a></div>
<div class="card" style="max-width:760px"><form method="post">{{ csrf_field() }}
 <div class="row2"><div class="fg"><label>Nama lengkap & gelar</label><input name="name" required value="{{ d.name if d else '' }}"></div>
 <div class="fg"><label>Spesialisasi</label><input name="specialty" required value="{{ d.specialty if d else '' }}"></div></div>
 <div class="row2"><div class="fg"><label>Pengalaman (tahun)</label><input type="number" min="0" name="experience" value="{{ d.experience if d else 5 }}"></div>
 <div class="fg"><label>Biaya konsultasi (Rp)</label><input type="number" min="0" name="fee" value="{{ d.fee if d else 200000 }}"></div></div>
 <div class="fg"><label>Jadwal praktik</label><input name="schedule" value="{{ d.schedule if d else '' }}" placeholder="Senin - Jumat, 09:00 - 15:00"></div>
 <div class="row2"><div class="fg"><label>No. telepon</label><input name="phone" value="{{ d.phone if d else '' }}"></div>
 <div class="fg"><label>Jenis kelamin (untuk ilustrasi)</label><select name="gender"><option value="L" {{ 'selected' if d and d.gender=='L' }}>Laki-laki</option><option value="P" {{ 'selected' if d and d.gender=='P' }}>Perempuan</option></select></div></div>
 <div class="fg"><label>Rating (1-5)</label><input type="number" step="0.1" min="1" max="5" name="rating" value="{{ d.rating if d else 4.5 }}"></div>
 <div class="fg"><label>Profil singkat</label><textarea name="bio">{{ d.bio if d else '' }}</textarea></div>
 <button class="btn">💾 Simpan dokter</button></form></div>{% endblock %}"""

T["medicines.html"] = """{% extends 'app.html' %}{% block title %}Obat{% endblock %}{% block content %}
<div class="ph"><div><h1>💊 {{ 'Kelola Obat' if user.role=='admin' else 'Apotek Klinik' }}</h1><p>{{ meds|length }} obat tersedia</p></div>
{% if user.role=='admin' %}<a class="btn" href="{{ url_for('med_form') }}">＋ Tambah obat</a>{% endif %}</div>
<form class="filters" method="get"><input name="q" value="{{ qs }}" placeholder="Cari nama obat…" aria-label="Cari obat">
<select name="cat" onchange="this.form.submit()" aria-label="Kategori"><option value="">Semua kategori</option>{% for c in cats %}<option {{ 'selected' if c==cat }}>{{ c }}</option>{% endfor %}</select><button class="btn">Cari</button></form>
<div class="grid g4">{% for m in meds %}<div class="card item">
 <div class="thumb"><img src="{{ m.image_url if m.image_url else url_for('med_img', id=m.id) }}" alt="Gambar {{ m.name }}" loading="lazy"></div>
 <span class="bdg info" style="align-self:flex-start">{{ m.category }}</span><h4>{{ m.name }}</h4><p class="d">{{ m.description }}</p>
 <div class="meta"><span class="price">{{ m.price|rp }}</span><span class="bdg {{ 'low' if m.stock<=20 else 'Selesai' }}">Stok {{ m.stock }}</span></div>
 {% if user.role=='admin' %}<div class="acts"><a class="btn sec sm" href="{{ url_for('med_form', id=m.id) }}">✏️ Edit</a>
 <form method="post" action="{{ url_for('med_delete', id=m.id) }}" onsubmit="return confirm('Hapus {{ m.name }}?')">{{ csrf_field() }}<button class="btn red sm">🗑️ Hapus</button></form></div>
 {% elif m.stock>0 %}<form class="buy" method="post" action="{{ url_for('med_buy', id=m.id) }}">{{ csrf_field() }}
  <input type="number" name="qty" min="1" max="{{ m.stock }}" value="1" aria-label="Jumlah"><select name="pay" aria-label="Pembayaran"><option>Tunai</option><option>Transfer</option><option>QRIS</option></select><button class="btn sm">Beli</button></form>
 {% else %}<button class="btn sm block" disabled style="opacity:.5">Stok habis</button>{% endif %}
</div>{% else %}<div class="card empty" style="grid-column:1/-1">Obat tidak ditemukan.</div>{% endfor %}</div>{% endblock %}"""

T["med_form.html"] = """{% extends 'app.html' %}{% block title %}Form Obat{% endblock %}{% block content %}
<div class="ph"><div><h1>{{ 'Edit' if m and m.id is defined else 'Tambah' }} obat</h1><p>Gambar obat dibuat otomatis dari bentuk dan warna, atau isi URL gambar sendiri.</p></div><a class="btn sec" href="{{ url_for('medicines') }}">← Kembali</a></div>
<div class="grid g12"><div class="card"><form method="post">{{ csrf_field() }}
 <div class="fg"><label>Nama obat</label><input name="name" required value="{{ m.name if m else '' }}"></div>
 <div class="row2"><div class="fg"><label>Kategori</label><input name="category" list="cl" required value="{{ m.category if m else '' }}"><datalist id="cl">{% for c in cats %}<option value="{{ c }}">{% endfor %}</datalist></div>
 <div class="fg"><label>Harga (Rp)</label><input type="number" min="0" name="price" required value="{{ m.price if m else '' }}"></div></div>
 <div class="row2"><div class="fg"><label>Stok</label><input type="number" min="0" name="stock" required value="{{ m.stock if m else '' }}"></div>
 <div class="fg"><label>Bentuk sediaan</label><select name="shape" id="shape">{% for s,l in [('tablet','Tablet'),('capsule','Kapsul'),('syrup','Sirup'),('tube','Salep / Tube'),('bottle','Botol'),('sachet','Sachet'),('drops','Tetes')] %}<option value="{{ s }}" {{ 'selected' if m and m.shape==s }}>{{ l }}</option>{% endfor %}</select></div></div>
 <div class="row2"><div class="fg"><label>Warna ilustrasi</label><input type="color" name="color" value="{{ m.color if m and m.color else '#0d9488' }}"></div>
 <div class="fg"><label>URL gambar (opsional)</label><input name="image_url" value="{{ m.image_url if m else '' }}" placeholder="https://…"></div></div>
 <div class="fg"><label>Deskripsi</label><textarea name="description">{{ m.description if m else '' }}</textarea></div>
 <button class="btn">💾 Simpan obat</button></form></div>
 <div class="card" style="text-align:center"><h3>Pratinjau gambar</h3>{% if m and m.id is defined %}<div class="thumb" style="max-width:260px;margin:auto"><img src="{{ m.image_url if m.image_url else url_for('med_img', id=m.id) }}" alt="Pratinjau"></div><p style="color:var(--mut);margin-top:10px">Pratinjau diperbarui setelah disimpan.</p>{% else %}<div class="empty">Pratinjau muncul setelah obat disimpan.</div>{% endif %}</div></div>{% endblock %}"""

T["consult_new.html"] = """{% extends 'app.html' %}{% block title %}Buat Janji{% endblock %}{% block content %}
<div class="ph"><div><h1>📝 Buat janji konsultasi</h1><p>Pilih dokter, tanggal, dan jam yang sesuai.</p></div></div>
<div class="grid g12"><div class="card"><form method="post">{{ csrf_field() }}
 <div class="fg"><label>Dokter</label><select name="doctor_id" id="doc" required onchange="show()">{% for d in docs %}<option value="{{ d.id }}" data-s="{{ d.schedule }}" data-f="{{ d.fee|rp }}" data-p="{{ d.specialty }}" {{ 'selected' if sel==d.id }}>{{ d.name }} — {{ d.specialty }}</option>{% endfor %}</select></div>
 <div class="row2"><div class="fg"><label>Tanggal</label><input type="date" name="date" min="{{ today }}" value="{{ today }}" required></div>
 <div class="fg"><label>Jam</label><select name="time">{% for s in slots %}<option>{{ s }}</option>{% endfor %}</select></div></div>
 <div class="fg"><label>Keluhan</label><textarea name="complaint" required placeholder="Ceritakan keluhan Anda secara singkat…"></textarea></div>
 <button class="btn">✅ Kirim janji</button></form></div>
 <div class="card"><h3>Info dokter</h3><div class="thumb" style="max-width:240px"><img id="dimg" alt="Foto dokter"></div><p><b id="dsp"></b></p><p style="color:var(--mut)">🗓️ <span id="dsc"></span></p><p class="price" id="dfe"></p></div></div>
<script>function show(){const o=document.getElementById('doc').selectedOptions[0];dsc.textContent=o.dataset.s;dfe.textContent=o.dataset.f;dsp.textContent=o.dataset.p;dimg.src='/img/doc/'+o.value+'.svg'}show()</script>{% endblock %}"""

T["history.html"] = """{% extends 'app.html' %}{% block title %}Riwayat{% endblock %}{% block content %}
<div class="ph"><div><h1>📜 Riwayat</h1><p>Seluruh konsultasi dan pembelian obat Anda.</p></div></div>
<div class="tabs"><a class="{{ 'on' if tab=='konsul' }}" href="?tab=konsul">Konsultasi ({{ cons|length }})</a><a class="{{ 'on' if tab=='obat' }}" href="?tab=obat">Pembelian obat ({{ buys|length }})</a></div>
<div class="card tbl">
{% if tab=='konsul' %}<table><tr><th>Tanggal</th><th>Dokter</th><th>Keluhan</th><th>Catatan dokter</th><th>Biaya</th><th>Status</th><th></th></tr>
{% for c in cons %}<tr><td>{{ c.date|tgl }}<br><small>{{ c.time }}</small></td><td><b>{{ c.dname }}</b><br><small>{{ c.sp }}</small></td><td>{{ c.complaint }}</td><td>{{ c.notes or '-' }}</td><td>{{ c.fee|rp }}</td><td><span class="bdg {{ c.status }}">{{ c.status }}</span></td>
<td>{% if c.status in ['Menunggu','Dikonfirmasi'] %}<form method="post" action="{{ url_for('consult_cancel', id=c.id) }}" onsubmit="return confirm('Batalkan janji ini?')">{{ csrf_field() }}<button class="btn red sm">Batalkan</button></form>{% endif %}</td></tr>
{% else %}<tr><td colspan="7" class="empty">Belum ada riwayat konsultasi.</td></tr>{% endfor %}</table>
{% else %}<table><tr><th>Tanggal</th><th>Obat</th><th>Jumlah</th><th>Harga satuan</th><th>Total</th><th>Bayar</th><th>Status</th></tr>
{% for b in buys %}<tr><td>{{ b.date }}</td><td><b>{{ b.med_name }}</b></td><td>{{ b.qty }}</td><td>{{ b.price|rp }}</td><td><b>{{ b.total|rp }}</b></td><td>{{ b.pay }}</td><td><span class="bdg Selesai">{{ b.status }}</span></td></tr>
{% else %}<tr><td colspan="7" class="empty">Belum ada pembelian obat.</td></tr>{% endfor %}</table>
<p style="text-align:right;margin-top:14px">Total belanja: <span class="price">{{ total|rp }}</span></p>{% endif %}</div>{% endblock %}"""

T["checkups.html"] = """{% extends 'app.html' %}{% block title %}Check Up{% endblock %}{% block content %}
<div class="ph"><div><h1>🧪 Jadwal check up</h1><p>Pilih paket pemeriksaan, lalu tentukan waktunya.</p></div></div>
<form method="post" class="card" style="margin-bottom:20px">{{ csrf_field() }}<h3>1. Pilih paket</h3>
<div class="grid g3" style="margin-bottom:20px">{% for p in packages %}<label class="pk"><input type="radio" name="package" value="{{ loop.index0 }}" required><div class="in"><div class="em">{{ p[3] }}</div><b>Paket {{ p[0] }}</b><small>{{ p[1] }}</small><span class="price">{{ p[2]|rp }}</span></div></label>{% endfor %}</div>
<h3>2. Tentukan jadwal</h3><div class="row2"><div class="fg"><label>Tanggal</label><input type="date" name="date" min="{{ today }}" value="{{ today }}" required></div><div class="fg"><label>Jam</label><select name="time">{% for s in slots %}<option>{{ s }}</option>{% endfor %}</select></div></div>
<div class="fg"><label>Catatan (opsional)</label><input name="notes" placeholder="Contoh: puasa 8 jam sebelumnya"></div><button class="btn">✅ Jadwalkan check up</button></form>
<div class="card tbl"><h3>Jadwal check up saya</h3><table><tr><th>Tanggal</th><th>Paket</th><th>Biaya</th><th>Catatan</th><th>Status</th><th></th></tr>
{% for k in mine %}<tr><td>{{ k.date|tgl }}, {{ k.time }}</td><td><b>{{ k.package }}</b></td><td>{{ k.price|rp }}</td><td>{{ k.notes or '-' }}</td><td><span class="bdg {{ k.status }}">{{ k.status }}</span></td>
<td>{% if k.status in ['Menunggu','Dikonfirmasi'] %}<form method="post" action="{{ url_for('checkup_cancel', id=k.id) }}" onsubmit="return confirm('Batalkan jadwal ini?')">{{ csrf_field() }}<button class="btn red sm">Batalkan</button></form>{% endif %}</td></tr>
{% else %}<tr><td colspan="6" class="empty">Belum ada jadwal check up.</td></tr>{% endfor %}</table></div>{% endblock %}"""

T["hospitals.html"] = """{% extends 'app.html' %}{% block title %}Rumah Sakit Terdekat{% endblock %}{% block content %}
<div class="ph"><div><h1>🏥 Rumah sakit terdekat</h1><p>Berdasarkan lokasi Anda (data OpenStreetMap).</p></div></div>
<div class="card" style="margin-bottom:18px"><div class="sw">
 <button class="btn" onclick="locate()">📍 Gunakan lokasi saya</button>
 <select id="rad" style="width:150px" onchange="reload()" aria-label="Radius"><option value="3000">Radius 3 km</option><option value="5000" selected>Radius 5 km</option><option value="10000">Radius 10 km</option><option value="20000">Radius 20 km</option></select>
 <input id="place" placeholder="Atau cari lokasi / kota…" style="flex:1;min-width:200px" onkeydown="if(event.key==='Enter')search()"><button class="btn sec" onclick="search()">Cari</button></div>
 <p id="st" style="color:var(--mut);margin-top:10px">Klik “Gunakan lokasi saya” dan izinkan akses lokasi di browser.</p></div>
<div class="grid g21"><div class="card"><div id="map"></div></div><div class="card" style="max-height:520px;overflow:auto"><h3>Daftar rumah sakit</h3><div id="list"><div class="empty">Belum ada data.</div></div></div></div>
{% endblock %}{% block scripts %}
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
let map=L.map('map').setView([-6.2,106.82],11),layer=L.layerGroup().addTo(map),me=null;
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'}).addTo(map);
const $=id=>document.getElementById(id);
function dist(a,b,c,d){const R=6371,t=x=>x*Math.PI/180,dl=t(c-a),dn=t(d-b),h=Math.sin(dl/2)**2+Math.cos(t(a))*Math.cos(t(c))*Math.sin(dn/2)**2;return 2*R*Math.asin(Math.sqrt(h))}
function locate(){if(!navigator.geolocation){$('st').textContent='Browser tidak mendukung geolokasi. Gunakan kolom pencarian.';return}
$('st').textContent='Mencari lokasi Anda…';navigator.geolocation.getCurrentPosition(p=>setMe(p.coords.latitude,p.coords.longitude),()=>{$('st').textContent='Izin lokasi ditolak. Ketik nama kota pada kolom pencarian.'},{timeout:12000})}
async function search(){const v=$('place').value.trim();if(!v)return;$('st').textContent='Mencari lokasi…';try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&q='+encodeURIComponent(v));const j=await r.json();if(!j.length){$('st').textContent='Lokasi tidak ditemukan.';return}setMe(+j[0].lat,+j[0].lon)}catch(e){$('st').textContent='Gagal mencari lokasi. Periksa koneksi internet.'}}
function setMe(la,lo){me=[la,lo];map.setView(me,13);reload()}
async function reload(){if(!me)return;const r=$('rad').value;$('st').textContent='Mencari rumah sakit…';
const qy=`[out:json][timeout:25];(node["amenity"="hospital"](around:${r},${me[0]},${me[1]});way["amenity"="hospital"](around:${r},${me[0]},${me[1]}););out center tags;`;
try{const res=await fetch('https://overpass-api.de/api/interpreter',{method:'POST',body:'data='+encodeURIComponent(qy)});const j=await res.json();
let hs=j.elements.map(e=>({n:e.tags.name||'Rumah sakit (tanpa nama)',la:e.lat||e.center.lat,lo:e.lon||e.center.lon,ph:e.tags.phone||e.tags['contact:phone']||'',ad:e.tags['addr:street']||''}));
hs.forEach(h=>h.d=dist(me[0],me[1],h.la,h.lo));hs.sort((a,b)=>a.d-b.d);draw(hs)}catch(e){$('st').textContent='Gagal memuat data rumah sakit. Coba lagi beberapa saat.'}}
function draw(hs){layer.clearLayers();L.circleMarker(me,{radius:9,color:'#2563eb',fillOpacity:.9}).addTo(layer).bindPopup('Lokasi Anda');
const box=$('list');box.innerHTML='';$('st').textContent=hs.length?`Ditemukan ${hs.length} rumah sakit di sekitar lokasi.`:'Tidak ada rumah sakit dalam radius ini. Perbesar radius.';
if(!hs.length)box.innerHTML='<div class="empty">Tidak ada hasil.</div>';
hs.forEach((h,i)=>{L.marker([h.la,h.lo]).addTo(layer).bindPopup('<b>'+esc(h.n)+'</b><br>'+h.d.toFixed(1)+' km');
const el=document.createElement('div');el.className='hosp';el.innerHTML=`<b>${i+1}. ${esc(h.n)}</b><span>📏 ${h.d.toFixed(1)} km ${h.ph?' · 📞 '+esc(h.ph):''}${h.ad?'<br>📍 '+esc(h.ad):''}</span><div style="margin-top:8px"><a class="btn sm" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${h.la},${h.lo}">🧭 Rute</a> <button class="btn sec sm" onclick="map.setView([${h.la},${h.lo}],16)">Lihat di peta</button></div>`;box.appendChild(el)})}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
</script>{% endblock %}"""

T["health.html"] = """{% extends 'app.html' %}{% block title %}Info Kesehatan{% endblock %}{% block content %}
<div class="ph"><div><h1>💚 Info kesehatan</h1><p>Hitung BMI, baca tips sehat, dan simpan nomor darurat.</p></div></div>
<div class="grid g2" style="margin-bottom:18px">
 <div class="card"><h3>⚖️ Kalkulator BMI</h3><div class="row2"><div class="fg"><label>Berat (kg)</label><input id="w" type="number" min="1" value="60"></div><div class="fg"><label>Tinggi (cm)</label><input id="h" type="number" min="50" value="165"></div></div>
 <button class="btn" onclick="bmi()">Hitung</button><div style="margin-top:16px"><div class="bmi" id="bv">-</div><b id="bc"></b><p style="color:var(--mut)" id="bt"></p></div></div>
 <div class="card"><h3>🚑 Kontak darurat</h3><div class="li"><div class="sic c4">119</div><div class="t"><b>Gawat darurat medis</b><span>Ambulans dan layanan kesehatan</span></div></div>
 <div class="li"><div class="sic c2">112</div><div class="t"><b>Darurat umum</b><span>Polisi, pemadam, ambulans</span></div></div>
 <div class="li"><div class="sic c1">☎</div><div class="t"><b>{{ clinic.clinic_name }}</b><span>{{ clinic.clinic_phone }} · {{ clinic.clinic_hours }}</span></div></div></div></div>
<div class="grid g3">{% for t in tips %}<div class="card tip"><div class="e">{{ t[0] }}</div><div><b>{{ t[1] }}</b><p style="color:var(--mut)">{{ t[2] }}</p></div></div>{% endfor %}</div>
<script>function bmi(){const w=+document.getElementById('w').value,h=+document.getElementById('h').value/100;if(!w||!h)return;const b=w/(h*h);let c,t;
if(b<18.5){c='Berat badan kurang';t='Tingkatkan asupan gizi seimbang dan konsultasikan dengan ahli gizi.'}else if(b<25){c='Berat badan normal';t='Pertahankan pola makan sehat dan olahraga teratur.'}else if(b<27){c='Berat badan berlebih';t='Atur porsi makan dan tingkatkan aktivitas fisik.'}else{c='Obesitas';t='Sebaiknya konsultasi ke dokter untuk program penurunan berat badan.'}
bv.textContent=b.toFixed(1);bc.textContent=c;bt.textContent=t}bmi()</script>{% endblock %}"""

T["settings.html"] = """{% extends 'app.html' %}{% block title %}Pengaturan{% endblock %}{% block content %}
<div class="ph"><div><h1>⚙️ Pengaturan</h1><p>Kelola profil, keamanan, dan tampilan.</p></div></div>
<div class="grid g2" style="margin-bottom:18px">
 <div class="card"><h3>👤 Profil</h3><form method="post">{{ csrf_field() }}<input type="hidden" name="action" value="profile">
  <div class="fg"><label>Nama lengkap</label><input name="name" required value="{{ user.name }}"></div>
  <div class="row2"><div class="fg"><label>Email</label><input type="email" name="email" required value="{{ user.email }}"></div><div class="fg"><label>No. telepon</label><input name="phone" value="{{ user.phone or '' }}"></div></div>
  <div class="fg"><label>Alamat</label><textarea name="address">{{ user.address or '' }}</textarea></div><p style="color:var(--mut);margin-bottom:12px">Username: <b>{{ user.username }}</b></p><button class="btn">💾 Simpan profil</button></form></div>
 <div class="card"><h3>🔒 Ganti kata sandi</h3><form method="post">{{ csrf_field() }}<input type="hidden" name="action" value="password">
  <div class="fg"><label>Kata sandi lama</label><input type="password" name="old" required></div>
  <div class="fg"><label>Kata sandi baru</label><input type="password" name="new" required minlength="6"></div>
  <div class="fg"><label>Ulangi kata sandi baru</label><input type="password" name="new2" required minlength="6"></div><button class="btn">🔑 Ganti kata sandi</button></form>
  <hr style="border:0;border-top:1px dashed var(--bd);margin:22px 0"><h3>🎨 Tampilan</h3><div class="sw"><button class="btn sec" onclick="setT('light')">☀️ Terang</button><button class="btn sec" onclick="setT('dark')">🌙 Gelap</button></div></div></div>
{% if user.role=='admin' %}<div class="card"><h3>🏥 Informasi klinik</h3><form method="post">{{ csrf_field() }}<input type="hidden" name="action" value="clinic">
 <div class="row2"><div class="fg"><label>Nama klinik</label><input name="clinic_name" value="{{ clinic.clinic_name }}"></div><div class="fg"><label>Telepon</label><input name="clinic_phone" value="{{ clinic.clinic_phone }}"></div></div>
 <div class="row2"><div class="fg"><label>Jam operasional</label><input name="clinic_hours" value="{{ clinic.clinic_hours }}"></div><div class="fg"><label>Alamat</label><input name="clinic_address" value="{{ clinic.clinic_address }}"></div></div>
 <button class="btn">💾 Simpan informasi klinik</button></form></div>{% endif %}
<script>function setT(t){localStorage.setItem('theme',t);document.documentElement.dataset.theme=t}</script>{% endblock %}"""

T["admin_consults.html"] = """{% extends 'app.html' %}{% block title %}Konsultasi{% endblock %}{% block content %}
<div class="ph"><div><h1>🗓️ Kelola konsultasi</h1><p>Konfirmasi janji dan isi catatan dokter.</p></div></div>
<div class="tabs"><a class="{{ '' if f else 'on' }}" href="?">Semua</a>{% for s in status_list %}<a class="{{ 'on' if f==s }}" href="?f={{ s }}">{{ s }}</a>{% endfor %}</div>
<div class="card tbl"><table><tr><th>Pasien</th><th>Dokter</th><th>Jadwal</th><th>Keluhan</th><th>Status & catatan</th></tr>
{% for r in rows %}<tr><td><b>{{ r.pname }}</b></td><td>{{ r.dname }}</td><td>{{ r.date|tgl }}<br><small>{{ r.time }}</small></td><td>{{ r.complaint }}</td>
<td><form class="inl" method="post">{{ csrf_field() }}<input type="hidden" name="id" value="{{ r.id }}"><select name="status" aria-label="Status">{% for s in status_list %}<option {{ 'selected' if s==r.status }}>{{ s }}</option>{% endfor %}</select>
<input name="notes" value="{{ r.notes or '' }}" placeholder="Catatan dokter" aria-label="Catatan"><button class="btn sm">Simpan</button></form></td></tr>
{% else %}<tr><td colspan="5" class="empty">Tidak ada data.</td></tr>{% endfor %}</table></div>{% endblock %}"""

T["admin_checkups.html"] = """{% extends 'app.html' %}{% block title %}Check Up{% endblock %}{% block content %}
<div class="ph"><div><h1>🧪 Kelola check up</h1><p>Perbarui status jadwal check up pasien.</p></div></div>
<div class="card tbl"><table><tr><th>Pasien</th><th>Paket</th><th>Jadwal</th><th>Biaya</th><th>Catatan</th><th>Status</th></tr>
{% for r in rows %}<tr><td><b>{{ r.pname }}</b></td><td>{{ r.package }}</td><td>{{ r.date|tgl }}, {{ r.time }}</td><td>{{ r.price|rp }}</td><td>{{ r.notes or '-' }}</td>
<td><form class="inl" method="post">{{ csrf_field() }}<input type="hidden" name="id" value="{{ r.id }}"><select name="status" aria-label="Status">{% for s in status_list %}<option {{ 'selected' if s==r.status }}>{{ s }}</option>{% endfor %}</select><button class="btn sm">Simpan</button></form></td></tr>
{% else %}<tr><td colspan="6" class="empty">Belum ada jadwal check up.</td></tr>{% endfor %}</table></div>{% endblock %}"""

T["admin_purchases.html"] = """{% extends 'app.html' %}{% block title %}Transaksi Obat{% endblock %}{% block content %}
<div class="ph"><div><h1>🧾 Transaksi obat</h1><p>Total penjualan: <b class="price">{{ total|rp }}</b></p></div></div>
<div class="card tbl"><table><tr><th>Tanggal</th><th>Pasien</th><th>Obat</th><th>Jumlah</th><th>Total</th><th>Bayar</th></tr>
{% for r in rows %}<tr><td>{{ r.date }}</td><td>{{ r.pname }}</td><td><b>{{ r.med_name }}</b></td><td>{{ r.qty }}</td><td>{{ r.total|rp }}</td><td>{{ r.pay }}</td></tr>
{% else %}<tr><td colspan="6" class="empty">Belum ada transaksi.</td></tr>{% endfor %}</table></div>{% endblock %}"""

T["admin_patients.html"] = """{% extends 'app.html' %}{% block title %}Data Pasien{% endblock %}{% block content %}
<div class="ph"><div><h1>🧑‍🤝‍🧑 Data pasien</h1><p>{{ rows|length }} pasien terdaftar</p></div></div>
<div class="card tbl"><table><tr><th>Nama</th><th>Username</th><th>Email</th><th>Telepon</th><th>Bergabung</th><th>Konsultasi</th><th>Pembelian</th><th></th></tr>
{% for r in rows %}<tr><td><b>{{ r.name }}</b></td><td>{{ r.username }}</td><td>{{ r.email }}</td><td>{{ r.phone or '-' }}</td><td>{{ r.created|tgl }}</td><td>{{ r.nc }}</td><td>{{ r.np }}</td>
<td><form method="post" action="{{ url_for('patient_delete', id=r.id) }}" onsubmit="return confirm('Hapus pasien {{ r.name }} beserta seluruh riwayatnya?')">{{ csrf_field() }}<button class="btn red sm">Hapus</button></form></td></tr>
{% else %}<tr><td colspan="8" class="empty">Belum ada pasien.</td></tr>{% endfor %}</table></div>{% endblock %}"""

app.jinja_env.loader = DictLoader(T)

# ------------------------------------------------------------------ MAIN
init_db()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    print(f"\n  Klinik Sehat Sentosa berjalan pada port {port}")
    print("  Buka http://127.0.0.1:5000 dari komputer ini.")
    print("  Untuk akses HP satu Wi-Fi, buka http://IP-KOMPUTER:5000.")
    print("  Admin demo: admin / admin123 | Pasien demo: pasien / pasien123\n")
    app.run(host=host, port=port, debug=False)
