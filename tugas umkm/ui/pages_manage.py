"""Halaman manajemen: Produk, Barcode, Laporan, dan Pengaturan."""
import csv
import os
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.barcodes import BarcodeService
from core.config import (BARCODE_DIR, EXPORT_DIR, LINE, MUTED, PRIMARY, PRIMARY_DARK, SUCCESS,
                         TEXT, WARNING, DANGER, fmt_num, open_file, parse_money, rupiah)
from ui.base import Page
from ui.theme import (bind_money, card, danger_button, entry, fill_tree, font, label, make_tree,
                      primary_button, secondary_button, segmented, set_entry, stat_card)


def _field(parent, title, placeholder="", **kw):
    label(parent, title, 12, "bold").pack(anchor="w", pady=(8, 2))
    e = entry(parent, placeholder, height=38, **kw)
    e.pack(fill="x")
    return e


# =================================================================== PRODUK
class ProdukPage(Page):
    def build(self):
        self.editing_id = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0, minsize=360)
        self.grid_rowconfigure(0, weight=1)

        left = card(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.search = entry(left, "Cari nama produk atau barcode...", height=40)
        self.search.pack(fill="x", padx=14, pady=(14, 8))
        self.search.bind("<KeyRelease>", lambda e: self.load())
        wrap, self.tree = make_tree(left, [
            ("barcode", "Barcode", 120, "w"), ("name", "Nama Produk", 190, "w"), ("cat", "Kategori", 90, "w"),
            ("price", "Harga", 85, "e"), ("cost", "Modal", 85, "e"), ("stock", "Stok", 55, "center")])
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        right = card(self, width=360)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        form = ctk.CTkScrollableFrame(right, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=8, pady=8)
        self.form_title = label(form, "Tambah Produk", 18, "bold")
        self.form_title.pack(anchor="w", padx=8, pady=(8, 0))
        inner = ctk.CTkFrame(form, fg_color="transparent")
        inner.pack(fill="x", padx=8)

        label(inner, "Barcode", 12, "bold").pack(anchor="w", pady=(10, 3))
        row = ctk.CTkFrame(inner, fg_color="transparent")
        row.pack(fill="x")
        self.f_barcode = entry(row, "Scan / ketik / buat otomatis")
        self.f_barcode.pack(side="left", fill="x", expand=True)
        secondary_button(row, "Acak", self._random_barcode, width=64).pack(side="left", padx=(6, 0))
        self.f_name = _field(inner, "Nama produk", "contoh: Es Kopi Susu")
        label(inner, "Kategori", 12, "bold").pack(anchor="w", pady=(10, 3))
        self.f_cat = ctk.CTkComboBox(inner, values=["Kopi"], height=40, corner_radius=10, border_color=LINE,
                                     button_color=PRIMARY, button_hover_color=PRIMARY_DARK,
                                     fg_color="#FFFFFF", text_color=TEXT, font=font(13), dropdown_font=font(13))
        self.f_cat.pack(fill="x")
        self.f_price = _field(inner, "Harga jual (Rp)", "0")
        self.f_cost = _field(inner, "Harga modal (Rp)", "0")
        self.f_stock = _field(inner, "Stok", "0")
        bind_money(self.f_price)
        bind_money(self.f_cost)
        bind_money(self.f_stock)

        self.msg = label(inner, "", 12, color=DANGER, wraplength=300, justify="left")
        self.msg.pack(anchor="w", pady=(6, 0))
        primary_button(inner, "Simpan Produk", self.save, height=42).pack(fill="x", pady=(4, 5))
        secondary_button(inner, "Produk Baru / Kosongkan Form", self.reset_form, height=38).pack(fill="x", pady=2)
        danger_button(inner, "Hapus Produk", self.delete, height=38).pack(fill="x", pady=2)

    def on_show(self):
        self.reset_form()
        self.load()

    def load(self):
        self.products = self.db.list_products(self.search.get().strip())
        rows = [(p["barcode"], p["name"], p["category"], fmt_num(p["price"]), fmt_num(p["cost"]), p["stock"])
                for p in self.products]
        fill_tree(self.tree, rows, [p["id"] for p in self.products])
        self.f_cat.configure(values=self.db.categories() or ["Umum"])

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        p = self.db.get_product(int(sel[0]))
        if not p:
            return
        self.editing_id = p["id"]
        self.form_title.configure(text="Ubah Produk")
        set_entry(self.f_barcode, p["barcode"])
        set_entry(self.f_name, p["name"])
        self.f_cat.set(p["category"])
        set_entry(self.f_price, fmt_num(p["price"]))
        set_entry(self.f_cost, fmt_num(p["cost"]))
        set_entry(self.f_stock, p["stock"])
        self.msg.configure(text="")

    def _random_barcode(self):
        set_entry(self.f_barcode, self.db.generate_barcode())

    def reset_form(self):
        self.editing_id = None
        self.form_title.configure(text="Tambah Produk")
        for e in (self.f_barcode, self.f_name, self.f_price, self.f_cost, self.f_stock):
            e.delete(0, "end")
        cats = self.db.categories()
        self.f_cat.set(cats[0] if cats else "Umum")
        self.msg.configure(text="")
        if self.tree.selection():
            self.tree.selection_remove(*self.tree.selection())

    def save(self):
        name = self.f_name.get().strip()
        price, cost, stock = (parse_money(e.get()) for e in (self.f_price, self.f_cost, self.f_stock))
        if not name:
            return self._err("Nama produk wajib diisi.")
        if price <= 0:
            return self._err("Harga jual harus lebih dari 0.")
        barcode = self.f_barcode.get().strip() or self.db.generate_barcode()
        try:
            if self.editing_id:
                self.db.update_product(self.editing_id, barcode, name, self.f_cat.get(), price, cost, stock)
            else:
                self.db.add_product(barcode, name, self.f_cat.get(), price, cost, stock)
        except ValueError as exc:
            return self._err(str(exc))
        done = "diperbarui" if self.editing_id else "ditambahkan"
        self.load()
        self.reset_form()
        self.msg.configure(text=f"✓ Produk '{name}' berhasil {done}.", text_color=SUCCESS)

    def delete(self):
        if not self.editing_id:
            return self._err("Pilih produk pada tabel terlebih dahulu.")
        if messagebox.askyesno("Hapus produk", f"Hapus produk '{self.f_name.get()}'?\nRiwayat transaksi tetap tersimpan."):
            self.db.delete_product(self.editing_id)
            self.load()
            self.reset_form()

    def _err(self, text):
        self.msg.configure(text=text, text_color=DANGER)


# ================================================================== BARCODE
class BarcodePage(Page):
    def build(self):
        self._img = None
        self.current = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0, minsize=400)
        self.grid_rowconfigure(0, weight=1)

        left = card(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.search = entry(left, "Cari produk...", height=40)
        self.search.pack(fill="x", padx=14, pady=(14, 8))
        self.search.bind("<KeyRelease>", lambda e: self.load())
        wrap, self.tree = make_tree(left, [
            ("barcode", "Barcode", 130, "w"), ("name", "Nama Produk", 220, "w"),
            ("cat", "Kategori", 100, "w"), ("price", "Harga", 90, "e")])
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        right = card(self, width=400)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        label(right, "Pratinjau Barcode", 18, "bold").pack(anchor="w", padx=22, pady=(20, 0))
        label(right, "Format Code128 — dapat dibaca scanner standar.", 12, color=MUTED).pack(anchor="w", padx=22)

        stage = ctk.CTkFrame(right, fg_color="#FFFFFF", border_width=1, border_color=LINE, corner_radius=12,
                             height=200)
        stage.pack(fill="x", padx=22, pady=14)
        stage.pack_propagate(False)
        self.img_label = ctk.CTkLabel(stage, text="Pilih produk di sebelah kiri", font=font(12), text_color=MUTED)
        self.img_label.pack(expand=True)
        self.name_lbl = label(right, "", 15, "bold")
        self.name_lbl.pack(anchor="w", padx=22)
        self.price_lbl = label(right, "", 12, color=MUTED)
        self.price_lbl.pack(anchor="w", padx=22)

        row = ctk.CTkFrame(right, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(14, 0))
        label(row, "Jumlah salinan label", 12, "bold").pack(side="left")
        self.copies = entry(row, "1", width=70, height=34, justify="center")
        self.copies.insert(0, "1")
        self.copies.pack(side="right")

        primary_button(right, "Cetak Label Produk Ini (PDF)", self.print_selected, height=44).pack(
            fill="x", padx=22, pady=(12, 6))
        secondary_button(right, "Simpan Gambar Barcode (PNG)", self.save_png, height=40).pack(fill="x", padx=22, pady=3)
        secondary_button(right, "Cetak Semua Label Produk (PDF)", self.print_all, height=40).pack(
            fill="x", padx=22, pady=3)

        label(right, "Uji pembacaan scanner", 12, "bold").pack(anchor="w", padx=22, pady=(18, 3))
        self.test_entry = entry(right, "Scan barcode di sini lalu Enter", height=38)
        self.test_entry.pack(fill="x", padx=22)
        self.test_entry.bind("<Return>", self._test_scan)
        self.test_result = label(right, "", 12, color=MUTED, wraplength=350, justify="left")
        self.test_result.pack(anchor="w", padx=22, pady=6)

    def on_show(self):
        self.load()

    def load(self):
        self.products = self.db.list_products(self.search.get().strip())
        fill_tree(self.tree, [(p["barcode"], p["name"], p["category"], fmt_num(p["price"])) for p in self.products],
                  [p["id"] for p in self.products])

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        self.current = self.db.get_product(int(sel[0]))
        p = self.current
        pil = BarcodeService.render(p["barcode"])
        width = 330
        height = int(pil.height * width / pil.width)
        self._img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(width, height))
        self.img_label.configure(image=self._img, text="")
        self.name_lbl.configure(text=p["name"])
        self.price_lbl.configure(text=f"{rupiah(p['price'])}  •  {p['category']}")

    def _need_selection(self) -> bool:
        if not self.current:
            messagebox.showinfo("Pilih produk", "Pilih produk pada tabel terlebih dahulu.")
            return False
        return True

    def _copies(self) -> int:
        return max(1, min(parse_money(self.copies.get()) or 1, 300))

    def save_png(self):
        if not self._need_selection():
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".png", filetypes=[("PNG", "*.png")], initialdir=BARCODE_DIR,
            initialfile=f"barcode_{self.current['name'].replace(' ', '_')}.png")
        if path:
            BarcodeService.save_png(self.current["barcode"], path)
            messagebox.showinfo("Tersimpan", f"Barcode disimpan di:\n{path}")

    def print_selected(self):
        if not self._need_selection():
            return
        p = self.current
        path = os.path.join(BARCODE_DIR, f"label_{p['barcode']}.pdf")
        BarcodeService.label_pdf([p], path, self._copies())
        open_file(path)

    def print_all(self):
        products = self.db.list_products()
        if not products:
            return
        path = os.path.join(BARCODE_DIR, "label_semua_produk.pdf")
        BarcodeService.label_pdf(products, path, self._copies())
        open_file(path)

    def _test_scan(self, _event=None):
        code = self.test_entry.get().strip()
        p = self.db.get_by_barcode(code) if code else None
        if p:
            self.test_result.configure(text=f"✓ {p['name']} — {rupiah(p['price'])} (stok {p['stock']})",
                                       text_color=SUCCESS)
        else:
            self.test_result.configure(text="Barcode tidak terdaftar.", text_color=DANGER)
        self.test_entry.delete(0, "end")


