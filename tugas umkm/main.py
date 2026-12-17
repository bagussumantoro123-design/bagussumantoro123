"""Baefee POS — Sistem Kasir UMKM (Angkringan Kopi).

Jalankan:  python main.py
"""
import tkinter as tk

import customtkinter as ctk

from core.config import APP_NAME, BG, asset
from core.database import Database
from ui.auth import AuthView
from ui.shell import MainShell
from ui.theme import center_window, setup_styles


class BaefeeApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=BG)
        self.title(f"{APP_NAME} — baefee Coffee Roasters & Brew Bar")
        self.minsize(1000, 640)
        self.db = Database()
        setup_styles(self)
        self._set_icon()
        self.view = None
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_auth()

    def _set_icon(self):
        try:
            self._icon = tk.PhotoImage(file=asset("app_icon.png"))
            # CTk menimpa ikon setelah 200 ms di Windows, jadi dipasang ulang.
            self.after(300, lambda: self.iconphoto(True, self._icon))
        except tk.TclError:
            pass

    def _swap(self, view):
        if self.view is not None:
            if isinstance(self.view, MainShell):
                self.view.shutdown()
            self.view.destroy()
        self.view = view
        self.view.pack(fill="both", expand=True)

    def show_auth(self):
        self.state("normal")
        center_window(self, 1100, 680)
        self._swap(AuthView(self, self.db, lambda u: self.after(30, lambda: self.show_main(u))))

    def show_main(self, user: dict):
        try:
            self.state("zoomed")
        except tk.TclError:
            center_window(self, 1366, 800)
        self._swap(MainShell(self, self.db, user, lambda: self.after(30, self.show_auth)))

    def _on_close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    BaefeeApp().mainloop()
