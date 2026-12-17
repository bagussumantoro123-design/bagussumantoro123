"""Kelas dasar halaman & konteks aplikasi."""
import customtkinter as ctk


class AppContext:
    """Objek yang dibagikan ke semua halaman."""

    def __init__(self, db, user, shell):
        self.db = db
        self.user = user
        self.shell = shell

    @property
    def is_admin(self) -> bool:
        return self.user["role"] == "admin"

    @property
    def settings(self) -> dict:
        return self.db.get_settings()


class Page(ctk.CTkFrame):
    """Setiap halaman mewarisi kelas ini dan mengimplementasikan build() & on_show()."""

    def __init__(self, master, ctx: AppContext):
        super().__init__(master, fg_color="transparent")
        self.ctx = ctx
        self.db = ctx.db
        self.build()

    def build(self):  # pragma: no cover
        raise NotImplementedError

    def on_show(self):
        """Dipanggil setiap kali halaman ditampilkan (untuk memuat ulang data)."""
