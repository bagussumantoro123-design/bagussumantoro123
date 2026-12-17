"""Halaman Login & Registrasi (satu panel dengan dua mode)."""
import customtkinter as ctk

from core.config import APP_VERSION, CARD, DANGER, MUTED, PRIMARY, PRIMARY_DARK, SUCCESS
from ui.theme import entry, font, label, load_image, primary_button


class AuthView(ctk.CTkFrame):
    def __init__(self, master, db, on_login):
        super().__init__(master, fg_color=CARD, corner_radius=0)
        self.db = db
        self.on_login = on_login

        self.grid_columnconfigure(0, weight=5, uniform="auth")
        self.grid_columnconfigure(1, weight=6, uniform="auth")
        self.grid_rowconfigure(0, weight=1)

        self._build_brand_panel()
        right = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")
        holder = ctk.CTkFrame(right, fg_color="transparent", width=380)
        holder.place(relx=0.5, rely=0.5, anchor="center")

        self.login_frame = self._build_login(holder)
        self.register_frame = self._build_register(holder)
        self.show_login()

    # ------------------------------------------------------------- panel brand
    def _build_brand_panel(self):
        left = ctk.CTkFrame(self, fg_color=PRIMARY, corner_radius=0)
        left.grid(row=0, column=0, sticky="nsew")
        self._logo = load_image("logo_white.png", 280)
        ctk.CTkLabel(left, image=self._logo, text="").place(relx=0.5, rely=0.34, anchor="center")
        label(left, "Sistem Kasir UMKM", 20, "bold", "#FFFFFF").place(relx=0.5, rely=0.60, anchor="center")
        label(left, "Kelola penjualan, stok, dan laporan\ndalam satu aplikasi yang rapi.", 13,
              color="#F3E8DC", justify="center").place(relx=0.5, rely=0.67, anchor="center")

        feats = ctk.CTkFrame(left, fg_color="transparent")
        feats.place(relx=0.5, rely=0.84, anchor="center")
        for text in ("Kasir cepat dengan scan barcode", "Resi PDF otomatis siap cetak",
                     "Dashboard & laporan penjualan"):
            label(feats, "✓  " + text, 12, color="#FFFFFF").pack(anchor="w", pady=2)
        label(left, f"Baefee POS v{APP_VERSION}", 10, color="#E3CBB0").place(relx=0.5, rely=0.96, anchor="center")

    # ------------------------------------------------------------------ login
    def _build_login(self, parent):
        f = ctk.CTkFrame(parent, fg_color="transparent", width=380)
        label(f, "Selamat datang kembali", 26, "bold").pack(anchor="w")
        label(f, "Masuk untuk mulai melayani pelanggan.", 13, color=MUTED).pack(anchor="w", pady=(2, 24))

        label(f, "Username", 12, "bold").pack(anchor="w")
        self.l_user = entry(f, "Masukkan username", width=380, height=44)
        self.l_user.pack(pady=(4, 14))
        label(f, "Kata sandi", 12, "bold").pack(anchor="w")
        self.l_pass = entry(f, "Masukkan kata sandi", width=380, height=44, show="•")
        self.l_pass.pack(pady=(4, 8))

        self.l_show = ctk.CTkCheckBox(f, text="Tampilkan kata sandi", font=font(12), text_color=MUTED,
                                      fg_color=PRIMARY, hover_color=PRIMARY_DARK, border_width=2,
                                      checkbox_width=18, checkbox_height=18,
                                      command=lambda: self.l_pass.configure(
                                          show="" if self.l_show.get() else "•"))
        self.l_show.pack(anchor="w")

        self.l_msg = label(f, "", 12, color=DANGER, wraplength=380, justify="left")
        self.l_msg.pack(anchor="w", pady=(10, 0))
        primary_button(f, "Masuk", self._do_login, width=380, height=46).pack(pady=(10, 18))

        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack()
        label(row, "Belum punya akun?", 12, color=MUTED).pack(side="left")
        ctk.CTkButton(row, text="Daftar sekarang", width=10, height=24, fg_color="transparent",
                      hover_color="#F3E8DC", text_color=PRIMARY, font=font(12, "bold"),
                      command=self.show_register).pack(side="left", padx=4)

        for w in (self.l_user, self.l_pass):
            w.bind("<Return>", lambda e: self._do_login())
        return f

    def _do_login(self):
        username, password = self.l_user.get().strip(), self.l_pass.get()
        if not username or not password:
            self._set_msg(self.l_msg, "Username dan kata sandi wajib diisi.")
            return
        user = self.db.authenticate(username, password)
        if not user:
            self._set_msg(self.l_msg, "Username atau kata sandi salah.")
            return
        self.on_login(user)

    # --------------------------------------------------------------- register
    def _build_register(self, parent):
        f = ctk.CTkFrame(parent, fg_color="transparent", width=380)
        label(f, "Buat akun baru", 26, "bold").pack(anchor="w")
        self.r_note = label(f, "", 13, color=MUTED, wraplength=380, justify="left")
        self.r_note.pack(anchor="w", pady=(2, 18))

        fields = [("Nama lengkap", "Nama Anda", ""), ("Username", "Huruf/angka, min. 3 karakter", ""),
                  ("Kata sandi", "Minimal 6 karakter", "•"), ("Ulangi kata sandi", "Ketik ulang kata sandi", "•")]
        self.r_entries = []
        for title, ph, show in fields:
            label(f, title, 12, "bold").pack(anchor="w")
            e = entry(f, ph, width=380, height=42, show=show)
            e.pack(pady=(4, 10))
            e.bind("<Return>", lambda ev: self._do_register())
            self.r_entries.append(e)

        self.r_msg = label(f, "", 12, color=DANGER, wraplength=380, justify="left")
        self.r_msg.pack(anchor="w")
        primary_button(f, "Daftar", self._do_register, width=380, height=46).pack(pady=(8, 14))
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack()
        label(row, "Sudah punya akun?", 12, color=MUTED).pack(side="left")
        ctk.CTkButton(row, text="Masuk", width=10, height=24, fg_color="transparent",
                      hover_color="#F3E8DC", text_color=PRIMARY, font=font(12, "bold"),
                      command=self.show_login).pack(side="left", padx=4)
        return f

    def _do_register(self):
        name, username, pw, pw2 = (e.get().strip() if i < 2 else e.get()
                                   for i, e in enumerate(self.r_entries))
        if not name:
            return self._set_msg(self.r_msg, "Nama lengkap wajib diisi.")
        if len(username) < 3 or not username.isalnum():
            return self._set_msg(self.r_msg, "Username minimal 3 karakter, hanya huruf dan angka.")
        if len(pw) < 6:
            return self._set_msg(self.r_msg, "Kata sandi minimal 6 karakter.")
        if pw != pw2:
            return self._set_msg(self.r_msg, "Konfirmasi kata sandi tidak sama.")
        try:
            user = self.db.create_user(username, name, pw)
        except ValueError as exc:
            return self._set_msg(self.r_msg, str(exc))
        for e in self.r_entries:
            e.delete(0, "end")
        self.show_login()
        self.l_user.insert(0, user["username"])
        self._set_msg(self.l_msg, f"Akun berhasil dibuat sebagai {user['role'].title()}. Silakan masuk.",
                      SUCCESS)
        self.l_pass.focus_set()

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _set_msg(widget, text, color=DANGER):
        widget.configure(text=text, text_color=color)

    def show_login(self):
        self.register_frame.pack_forget()
        self.login_frame.pack()
        self.l_user.delete(0, "end")
        self.l_pass.delete(0, "end")
        self._set_msg(self.l_msg, "")
        self.l_user.focus_set()

    def show_register(self):
        self.login_frame.pack_forget()
        self.register_frame.pack()
        first = self.db.count_users() == 0
        self.r_note.configure(
            text="Akun pertama otomatis menjadi Admin dengan akses penuh." if first
            else "Akun baru terdaftar sebagai Kasir. Admin dapat mengubah peran di menu Pengaturan.")
        self._set_msg(self.r_msg, "")
        self.r_entries[0].focus_set()
