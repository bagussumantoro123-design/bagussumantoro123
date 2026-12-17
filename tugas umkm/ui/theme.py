"""Tema visual & komponen UI yang dipakai ulang di seluruh aplikasi."""
from tkinter import ttk

import customtkinter as ctk
from PIL import Image

from core.config import (CARD, DANGER, FONT_FAMILY, LINE, MUTED, PRIMARY, PRIMARY_DARK,
                         PRIMARY_LIGHT, TEXT, asset, fmt_num)

_fonts = {}


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    key = (size, weight)
    if key not in _fonts:
        _fonts[key] = ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)
    return _fonts[key]


def load_image(name: str, width: int) -> ctk.CTkImage:
    img = Image.open(asset(name))
    height = int(img.height * width / img.width)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(width, height))


def center_window(win, width: int, height: int):
    win.update_idletasks()
    x = max((win.winfo_screenwidth() - width) // 2, 0)
    y = max((win.winfo_screenheight() - height) // 2 - 20, 0)
    win.geometry(f"{width}x{height}+{x}+{y}")


def setup_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                    rowheight=34, borderwidth=0, font=(FONT_FAMILY, 10))
    style.configure("Treeview.Heading", background=PRIMARY_LIGHT, foreground=PRIMARY_DARK,
                    relief="flat", font=(FONT_FAMILY, 10, "bold"), padding=(8, 8))
    style.map("Treeview", background=[("selected", PRIMARY)], foreground=[("selected", "#FFFFFF")])
    style.map("Treeview.Heading", background=[("active", "#EBD9C5")])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


# ----------------------------------------------------------------- komponen
def card(parent, **kw) -> ctk.CTkFrame:
    opts = dict(fg_color=CARD, corner_radius=14, border_width=1, border_color=LINE)
    opts.update(kw)
    return ctk.CTkFrame(parent, **opts)


def label(parent, text="", size=13, weight="normal", color=TEXT, **kw) -> ctk.CTkLabel:
    return ctk.CTkLabel(parent, text=text, font=font(size, weight), text_color=color, **kw)


def entry(parent, placeholder="", height=40, **kw) -> ctk.CTkEntry:
    opts = dict(placeholder_text=placeholder, height=height, corner_radius=10, border_width=1,
                border_color=LINE, fg_color="#FFFFFF", text_color=TEXT, font=font(13),
                placeholder_text_color="#B3A596")
    opts.update(kw)
    return ctk.CTkEntry(parent, **opts)


def primary_button(parent, text, command=None, height=40, **kw) -> ctk.CTkButton:
    opts = dict(text=text, command=command, height=height, corner_radius=10, fg_color=PRIMARY,
                hover_color=PRIMARY_DARK, text_color="#FFFFFF", font=font(13, "bold"))
    opts.update(kw)
    return ctk.CTkButton(parent, **opts)


def secondary_button(parent, text, command=None, height=40, **kw) -> ctk.CTkButton:
    opts = dict(text=text, command=command, height=height, corner_radius=10, fg_color=PRIMARY_LIGHT,
                hover_color="#EBD9C5", text_color=PRIMARY_DARK, font=font(13, "bold"))
    opts.update(kw)
    return ctk.CTkButton(parent, **opts)


def danger_button(parent, text, command=None, height=40, **kw) -> ctk.CTkButton:
    opts = dict(text=text, command=command, height=height, corner_radius=10, fg_color="#FBE9E7",
                hover_color="#F5CFC9", text_color=DANGER, font=font(13, "bold"))
    opts.update(kw)
    return ctk.CTkButton(parent, **opts)


def segmented(parent, values, command=None, **kw) -> ctk.CTkSegmentedButton:
    opts = dict(values=values, command=command, selected_color=PRIMARY,
                selected_hover_color=PRIMARY_DARK, unselected_color=PRIMARY_LIGHT,
                unselected_hover_color="#EBD9C5", text_color=TEXT, fg_color=PRIMARY_LIGHT,
                font=font(12, "bold"), corner_radius=10)
    opts.update(kw)
    return ctk.CTkSegmentedButton(parent, **opts)


def optionmenu(parent, values, command=None, **kw) -> ctk.CTkOptionMenu:
    opts = dict(values=values, command=command, fg_color="#FFFFFF", button_color=PRIMARY,
                button_hover_color=PRIMARY_DARK, text_color=TEXT, font=font(13), height=40,
                dropdown_font=font(13), corner_radius=10)
    opts.update(kw)
    return ctk.CTkOptionMenu(parent, **opts)


def stat_card(parent, title: str, accent: str = PRIMARY):
    """Kartu statistik; mengembalikan (frame, label_nilai, label_keterangan)."""
    frame = card(parent)
    bar = ctk.CTkFrame(frame, width=5, height=10, fg_color=accent, corner_radius=3)
    bar.pack(side="left", fill="y", padx=(10, 0), pady=14)
    body = ctk.CTkFrame(frame, fg_color="transparent")
    body.pack(side="left", fill="both", expand=True, padx=14, pady=12)
    label(body, title, 12, color=MUTED).pack(anchor="w")
    value = label(body, "-", 22, "bold")
    value.pack(anchor="w", pady=(2, 0))
    note = label(body, "", 11, color=MUTED)
    note.pack(anchor="w")
    return frame, value, note


def make_tree(parent, columns, height=10, selectmode="browse"):
    """columns: list (id, judul, lebar, anchor). Mengembalikan (frame, tree)."""
    wrap = ctk.CTkFrame(parent, fg_color="transparent")
    tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings",
                        height=height, selectmode=selectmode)
    for cid, title, width, anchor in columns:
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor=anchor, stretch=True)
    sb = ctk.CTkScrollbar(wrap, command=tree.yview, button_color="#D9C9B8",
                          button_hover_color=PRIMARY)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y", padx=(4, 0))
    tree.tag_configure("odd", background="#FBF8F4")
    tree.tag_configure("even", background="#FFFFFF")
    return wrap, tree


def fill_tree(tree, rows, iids=None):
    tree.delete(*tree.get_children())
    for i, row in enumerate(rows):
        kw = {"values": row, "tags": ("odd" if i % 2 else "even",)}
        if iids is not None:
            kw["iid"] = str(iids[i])
        tree.insert("", "end", **kw)


def bind_money(entry_widget: ctk.CTkEntry, on_change=None):
    """Format otomatis angka ribuan (12.500) saat mengetik."""
    def handler(_event=None):
        raw = entry_widget.get()
        digits = "".join(c for c in raw if c.isdigit())
        formatted = fmt_num(int(digits)) if digits else ""
        if formatted != raw:
            entry_widget.delete(0, "end")
            entry_widget.insert(0, formatted)
        if on_change:
            on_change()
    entry_widget.bind("<KeyRelease>", handler, add="+")


def set_entry(entry_widget: ctk.CTkEntry, value):
    entry_widget.delete(0, "end")
    entry_widget.insert(0, "" if value is None else str(value))


def page_title(parent, title: str, subtitle: str = ""):
    box = ctk.CTkFrame(parent, fg_color="transparent")
    label(box, title, 20, "bold").pack(anchor="w")
    if subtitle:
        label(box, subtitle, 12, color=MUTED).pack(anchor="w")
    return box
