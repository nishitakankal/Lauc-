"""scanner.py - reads the text from a photo of a question (OCR).

Uses Tesseract through the pytesseract package.  The text is only a first
draft: the website shows it to the student, who can edit it before solving.
"""
import os
import re

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

WINDOWS_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.environ.get("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
elif os.path.exists(WINDOWS_PATH):
    pytesseract.pytesseract.tesseract_cmd = WINDOWS_PATH

MAX_PIXELS = 25_000_000


class ScanError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def clean_equation_text(text):
    """Fix the mistakes OCR usually makes in a typed equation.

    Examples: 'x2' -> 'x^2', '×' -> '*', line breaks -> spaces, '—' -> '-'.
    """
    text = " ".join(text.split())                              # one line
    for old, new in {"×": "*", "·": "*", "—": "-", "–": "-", "−": "-",
                     "|": "", "‘": "'", "’": "'", "{": "(", "}": ")", "[": "(", "]": ")"}.items():
        text = text.replace(old, new)
    text = re.sub(r"\b([xy])\s*([2-9])\b", r"\1^\2", text)     # x2 -> x^2
    text = re.sub(r"\bd\s+([xy])\b", r"d\1", text)             # 'd x' -> 'dx'
    return text


def read_text(file, kind="application"):
    """OCR an uploaded image. kind='equation' also applies clean_equation_text()."""
    try:
        image = Image.open(file.stream)
        if image.format not in ("PNG", "JPEG", "MPO", "WEBP", "BMP", "TIFF"):
            raise ScanError("Please upload a PNG, JPG, WEBP, BMP or TIFF image.")
        if image.width * image.height > MAX_PIXELS:
            raise ScanError("The image resolution is too large. Please crop or resize it.")
        image = ImageOps.exif_transpose(image).convert("L")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ScanError("This file is not a readable image.")
    if image.width < 1200:                     # small text reads better enlarged
        scale = 1200 / image.width
        if image.height * scale < 5000:
            image = image.resize((1200, max(1, int(image.height * scale))))
    try:
        text = pytesseract.image_to_string(ImageOps.autocontrast(image), timeout=30)
    except pytesseract.TesseractNotFoundError:
        raise ScanError("Tesseract OCR is not installed or not on PATH. See README.", 503)
    except (RuntimeError, pytesseract.TesseractError):
        raise ScanError("OCR failed. Try a smaller, clearer image.", 422)
    text = text.strip()
    if not text:
        raise ScanError("No text was found. Try a sharper, well-lit photo.", 422)
    return clean_equation_text(text) if kind == "equation" else " ".join(text.split())
