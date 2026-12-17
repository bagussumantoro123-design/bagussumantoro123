"""Pembuat resi/struk: pratinjau teks (32 karakter) dan PDF kertas thermal 80 mm."""
import os
from datetime import datetime

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from core.barcodes import BarcodeService
from core.config import RECEIPT_DIR, asset, fmt_num

W = 32  # lebar karakter


def _row(left: str, right: str) -> str:
    left = left[: max(1, W - len(right) - 1)]
    return left + " " * (W - len(left) - len(right)) + right


def _center(text: str) -> str:
    return text[:W].center(W).rstrip()


def _wrap(text: str, width: int = W):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w[:width]
    if cur:
        lines.append(cur)
    return lines or [""]


class ReceiptService:
    def __init__(self, settings: dict):
        self.s = settings

    def _sections(self, sale: dict):
        s = self.s
        header = [_center(s.get("store_name", "").upper()), _center(s.get("tagline", ""))]
        header += [_center(x) for x in _wrap(s.get("address", ""))]
        if s.get("phone"):
            header.append(_center("Telp. " + s["phone"]))
        header.append("=" * W)

        dt = datetime.strptime(sale["created_at"], "%Y-%m-%d %H:%M:%S")
        body = [
            _row("No", sale["invoice_no"]),
            _row("Tanggal", dt.strftime("%d/%m/%Y %H:%M")),
            _row("Kasir", sale["cashier"]),
            "-" * W,
        ]
        for it in sale["items"]:
            for line in _wrap(it["name"]):
                body.append(line)
            body.append(_row(f"  {it['qty']} x {fmt_num(it['price'])}", fmt_num(it["subtotal"])))
        body.append("-" * W)
        body.append(_row("Subtotal", fmt_num(sale["subtotal"])))
        if sale["discount"]:
            body.append(_row("Diskon", "-" + fmt_num(sale["discount"])))
        if sale["tax"]:
            body.append(_row("Pajak", fmt_num(sale["tax"])))
        body.append(_row("TOTAL", fmt_num(sale["total"])))
        body.append(_row(f"Bayar ({sale['method']})", fmt_num(sale["paid"])))
        body.append(_row("Kembali", fmt_num(sale["change_amount"])))
        body.append("=" * W)

        footer = [_center(x) for x in _wrap(s.get("footer", ""))]
        footer.append(_center("Powered by Baefee POS"))
        return header, body, footer

    def text(self, sale: dict) -> str:
        h, b, f = self._sections(sale)
        return "\n".join(h + b + ["", sale["invoice_no"].center(W).rstrip(), ""] + f)

    def pdf(self, sale: dict) -> str:
        header, body, footer = self._sections(sale)
        lines_h = header[1:]  # nama toko sudah diwakili logo
        line_h = 11.5
        font_size = 9.2
        logo_w, logo_h = 34 * mm, 34 * mm * 398 / 510
        page_w = 80 * mm
        height = (6 * mm + logo_h + 4 * mm + (len(lines_h) + len(body) + len(footer)) * line_h
                  + 16 * mm + 6 * mm)
        path = os.path.join(RECEIPT_DIR, f"{sale['invoice_no']}.pdf")
        c = canvas.Canvas(path, pagesize=(page_w, height))
        c.setTitle(f"Resi {sale['invoice_no']}")

        y = height - 6 * mm
        c.drawImage(asset("logo_dark.png"), (page_w - logo_w) / 2, y - logo_h,
                    width=logo_w, height=logo_h, mask="auto")
        y -= logo_h + 4 * mm

        def draw(lines):
            nonlocal y
            c.setFont("Courier", font_size)
            for ln in lines:
                y -= line_h
                c.drawString((page_w - W * 0.6 * font_size) / 2, y, ln)

        draw(lines_h)
        draw(body)
        y -= 3 * mm
        BarcodeService.draw_code128(c, sale["invoice_no"], 6 * mm, y - 9 * mm, page_w - 12 * mm, 9 * mm)
        y -= 9 * mm
        c.setFont("Courier", 8)
        y -= 4 * mm
        c.drawCentredString(page_w / 2, y, sale["invoice_no"])
        y -= 2 * mm
        draw(footer)
        c.save()
        return path
