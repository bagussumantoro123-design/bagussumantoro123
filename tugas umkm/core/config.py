"""Konfigurasi global, warna tema, dan fungsi bantu umum Baefee POS."""
import os
import subprocess
import sys

APP_NAME = "Baefee POS"
APP_VERSION = "1.0.0"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
DATA_DIR = os.path.join(BASE_DIR, "data")
RECEIPT_DIR = os.path.join(DATA_DIR, "resi")
BARCODE_DIR = os.path.join(DATA_DIR, "barcode")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
DB_PATH = os.path.join(DATA_DIR, "baefee.db")

for _d in (DATA_DIR, RECEIPT_DIR, BARCODE_DIR, EXPORT_DIR):
    os.makedirs(_d, exist_ok=True)

# ---- Palet warna (warna utama brand: #996633) ----
PRIMARY = "#996633"
PRIMARY_DARK = "#7A5229"
PRIMARY_LIGHT = "#F3E8DC"
SIDEBAR = "#2A1A0D"
SIDEBAR_HOVER = "#3D2815"
BG = "#F7F3EE"
CARD = "#FFFFFF"
TEXT = "#2B1D12"
MUTED = "#8A7968"
LINE = "#E8DED3"
SUCCESS = "#2E7D4F"
DANGER = "#C0392B"
WARNING = "#D98E04"

FONT_FAMILY = "Segoe UI"

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]


def asset(name: str) -> str:
    return os.path.join(ASSETS_DIR, name)


def fmt_num(value) -> str:
    """12500 -> '12.500'"""
    return f"{int(round(value)):,}".replace(",", ".")


def rupiah(value) -> str:
    return "Rp " + fmt_num(value)


def short_rupiah(value) -> str:
    """Format singkat untuk label grafik."""
    value = float(value)
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}jt".replace(".0", "").replace(".", ",")
    if value >= 1_000:
        return f"{value / 1_000:.0f}rb"
    return str(int(value))


def parse_money(text) -> int:
    digits = "".join(c for c in str(text) if c.isdigit())
    return int(digits) if digits else 0


def open_file(path: str) -> None:
    """Buka file dengan aplikasi bawaan sistem."""
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def print_file(path: str) -> None:
    """Kirim file ke printer bawaan (Windows). Platform lain: buka file."""
    if sys.platform.startswith("win"):
        try:
            os.startfile(path, "print")  # type: ignore[attr-defined]
            return
        except OSError:
            pass
    open_file(path)
