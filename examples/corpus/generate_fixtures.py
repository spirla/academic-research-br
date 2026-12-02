"""Gera os PDFs sintéticos usados na prova local do ticket 17.

Requer ReportLab e Pillow; o runtime do recurso de documentos do Codex foi usado
para materializar os fixtures. O código de produção não depende desses pacotes.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parent


def textual() -> None:
    output = ROOT / "textual-pt-en.pdf"
    canvas = Canvas(str(output), pagesize=A4)
    canvas.setTitle("Corpus sintético PT EN")
    canvas.setSubject("DOI: 10.0000/synthetic.corpus")
    canvas.setFont("Helvetica-Bold", 16)
    canvas.drawString(72, 780, "Corpus sintetico PT EN")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(72, 750, "Pagina textual em portugues para fichamento conferivel.")
    canvas.drawString(72, 730, "This textual page in English preserves a searchable text layer.")
    canvas.drawString(72, 690, "Referencia sintetica: AUTORIA. Titulo. 2026.")
    canvas.showPage()
    canvas.save()


def scanned() -> None:
    image = Image.new("RGB", (1800, 2400), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 58)
    lines = [
        "DOCUMENTO ESCANEADO",
        "Texto em portugues recuperado por OCR.",
        "English sentence recovered by local OCR.",
        "Tabelas, formulas e figuras exigem conferencia humana.",
    ]
    for index, line in enumerate(lines):
        draw.text((130, 180 + index * 125), line, fill="black", font=font)
    output = ROOT / "scanned-pt-en.pdf"
    canvas = Canvas(str(output), pagesize=A4)
    canvas.setTitle("Corpus escaneado PT EN")
    canvas.drawImage(ImageReader(image), 0, 0, width=A4[0], height=A4[1])
    canvas.showPage()
    canvas.save()


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    textual()
    scanned()
    (ROOT / "corrupt.pdf").write_bytes(b"%PDF-2.0\nfixture truncado e corrompido\n")


if __name__ == "__main__":
    main()