# ================================================================== LAPORAN
class LaporanPage(Page):
    PRESETS = ["Hari ini", "7 Hari", "Bulan ini", "Kustom"]

    def build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        bar = card(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=14)
        self.preset = segmented(inner, self.PRESETS, command=self._on_preset)
        self.preset.pack(side="left")
        self.start = entry(inner, "YYYY-MM-DD", width=118, height=36)
        self.start.pack(side="left", padx=(16, 6))
        label(inner, "s/d", 12, color=MUTED).pack(side="left")
        self.end = entry(inner, "YYYY-MM-DD", width=118, height=36)
        self.end.pack(side="left", padx=6)
        primary_button(inner, "Terapkan", self.load, height=36, width=96).pack(side="left", padx=6)
        secondary_button(inner, "Ekspor Transaksi", lambda: self.export("sales"), height=36).pack(side="right")
        secondary_button(inner, "Ekspor Menu", lambda: self.export("menu"), height=36).pack(side="right", padx=8)

        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.stat = {}
        for i, (key, title, color) in enumerate([("revenue", "Total omzet", PRIMARY), ("transactions", "Transaksi", "#3B7DD8"),
                                                 ("items", "Item terjual", SUCCESS), ("profit", "Estimasi laba kotor", WARNING)]):
            stats.grid_columnconfigure(i, weight=1, uniform="ls")
            frame, value, _ = stat_card(stats, title, color)
            frame.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))
            self.stat[key] = value

        table = card(self)
        table.grid(row=2, column=0, sticky="nsew")
        label(table, "Penjualan per menu", 14, "bold").pack(anchor="w", padx=18, pady=(14, 6))
        wrap, self.tree = make_tree(table, [
            ("no", "#", 40, "center"), ("name", "Menu", 300, "w"), ("qty", "Terjual", 90, "center"),
            ("revenue", "Omzet", 140, "e"), ("profit", "Laba Kotor", 140, "e")])
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    def on_show(self):
        self.preset.set("Hari ini")
        self._on_preset("Hari ini")

    def _on_preset(self, value):
        today = datetime.now().date()
        if value == "Hari ini":
            s = e = today
        elif value == "7 Hari":
            s, e = today - timedelta(days=6), today
        elif value == "Bulan ini":
            s, e = today.replace(day=1), today
        else:
            return
        set_entry(self.start, s.isoformat())
        set_entry(self.end, e.isoformat())
        self.load()

    def _range(self):
        try:
            s = datetime.strptime(self.start.get().strip(), "%Y-%m-%d").date().isoformat()
            e = datetime.strptime(self.end.get().strip(), "%Y-%m-%d").date().isoformat()
        except ValueError:
            messagebox.showwarning("Format tanggal", "Gunakan format YYYY-MM-DD, contoh 2026-12-08.")
            return None
        if s > e:
            messagebox.showwarning("Rentang tanggal", "Tanggal awal tidak boleh melewati tanggal akhir.")
            return None
        return s, e

    def load(self):
        rng = self._range()
        if not rng:
            return
        s, e = rng
        summ = self.db.summary(s, e)
        self.stat["revenue"].configure(text=rupiah(summ["revenue"]))
        self.stat["transactions"].configure(text=str(summ["transactions"]))
        self.stat["items"].configure(text=str(summ["items"]))
        self.stat["profit"].configure(text=rupiah(summ["profit"]))
        report = self.db.product_report(s, e)
        fill_tree(self.tree, [(i, r["name"], r["qty"], rupiah(r["revenue"]), rupiah(r["profit"]))
                              for i, r in enumerate(report, start=1)])

    def export(self, kind: str):
        rng = self._range()
        if not rng:
            return
        s, e = rng
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV (Excel)", "*.csv")], initialdir=EXPORT_DIR,
            initialfile=f"laporan_{kind}_{s}_sd_{e}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            if kind == "menu":
                w.writerow(["Menu", "Terjual", "Omzet", "Laba Kotor"])
                for r in self.db.product_report(s, e):
                    w.writerow([r["name"], r["qty"], r["revenue"], r["profit"]])
            else:
                w.writerow(["No. Resi", "Waktu", "Kasir", "Metode", "Subtotal", "Diskon", "Pajak", "Total", "Dibayar"])
                for x in self.db.list_sales(s, e):
                    w.writerow([x["invoice_no"], x["created_at"], x["cashier"], x["method"], x["subtotal"],
                                x["discount"], x["tax"], x["total"], x["paid"]])
        if messagebox.askyesno("Ekspor selesai", "File berhasil dibuat. Buka sekarang?"):
            open_file(path)


