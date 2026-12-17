"""Kerangka utama aplikasi: sidebar navigasi, header, dan pengelola halaman."""
from datetime import datetime
from tkinter import messagebox

import customtkinter as ctk

from core.config import BG, BULAN, HARI, MUTED, PRIMARY, SIDEBAR, SIDEBAR_HOVER
from ui.base import AppContext
from ui.pages_manage import BarcodePage, LaporanPage, PengaturanPage, ProdukPage
from ui.pages_sales import DashboardPage, KasirPage, RiwayatPage
from ui.theme import font, label, load_image

# key, judul, ikon, kelas halaman, hanya admin?
NAV = [
    ("dashboard", "Dashboard", "⌂", DashboardPage, False),
    ("kasir", "Kasir", "▣", KasirPage, False),
    ("produk", "Produk", "☰", ProdukPage, True),
    ("barcode", "Barcode", "▥", BarcodePage, True),
    ("riwayat", "Riwayat", "↺", RiwayatPage, False),
    ("laporan", "Laporan", "▤", LaporanPage, True),
    ("pengaturan", "Pengaturan", "⚙", PengaturanPage, False),
]


class MainShell(ctk.CTkFrame):
    def __init__(self, master, db, user, on_logout):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.db, self.user, self.on_logout = db, user, on_logout
        self.ctx = AppContext(db, user, self)
        self.pages, self.buttons, self.current = {}, {}, None
        self._clock_job = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=24, pady=(0, 20))
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(main, fg_color="transparent", height=70)
        header.grid(row=0, column=0, sticky="ew")
        self.title_lbl = label(header, "", 24, "bold")
        self.title_lbl.pack(side="left", pady=18)
        self.clock_lbl = label(header, "", 12, color=MUTED, justify="right")
        self.clock_lbl.pack(side="right")

        self.content = ctk.CTkFrame(main, fg_color="transparent")
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._bind_shortcuts()
        self._tick()
        self.show("dashboard")

    # ---------------------------------------------------------------- sidebar
    def _build_sidebar(self):
        side = ctk.CTkFrame(self, fg_color=SIDEBAR, corner_radius=0, width=244)
        side.grid(row=0, column=0, sticky="ns")
        side.grid_propagate(False)
        self._logo = load_image("logo_white.png", 150)
        ctk.CTkLabel(side, image=self._logo, text="").pack(pady=(26, 22))
        label(side, "MENU UTAMA", 10, "bold", "#9C8872").pack(anchor="w", padx=26, pady=(0, 6))

        for key, title, icon, _cls, admin_only in NAV:
            if admin_only and not self.ctx.is_admin:
                continue
            btn = ctk.CTkButton(
                side, text=f"  {icon}    {title}", anchor="w", height=44, corner_radius=10,
                fg_color="transparent", hover_color=SIDEBAR_HOVER, text_color="#E3D3C0",
                font=font(14, "bold"), command=lambda k=key: self.show(k))
            btn.pack(fill="x", padx=14, pady=2)
            self.buttons[key] = btn

        profile = ctk.CTkFrame(side, fg_color=SIDEBAR_HOVER, corner_radius=12)
        profile.pack(side="bottom", fill="x", padx=14, pady=16)
        initial = self.user["full_name"][:1].upper()
        ctk.CTkLabel(profile, text=initial, width=38, height=38, corner_radius=19, fg_color=PRIMARY,
                     text_color="#FFFFFF", font=font(16, "bold")).pack(side="left", padx=(12, 10), pady=12)
        info = ctk.CTkFrame(profile, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)
        label(info, self.user["full_name"][:18], 12, "bold", "#FFFFFF").pack(anchor="w")
        label(info, self.user["role"].title(), 11, color="#C9B49C").pack(anchor="w")
        ctk.CTkButton(profile, text="Keluar", width=58, height=30, corner_radius=8, fg_color="#5A3C20",
                      hover_color="#7A5229", font=font(11, "bold"), command=self.logout).pack(side="right", padx=10)

    # ------------------------------------------------------------- navigation
    def show(self, key: str):
        if self.current:
            self.pages[self.current].grid_forget()
            self.buttons[self.current].configure(fg_color="transparent", text_color="#E3D3C0")
        if key not in self.pages:
            cls = next(n[3] for n in NAV if n[0] == key)
            self.pages[key] = cls(self.content, self.ctx)
        self.current = key
        self.buttons[key].configure(fg_color=PRIMARY, text_color="#FFFFFF")
        self.title_lbl.configure(text=next(n[1] for n in NAV if n[0] == key))
        page = self.pages[key]
        page.grid(row=0, column=0, sticky="nsew")
        page.on_show()

    # --------------------------------------------------------------- shortcuts
    def _bind_shortcuts(self):
        top = self.winfo_toplevel()
        top.bind("<F2>", self._f2)
        top.bind("<F12>", self._f12)

    def _f2(self, _e=None):
        if "kasir" in self.buttons:
            if self.current != "kasir":
                self.show("kasir")
            self.pages["kasir"].focus_search()

    def _f12(self, _e=None):
        if self.current == "kasir":
            self.pages["kasir"].open_payment()

    # ------------------------------------------------------------------ clock
    def _tick(self):
        now = datetime.now()
        self.clock_lbl.configure(
            text=f"{HARI[now.weekday()]}, {now.day} {BULAN[now.month - 1]} {now.year}\n{now:%H:%M:%S}")
        self._clock_job = self.after(1000, self._tick)

    def logout(self):
        if messagebox.askyesno("Keluar", "Keluar dari aplikasi kasir?"):
            self.shutdown()
            self.on_logout()

    def shutdown(self):
        if self._clock_job:
            self.after_cancel(self._clock_job)
        top = self.winfo_toplevel()
        top.unbind("<F2>")
        top.unbind("<F12>")
