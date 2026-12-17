"""Halaman penjualan: Dashboard, Kasir, dan Riwayat transaksi."""
import math
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox

import customtkinter as ctk

from core.config import (CARD, DANGER, HARI, LINE, MUTED, PRIMARY, PRIMARY_DARK, PRIMARY_LIGHT,
                         SUCCESS, TEXT, WARNING, fmt_num, parse_money, rupiah, short_rupiah)
from core.database import Database
from ui.base import Page
from ui.dialogs import PaymentDialog, ReceiptWindow
from ui.theme import (bind_money, card, danger_button, entry, fill_tree, font, label, make_tree,
                      primary_button, secondary_button, segmented, stat_card)


# =============================================================== DASHBOARD
class DashboardPage(Page):
    def build(self):
        self.grid_columnconfigure(0, weight=3, uniform="d")
        self.grid_columnconfigure(1, weight=2, uniform="d")
        self.grid_rowconfigure(2, weight=3)
        self.grid_rowconfigure(3, weight=2)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        self.greet = label(head, "", 22, "bold")
        self.greet.pack(anchor="w")
        self.date_lbl = label(head, "Ringkasan penjualan hari ini.", 12, color=MUTED)
        self.date_lbl.pack(anchor="w")

        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        self.stat = {}
        for i, (key, title, color) in enumerate([
                ("revenue", "Omzet hari ini", PRIMARY), ("transactions", "Transaksi", "#3B7DD8"),
                ("items", "Item terjual", SUCCESS), ("profit", "Estimasi laba kotor", WARNING)]):
            stats.grid_columnconfigure(i, weight=1, uniform="s")
            frame, value, note = stat_card(stats, title, color)
            frame.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))
            self.stat[key] = (value, note)

        chart_card = card(self)
        chart_card.grid(row=2, column=0, sticky="nsew", padx=(0, 6), pady=(0, 12))
        label(chart_card, "Penjualan 7 hari terakhir", 14, "bold").pack(anchor="w", padx=18, pady=(14, 0))
        self.canvas = tk.Canvas(chart_card, bg=CARD, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        self.canvas.bind("<Configure>", lambda e: self._draw_chart())
        self.chart_data = []

        top_card = card(self)
        top_card.grid(row=2, column=1, sticky="nsew", padx=(6, 0), pady=(0, 12))
        label(top_card, "Menu terlaris (7 hari)", 14, "bold").pack(anchor="w", padx=18, pady=(14, 6))
        self.top_box = ctk.CTkFrame(top_card, fg_color="transparent")
        self.top_box.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        recent_card = card(self)
        recent_card.grid(row=3, column=0, sticky="nsew", padx=(0, 6))
        label(recent_card, "Transaksi terbaru", 14, "bold").pack(anchor="w", padx=18, pady=(14, 6))
        wrap, self.recent_tree = make_tree(recent_card, [
            ("inv", "No. Resi", 150, "w"), ("time", "Waktu", 130, "w"), ("cashier", "Kasir", 130, "w"),
            ("method", "Metode", 80, "center"), ("total", "Total", 110, "e")], height=4)
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        low_card = card(self)
        low_card.grid(row=3, column=1, sticky="nsew", padx=(6, 0))
        label(low_card, "Stok menipis", 14, "bold").pack(anchor="w", padx=18, pady=(14, 6))
        self.low_box = ctk.CTkFrame(low_card, fg_color="transparent")
        self.low_box.pack(fill="both", expand=True, padx=18, pady=(0, 12))

    def on_show(self):
        now = datetime.now()
        part = "pagi" if now.hour < 11 else "siang" if now.hour < 15 else "sore" if now.hour < 18 else "malam"
        first = self.ctx.user["full_name"].split()[0]
        self.greet.configure(text=f"Selamat {part}, {first}")

        today = now.date().isoformat()
        s = self.db.summary(today, today)
        self.stat["revenue"][0].configure(text=rupiah(s["revenue"]))
        self.stat["transactions"][0].configure(text=str(s["transactions"]))
        self.stat["items"][0].configure(text=str(s["items"]))
        self.stat["profit"][0].configure(text=rupiah(s["profit"]))
        avg = s["revenue"] / s["transactions"] if s["transactions"] else 0
        self.stat["revenue"][1].configure(text=f"Rata-rata {rupiah(avg)} / transaksi")
        self.stat["transactions"][1].configure(text="Hari ini")
        self.stat["items"][1].configure(text="Total porsi / pcs")
        self.stat["profit"][1].configure(text="Setelah diskon")

        self.chart_data = self.db.daily_totals(7)
        self._draw_chart()

        for w in self.top_box.winfo_children():
            w.destroy()
        week_start = (now.date() - timedelta(days=6)).isoformat()
        top = self.db.product_report(week_start, today, limit=5)
        if not top:
            label(self.top_box, "Belum ada penjualan.", 12, color=MUTED).pack(anchor="w", pady=8)
        peak = max((t["qty"] for t in top), default=1)
        for i, t in enumerate(top, start=1):
            row = ctk.CTkFrame(self.top_box, fg_color="transparent")
            row.pack(fill="x", pady=4)
            label(row, f"{i}. {t['name']}", 12, "bold").pack(side="left")
            label(row, f"{t['qty']} terjual", 12, color=MUTED).pack(side="right")
            bar = ctk.CTkProgressBar(self.top_box, height=7, progress_color=PRIMARY, fg_color=PRIMARY_LIGHT)
            bar.set(t["qty"] / peak)
            bar.pack(fill="x", pady=(0, 2))

        for w in self.low_box.winfo_children():
            w.destroy()
        lows = self.db.low_stock(limit=5)
        if not lows:
            label(self.low_box, "Semua stok aman.", 12, color=SUCCESS).pack(anchor="w", pady=8)
        for p in lows:
            row = ctk.CTkFrame(self.low_box, fg_color="transparent")
            row.pack(fill="x", pady=3)
            label(row, p["name"], 12).pack(side="left")
            color = DANGER if p["stock"] <= 3 else WARNING
            label(row, f"sisa {p['stock']}", 12, "bold", color).pack(side="right")

        rows = [(s_["invoice_no"], s_["created_at"][5:16].replace("-", "/", 1), s_["cashier"],
                 s_["method"], rupiah(s_["total"])) for s_ in self.db.recent_sales(6)]
        fill_tree(self.recent_tree, rows)

    def _draw_chart(self):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 80 or h < 80 or not self.chart_data:
            return
        pl, pr, pt, pb = 56, 16, 22, 30
        maxv = max(v for _, v in self.chart_data) or 1000
        magnitude = 10 ** max(int(math.log10(maxv)) - 1, 0)
        nice = math.ceil(maxv / magnitude / 4) * magnitude * 4 or 4
        area_h = h - pt - pb
        for i in range(5):
            y = pt + area_h * i / 4
            c.create_line(pl, y, w - pr, y, fill="#EFE7DD")
            c.create_text(pl - 8, y, text=short_rupiah(nice * (4 - i) / 4), anchor="e",
                          fill=MUTED, font=("Segoe UI", 9))
        n = len(self.chart_data)
        slot = (w - pl - pr) / n
        bw = min(48, slot * 0.5)
        for i, (d, v) in enumerate(self.chart_data):
            x0 = pl + slot * i + (slot - bw) / 2
            y1 = h - pb
            y0 = y1 - area_h * v / nice
            is_today = i == n - 1
            if v > 0:
                c.create_rectangle(x0, y0, x0 + bw, y1, fill=PRIMARY if is_today else "#C9A27A", width=0)
                c.create_text(x0 + bw / 2, y0 - 9, text=short_rupiah(v), fill=TEXT, font=("Segoe UI", 9, "bold"))
            else:
                c.create_line(x0, y1 - 1, x0 + bw, y1 - 1, fill="#E3D6C7", width=2)
            c.create_text(x0 + bw / 2, h - pb + 14, text=HARI[d.weekday()][:3], fill=PRIMARY_DARK if is_today else MUTED,
                          font=("Segoe UI", 9, "bold" if is_today else "normal"))


# ===================================================================== KASIR
class KasirPage(Page):
    COLS = 3

    def build(self):
        self.cart = {}  # product_id -> dict item
        self.tax_percent = 0.0
        self._debounce = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0, minsize=430)
        self.grid_rowconfigure(0, weight=1)

        # ---- kiri: pencarian + katalog
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)

        bar = card(left)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.search = entry(bar, "Scan barcode atau cari menu, lalu tekan Enter   (F2)", height=46)
        self.search.pack(fill="x", padx=14, pady=(14, 8))
        self.search.bind("<Return>", self._on_enter)
        self.search.bind("<KeyRelease>", self._on_key)
        self.seg = segmented(bar, ["Semua"], command=lambda v: self.refresh_products())
        self.seg.pack(fill="x", padx=14, pady=(0, 6))
        self.status = label(bar, "Siap memindai barcode.", 12, color=MUTED)
        self.status.pack(anchor="w", padx=16, pady=(0, 12))

        self.grid_frame = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.grid_frame.grid(row=1, column=0, sticky="nsew")
        for c in range(self.COLS):
            self.grid_frame.grid_columnconfigure(c, weight=1, uniform="prod")

        # ---- kanan: keranjang
        right = card(self, width=430)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(right, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 6))
        label(top, "Pesanan", 18, "bold").pack(side="left")
        self.count_lbl = label(top, "0 item", 12, color=MUTED)
        self.count_lbl.pack(side="right")

        wrap, self.tree = make_tree(right, [
            ("name", "Menu", 150, "w"), ("qty", "Qty", 40, "center"),
            ("price", "Harga", 80, "e"), ("sub", "Subtotal", 90, "e")], height=8)
        wrap.grid(row=1, column=0, sticky="nsew", padx=14)

        ctrl = ctk.CTkFrame(right, fg_color="transparent")
        ctrl.grid(row=2, column=0, sticky="ew", padx=14, pady=8)
        for i in range(4):
            ctrl.grid_columnconfigure(i, weight=1)
        secondary_button(ctrl, "−", lambda: self._change_qty(-1), height=34).grid(row=0, column=0, padx=3, sticky="ew")
        secondary_button(ctrl, "+", lambda: self._change_qty(1), height=34).grid(row=0, column=1, padx=3, sticky="ew")
        danger_button(ctrl, "Hapus", self._remove_selected, height=34).grid(row=0, column=2, padx=3, sticky="ew")
        danger_button(ctrl, "Kosongkan", self.clear_cart, height=34).grid(row=0, column=3, padx=3, sticky="ew")

        totals = ctk.CTkFrame(right, fg_color=PRIMARY_LIGHT, corner_radius=12)
        totals.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 10))
        totals.grid_columnconfigure(1, weight=1)
        label(totals, "Subtotal", 12, color=MUTED).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 0))
        self.sub_lbl = label(totals, "Rp 0", 12, "bold")
        self.sub_lbl.grid(row=0, column=1, sticky="e", padx=14, pady=(10, 0))
        label(totals, "Diskon (Rp)", 12, color=MUTED).grid(row=1, column=0, sticky="w", padx=14, pady=6)
        self.disc_entry = entry(totals, "0", height=30, width=120, justify="right")
        self.disc_entry.grid(row=1, column=1, sticky="e", padx=14, pady=6)
        bind_money(self.disc_entry, self._update_totals)
        self.tax_title = label(totals, "Pajak", 12, color=MUTED)
        self.tax_title.grid(row=2, column=0, sticky="w", padx=14)
        self.tax_lbl = label(totals, "Rp 0", 12, "bold")
        self.tax_lbl.grid(row=2, column=1, sticky="e", padx=14)
        label(totals, "TOTAL", 14, "bold").grid(row=3, column=0, sticky="w", padx=14, pady=(8, 10))
        self.total_lbl = label(totals, "Rp 0", 24, "bold", PRIMARY_DARK)
        self.total_lbl.grid(row=3, column=1, sticky="e", padx=14, pady=(8, 10))

        primary_button(right, "BAYAR   (F12)", self.open_payment, height=54,
                       font=font(16, "bold")).grid(row=4, column=0, sticky="ew", padx=14, pady=(0, 16))

    # ---------------------------------------------------------------- lifecycle
    def on_show(self):
        self.tax_percent = float(self.ctx.settings.get("tax_percent", 0) or 0)
        pct = f"{self.tax_percent:g}"
        self.tax_title.configure(text=f"Pajak ({pct}%)")
        cats = ["Semua"] + self.db.categories()
        current = self.seg.get() or "Semua"
        self.seg.configure(values=cats)
        self.seg.set(current if current in cats else "Semua")
        self.refresh_products()
        self._update_totals()
        self.focus_search()

    def focus_search(self):
        self.search.focus_set()
        self.search.select_range(0, "end")

    # ------------------------------------------------------------------ katalog
    def _on_key(self, event):
        if event.keysym in ("Return", "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return
        if self._debounce:
            self.after_cancel(self._debounce)
        self._debounce = self.after(180, self.refresh_products)

    def refresh_products(self):
        self._debounce = None
        for w in self.grid_frame.winfo_children():
            w.destroy()
        products = self.db.list_products(self.search.get().strip(), self.seg.get())
        if not products:
            label(self.grid_frame, "Menu tidak ditemukan.", 13, color=MUTED).grid(row=0, column=0, pady=30, columnspan=self.COLS)
        for i, p in enumerate(products):
            out = p["stock"] <= 0
            low = 0 < p["stock"] <= int(self.ctx.settings.get("low_stock", 10))
            note = "Habis" if out else f"Stok {p['stock']}"
            btn = ctk.CTkButton(
                self.grid_frame, text=f"{p['name']}\n{rupiah(p['price'])}\n{note}", height=92,
                corner_radius=12, fg_color="#FFFFFF", hover_color=PRIMARY_LIGHT, text_color=TEXT,
                text_color_disabled="#B9AC9E", border_width=1, border_color=DANGER if low else LINE,
                font=font(12, "bold"), state="disabled" if out else "normal",
                command=lambda prod=p: self.add_to_cart(prod))
            btn.grid(row=i // self.COLS, column=i % self.COLS, padx=5, pady=5, sticky="ew")

    def _on_enter(self, _event=None):
        text = self.search.get().strip()
        if not text:
            return
        product = self.db.get_by_barcode(text)
        if product:
            self.add_to_cart(product)
            self.search.delete(0, "end")
            self.refresh_products()
            return
        matches = self.db.list_products(text, self.seg.get())
        if len(matches) == 1:
            self.add_to_cart(matches[0])
            self.search.delete(0, "end")
            self.refresh_products()
        else:
            self.refresh_products()
            self._status(f"{len(matches)} menu cocok." if matches else "Barcode / menu tidak ditemukan.",
                         MUTED if matches else DANGER)

    def _status(self, text, color=MUTED):
        self.status.configure(text=text, text_color=color)

    # ---------------------------------------------------------------- keranjang
    def add_to_cart(self, product: dict):
        cur = self.cart.get(product["id"])
        qty = (cur["qty"] if cur else 0) + 1
        if qty > product["stock"]:
            messagebox.showwarning("Stok terbatas", f"Stok {product['name']} hanya {product['stock']}.")
            return
        self.cart[product["id"]] = {
            "id": product["id"], "name": product["name"], "price": product["price"],
            "cost": product["cost"], "barcode": product["barcode"], "stock": product["stock"], "qty": qty}
        self._status(f"✓ {product['name']} ditambahkan", SUCCESS)
        self.refresh_cart(select=product["id"])

    def _selected_id(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _change_qty(self, delta: int):
        pid = self._selected_id()
        if pid is None or pid not in self.cart:
            return
        item = self.cart[pid]
        new = item["qty"] + delta
        if new <= 0:
            del self.cart[pid]
        elif new > item["stock"]:
            messagebox.showwarning("Stok terbatas", f"Stok {item['name']} hanya {item['stock']}.")
            return
        else:
            item["qty"] = new
        self.refresh_cart(select=pid if pid in self.cart else None)

    def _remove_selected(self):
        pid = self._selected_id()
        if pid in self.cart:
            del self.cart[pid]
            self.refresh_cart()

    def clear_cart(self):
        if self.cart and not messagebox.askyesno("Kosongkan pesanan", "Hapus semua item dari pesanan?"):
            return
        self.cart.clear()
        self.disc_entry.delete(0, "end")
        self.refresh_cart()

    def refresh_cart(self, select=None):
        rows, iids = [], []
        for it in self.cart.values():
            rows.append((it["name"], it["qty"], fmt_num(it["price"]), fmt_num(it["price"] * it["qty"])))
            iids.append(it["id"])
        fill_tree(self.tree, rows, iids)
        if select is not None and str(select) in self.tree.get_children():
            self.tree.selection_set(str(select))
            self.tree.see(str(select))
        self.count_lbl.configure(text=f"{sum(i['qty'] for i in self.cart.values())} item")
        self._update_totals()

    def _totals(self):
        return Database.calc_totals(list(self.cart.values()), parse_money(self.disc_entry.get()),
                                    self.tax_percent)

    def _update_totals(self):
        t = self._totals()
        self.sub_lbl.configure(text=rupiah(t["subtotal"]))
        self.tax_lbl.configure(text=rupiah(t["tax"]))
        self.total_lbl.configure(text=rupiah(t["total"]))

    # ---------------------------------------------------------------- pembayaran
    def open_payment(self):
        if not self.cart:
            messagebox.showinfo("Pesanan kosong", "Tambahkan menu terlebih dahulu.")
            return
        PaymentDialog(self, self._totals()["total"], self._finish_payment)

    def _finish_payment(self, method: str, paid: int):
        try:
            sale = self.db.create_sale(
                self.ctx.user["full_name"], list(self.cart.values()),
                parse_money(self.disc_entry.get()), self.tax_percent, paid, method)
        except ValueError as exc:
            messagebox.showerror("Transaksi gagal", str(exc))
            return
        self.cart.clear()
        self.disc_entry.delete(0, "end")
        self.refresh_cart()
        self.refresh_products()
        self._status(f"Transaksi {sale['invoice_no']} berhasil.", SUCCESS)
        ReceiptWindow(self, sale, self.ctx.settings)


# =================================================================== RIWAYAT
class RiwayatPage(Page):
    def build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = card(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=14)
        label(inner, "Dari", 12, color=MUTED).pack(side="left")
        self.start = entry(inner, "YYYY-MM-DD", width=120, height=36)
        self.start.pack(side="left", padx=(6, 12))
        label(inner, "Sampai", 12, color=MUTED).pack(side="left")
        self.end = entry(inner, "YYYY-MM-DD", width=120, height=36)
        self.end.pack(side="left", padx=(6, 12))
        self.q = entry(inner, "Cari no. resi / kasir", width=210, height=36)
        self.q.pack(side="left", padx=(0, 12))
        self.q.bind("<Return>", lambda e: self.load())
        primary_button(inner, "Terapkan", self.load, height=36, width=100).pack(side="left")
        secondary_button(inner, "Cetak Ulang Resi", self.show_receipt, height=36).pack(side="right")

        table = card(self)
        table.grid(row=1, column=0, sticky="nsew")
        wrap, self.tree = make_tree(table, [
            ("inv", "No. Resi", 160, "w"), ("time", "Waktu", 150, "w"), ("cashier", "Kasir", 140, "w"),
            ("method", "Metode", 90, "center"), ("sub", "Subtotal", 110, "e"), ("disc", "Diskon", 90, "e"),
            ("total", "Total", 120, "e"), ("paid", "Dibayar", 120, "e")])
        wrap.pack(fill="both", expand=True, padx=14, pady=14)
        self.tree.bind("<Double-1>", lambda e: self.show_receipt())
        self.foot = label(self, "", 13, "bold", PRIMARY_DARK)
        self.foot.grid(row=2, column=0, sticky="e", pady=(10, 0))

    def on_show(self):
        today = datetime.now().date().isoformat()
        for e, v in ((self.start, today), (self.end, today)):
            e.delete(0, "end")
            e.insert(0, v)
        self.load()

    def load(self):
        try:
            s = datetime.strptime(self.start.get().strip(), "%Y-%m-%d").date().isoformat()
            e = datetime.strptime(self.end.get().strip(), "%Y-%m-%d").date().isoformat()
        except ValueError:
            messagebox.showwarning("Format tanggal", "Gunakan format YYYY-MM-DD, contoh 2026-12-08.")
            return
        sales = self.db.list_sales(s, e, self.q.get().strip())
        rows = [(x["invoice_no"], x["created_at"], x["cashier"], x["method"], rupiah(x["subtotal"]),
                 rupiah(x["discount"]), rupiah(x["total"]), rupiah(x["paid"])) for x in sales]
        fill_tree(self.tree, rows, [x["id"] for x in sales])
        self.foot.configure(text=f"{len(sales)} transaksi   •   Total {rupiah(sum(x['total'] for x in sales))}")

    def show_receipt(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Pilih transaksi", "Pilih satu transaksi pada tabel terlebih dahulu.")
            return
        sale = self.db.get_sale(int(sel[0]))
        if sale:
            ReceiptWindow(self, sale, self.ctx.settings)