# ================================================================ PENGATURAN
class PengaturanPage(Page):
    def build(self):
        admin = self.ctx.is_admin
        self.grid_columnconfigure(0, weight=1, uniform="set")
        self.grid_columnconfigure(1, weight=1, uniform="set")
        self.grid_rowconfigure(0, weight=1)
        col = 0
        if admin:
            self._build_store(col)
            col = 1
        self._build_account(col, span=1 if admin else 2)

    def _build_store(self, col):
        c = card(self)
        c.grid(row=0, column=col, sticky="nsew", padx=(0, 7), pady=(0, 0))
        label(c, "Profil Toko & Resi", 18, "bold").pack(anchor="w", padx=22, pady=(20, 0))
        label(c, "Informasi ini tampil pada resi dan dasbor.", 12, color=MUTED).pack(anchor="w", padx=22)
        box = ctk.CTkFrame(c, fg_color="transparent")
        box.pack(fill="x", padx=22)
        self.s = {
            "store_name": _field(box, "Nama toko"), "tagline": _field(box, "Tagline / jenis usaha"),
            "address": _field(box, "Alamat"), "phone": _field(box, "No. telepon"),
            "tax_percent": _field(box, "Pajak / PB1 (%)", "0"),
            "low_stock": _field(box, "Batas stok menipis"), "footer": _field(box, "Pesan kaki resi"),
        }
        self.s_msg = label(c, "", 12, color=SUCCESS)
        self.s_msg.pack(anchor="w", padx=22, pady=(10, 0))
        primary_button(c, "Simpan Pengaturan", self.save_store, height=44).pack(fill="x", padx=22, pady=(6, 20))

    def _build_account(self, col, span):
        wrapper = ctk.CTkFrame(self, fg_color="transparent")
        wrapper.grid(row=0, column=col, columnspan=span, sticky="nsew", padx=(7, 0) if col else 0)
        wrapper.grid_columnconfigure(0, weight=1)
        wrapper.grid_rowconfigure(1, weight=1)

        c = card(wrapper)
        c.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        label(c, "Akun Saya", 18, "bold").pack(anchor="w", padx=22, pady=(20, 0))
        label(c, f"{self.ctx.user['full_name']}  •  @{self.ctx.user['username']}  •  "
                 f"{self.ctx.user['role'].title()}", 12, color=MUTED).pack(anchor="w", padx=22)
        box = ctk.CTkFrame(c, fg_color="transparent")
        box.pack(fill="x", padx=22)
        self.pw_old = _field(box, "Kata sandi lama", show="•")
        self.pw_new = _field(box, "Kata sandi baru (min. 6 karakter)", show="•")
        self.pw_msg = label(c, "", 12, color=DANGER)
        self.pw_msg.pack(anchor="w", padx=22, pady=(8, 0))
        primary_button(c, "Ubah Kata Sandi", self.change_password, height=42).pack(fill="x", padx=22, pady=(6, 20))

        if self.ctx.is_admin:
            u = card(wrapper)
            u.grid(row=1, column=0, sticky="nsew")
            label(u, "Pengguna Aplikasi", 18, "bold").pack(anchor="w", padx=22, pady=(18, 6))
            tw, self.user_tree = make_tree(u, [("user", "Username", 110, "w"), ("name", "Nama", 150, "w"),
                                               ("role", "Peran", 70, "center")], height=5)
            tw.pack(fill="both", expand=True, padx=16)
            row = ctk.CTkFrame(u, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=14)
            row.grid_columnconfigure((0, 1), weight=1)
            secondary_button(row, "Ubah Peran", self.toggle_role, height=38).grid(row=0, column=0, padx=3, sticky="ew")
            danger_button(row, "Hapus Pengguna", self.delete_user, height=38).grid(row=0, column=1, padx=3, sticky="ew")

    def on_show(self):
        if self.ctx.is_admin:
            st = self.ctx.settings
            for k, e in self.s.items():
                set_entry(e, st.get(k, ""))
            self.s_msg.configure(text="")
            self._load_users()

    def _load_users(self):
        self.users = self.db.list_users()
        fill_tree(self.user_tree, [(u["username"], u["full_name"], u["role"].title()) for u in self.users],
                  [u["id"] for u in self.users])

    def save_store(self):
        try:
            tax = float(self.s["tax_percent"].get().replace(",", ".") or 0)
            low = int(self.s["low_stock"].get() or 10)
            if not 0 <= tax <= 100 or low < 0:
                raise ValueError
        except ValueError:
            self.s_msg.configure(text="Pajak harus 0–100 dan batas stok berupa angka.", text_color=DANGER)
            return
        values = {k: e.get().strip() for k, e in self.s.items()}
        values["tax_percent"], values["low_stock"] = tax, low
        self.db.save_settings(values)
        self.s_msg.configure(text="✓ Pengaturan tersimpan.", text_color=SUCCESS)

    def change_password(self):
        old, new = self.pw_old.get(), self.pw_new.get()
        if len(new) < 6:
            return self.pw_msg.configure(text="Kata sandi baru minimal 6 karakter.", text_color=DANGER)
        if not self.db.change_password(self.ctx.user["id"], old, new):
            return self.pw_msg.configure(text="Kata sandi lama tidak sesuai.", text_color=DANGER)
        self.pw_old.delete(0, "end")
        self.pw_new.delete(0, "end")
        self.pw_msg.configure(text="✓ Kata sandi berhasil diubah.", text_color=SUCCESS)

    def _selected_user(self):
        sel = self.user_tree.selection()
        if not sel:
            messagebox.showinfo("Pilih pengguna", "Pilih pengguna pada tabel terlebih dahulu.")
            return None
        return next((u for u in self.users if u["id"] == int(sel[0])), None)

    def toggle_role(self):
        u = self._selected_user()
        if not u:
            return
        if u["role"] == "admin" and self.db.count_admins() <= 1:
            return messagebox.showwarning("Tidak bisa diubah", "Minimal harus ada satu Admin.")
        self.db.set_role(u["id"], "kasir" if u["role"] == "admin" else "admin")
        self._load_users()

    def delete_user(self):
        u = self._selected_user()
        if not u:
            return
        if u["id"] == self.ctx.user["id"]:
            return messagebox.showwarning("Tidak bisa dihapus", "Anda tidak dapat menghapus akun yang sedang dipakai.")
        if u["role"] == "admin" and self.db.count_admins() <= 1:
            return messagebox.showwarning("Tidak bisa dihapus", "Minimal harus ada satu Admin.")
        if messagebox.askyesno("Hapus pengguna", f"Hapus akun '{u['username']}'?"):
            self.db.delete_user(u["id"])
            self._load_users()
