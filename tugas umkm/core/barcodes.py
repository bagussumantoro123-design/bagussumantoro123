"""Layanan barcode (Code128): gambar pratinjau, simpan PNG, dan lembar label PDF."""
from reportlab.graphics.barcode import code128
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


class BarcodeService:
    @staticmethod
    def render(code: str, with_text: bool = True):
        """Kembalikan PIL.Image barcode Code128."""
        import barcode
        from barcode.writer import ImageWriter

        bc = barcode.get("code128", code, writer=ImageWriter())
        return bc.render({
            "module_width": 0.30, "module_height": 14.0, "quiet_zone": 4.0,
            "font_size": 10, "text_distance": 4.0, "write_text": with_text,
            "background": "white", "foreground": "#2B1D12", "dpi": 300,
        })

    @staticmethod
    def save_png(code: str, path: str) -> str:
        BarcodeService.render(code).save(path)
        return path

    @staticmethod
    def draw_code128(c: canvas.Canvas, code: str, x: float, y: float, max_width: float,
                     height: float = 9 * mm):
        """Gambar barcode ke canvas PDF, otomatis menyesuaikan lebar."""
        for bar_w in (0.34 * mm, 0.30 * mm, 0.26 * mm, 0.22 * mm, 0.18 * mm):
            bc = code128.Code128(code, barWidth=bar_w, barHeight=height, humanReadable=False)
            if bc.width <= max_width:
                break
        bc.drawOn(c, x + (max_width - bc.width) / 2, y)

    @staticmethod
    def label_pdf(items, path: str, copies: int = 1) -> str:
        """items: list dict(name, barcode, price). Lembar A4, 3 kolom x 10 baris."""
        cols, rows = 3, 10
        page_w, page_h = A4
        margin_x, margin_y = 8 * mm, 10 * mm
        lw = (page_w - 2 * margin_x) / cols
        lh = (page_h - 2 * margin_y) / rows
        labels = [it for it in items for _ in range(max(1, copies))]

        c = canvas.Canvas(path, pagesize=A4)
        c.setTitle("Label Barcode Baefee")
        for idx, it in enumerate(labels):
            pos = idx % (cols * rows)
            if idx and pos == 0:
                c.showPage()
            col, row = pos % cols, pos // cols
            x = margin_x + col * lw
            y = page_h - margin_y - (row + 1) * lh
            c.setStrokeColorRGB(0.88, 0.84, 0.79)
            c.setLineWidth(0.4)
            c.roundRect(x + 1.5 * mm, y + 1.5 * mm, lw - 3 * mm, lh - 3 * mm, 2 * mm)
            name = it["name"] if len(it["name"]) <= 26 else it["name"][:25] + "…"
            c.setFillColorRGB(0.17, 0.11, 0.07)
            c.setFont("Helvetica-Bold", 8)
            c.drawCentredString(x + lw / 2, y + lh - 7 * mm, name)
            if it.get("price") is not None:
                c.setFont("Helvetica", 7)
                c.setFillColorRGB(0.6, 0.4, 0.2)
                c.drawCentredString(x + lw / 2, y + lh - 10.5 * mm,
                                    "Rp " + f"{int(it['price']):,}".replace(",", "."))
            c.setFillColorRGB(0, 0, 0)
            BarcodeService.draw_code128(c, it["barcode"], x + 4 * mm, y + 7 * mm, lw - 8 * mm, 9 * mm)
            c.setFont("Helvetica", 6.5)
            c.drawCentredString(x + lw / 2, y + 4 * mm, it["barcode"])
        c.save()
        return path
