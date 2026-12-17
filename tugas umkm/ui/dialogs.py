"""Dialog modal: pembayaran & pratinjau/cetak resi."""
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from core.config import (CARD, DANGER, MUTED, PRIMARY, SUCCESS, fmt_num, open_file, parse_money,
                         print_file, rupiah)
from core.receipt import ReceiptService
from ui.theme import (bind_money, center_window, entry, label, load_image, primary_button,
                      secondary_button, segmented)


class _Modal(ctk.CTkToplevel):
    def __init__(self, master, title: str, width: int, height: int):
        super().__init__(master)
        self.title(title)
        self.configure(fg_color=CARD)
        self.resizable(False, False)
        center_window(self, width, height)
        self.transient(master.winfo_toplevel())
        self.after(150, self._make_modal)
        self.bind("<Escape>", lambda e: self.destroy())

    def _make_modal(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass


class PaymentDialog(_Modal):
    METHODS = ["Tunai", "QRIS", "Transfer", "Debit"]

    def __init__(self, master, total: int, on_confirm):
        super().__init__(master, "Pembayaran", 460, 570)
        self.total = total
        self.on_confirm = on_confirm

        label(self, "Pembayaran", 20, "bold").pack(anchor="w", padx=28, pady=(24, 0))
        label(self, "Pilih metode dan selesaikan transaksi.", 12, color=MUTED).pack(anchor="w", padx=28)

        box = ctk.CTkFrame(self, fg_color=PRIMARY, corner_radius=14)
        box.pack(fill="x", padx=28, pady=(16, 14))
        label(box, "Total tagihan", 12, color="#F3E8DC").pack(pady=(12, 0))
        label(box, rupiah(total), 30, "bold", "#FFFFFF").pack(pady=(0, 12))

        self.method = segmented(self, self.METHODS, command=self._on_method)
        self.method.set("Tunai")
        self.method.pack(fill="x", padx=28)

        self.cash_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.cash_frame.pack(fill="x", padx=28, pady=(14, 0))
        label(self.cash_frame, "Uang diterima", 12, "bold").pack(anchor="w")
        self.paid_entry = entry(self.cash_frame, "0", height=46, font=ctk.CTkFont(size=18, weight="bold"))
        self.paid_entry.pack(fill="x", pady=(4, 8))
        bind_money(self.paid_entry, self._update_change)
        self.paid_entry.bind("<Return>", lambda e: self._confirm())

        quick = ctk.CTkFrame(self.cash_frame, fg_color="transparent")
        quick.pack(fill="x")
        options = [("Uang pas", total)] + [(fmt_num(v), v) for v in (20000, 50000, 100000) if v >= total]
        for i, (txt, val) in enumerate(options[:4]):
            quick.grid_columnconfigure(i, weight=1)
            secondary_button(quick, txt, lambda v=val: self._set_paid(v), height=34).grid(
                row=0, column=i, padx=3, sticky="ew")

        self.change_label = label(self, "", 15, "bold")
        self.change_label.pack(pady=(16, 4))
        self.info_label = label(self, "", 12, color=MUTED)
        self.info_label.pack()

        self.confirm_btn = primary_button(self, "Proses & Cetak Resi", self._confirm, height=48)
        self.confirm_btn.pack(fill="x", padx=28, pady=(14, 8), side="bottom")
        self._on_method("Tunai")
        self.after(250, self.paid_entry.focus_set)

    def _set_paid(self, value: int):
        self.paid_entry.delete(0, "end")
        self.paid_entry.insert(0, fmt_num(value))
        self._update_change()

    def _on_method(self, value):
        if value == "Tunai":
            self.cash_frame.pack(fill="x", padx=28, pady=(14, 0), before=self.change_label)
            self.info_label.configure(text="")
            self._update_change()
        else:
            self.cash_frame.pack_forget()
            self.change_label.configure(text="Pembayaran pas", text_color=SUCCESS)
            self.info_label.configure(text=f"Pastikan pembayaran {value} sudah diterima sebelum memproses.")
            self.confirm_btn.configure(state="normal")

    def _paid(self) -> int:
        return parse_money(self.paid_entry.get()) if self.method.get() == "Tunai" else self.total

    def _update_change(self):
        paid = self._paid()
        if paid >= self.total:
            self.change_label.configure(text=f"Kembalian: {rupiah(paid - self.total)}", text_color=SUCCESS)
            self.confirm_btn.configure(state="normal")
        else:
            self.change_label.configure(text=f"Kurang: {rupiah(self.total - paid)}", text_color=DANGER)
            self.confirm_btn.configure(state="disabled")

    def _confirm(self):
        paid = self._paid()
        if paid < self.total:
            return
        method = self.method.get()
        self.destroy()
        self.on_confirm(method, paid)


class ReceiptWindow(_Modal):
    def __init__(self, master, sale: dict, settings: dict):
        super().__init__(master, f"Resi {sale['invoice_no']}", 440, 690)
        self.sale = sale
        self.service = ReceiptService(settings)
        self.pdf_path = None

        label(self, "Transaksi Berhasil", 18, "bold", SUCCESS).pack(pady=(18, 0))
        label(self, sale["invoice_no"], 12, color=MUTED).pack(pady=(0, 10))

        paper = ctk.CTkFrame(self, fg_color="#FFFFFF", border_width=1, border_color="#E8DED3", corner_radius=6)
        paper.pack(fill="both", expand=True, padx=26)
        ctk.CTkLabel(paper, image=load_image("logo_dark.png", 120), text="").pack(pady=(14, 0))
        self.box = ctk.CTkTextbox(paper, font=ctk.CTkFont(family="Courier New", size=12),
                                  fg_color="#FFFFFF", text_color="#222222", wrap="none",
                                  border_width=0, activate_scrollbars=True)
        self.box.pack(fill="both", expand=True, padx=8, pady=8)
        self.box.insert("1.0", "\n".join(self.service.text(sale).split("\n")[1:]))
        self.box.configure(state="disabled")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=26, pady=16)
        for i in range(3):
            btns.grid_columnconfigure(i, weight=1)
        primary_button(btns, "Cetak", self._print).grid(row=0, column=0, padx=3, sticky="ew")
        secondary_button(btns, "Buka PDF", self._open).grid(row=0, column=1, padx=3, sticky="ew")
        secondary_button(btns, "Tutup", self.destroy).grid(row=0, column=2, padx=3, sticky="ew")

    def _ensure_pdf(self):
        if not self.pdf_path:
            self.pdf_path = self.service.pdf(self.sale)
        return self.pdf_path

    def _print(self):
        try:
            print_file(self._ensure_pdf())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Cetak gagal", str(exc), parent=self)

    def _open(self):
        try:
            open_file(self._ensure_pdf())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Gagal membuka PDF", str(exc), parent=self)
