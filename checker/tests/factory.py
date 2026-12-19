"""Builds small made-up PDFs and photos for tests. Made-up data only."""

import io

from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter


def make_pdf(pages: list[list[str]]) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for lines in pages:
        pdf.add_page()
        for line in lines:
            pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def make_image(lines: list[str], fmt: str = "JPEG") -> bytes:
    image = Image.new("RGB", (1300, 90 + 70 * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 34)
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * 70), line, fill="black", font=font)
    out = io.BytesIO()
    image.save(out, format=fmt)
    return out.getvalue()


def make_scanned_pdf(lines: list[str]) -> bytes:
    """A PDF whose only content is a picture of text, so it has no text layer."""
    pdf = FPDF()
    pdf.add_page()
    pdf.image(io.BytesIO(make_image(lines, "PNG")), x=5, y=10, w=200)
    return bytes(pdf.output())


def lock(pdf_bytes: bytes) -> bytes:
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(pdf_bytes)).pages:
        writer.add_page(page)
    writer.encrypt("secret", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
