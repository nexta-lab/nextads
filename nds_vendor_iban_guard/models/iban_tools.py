# -*- coding: utf-8 -*-
"""Lectura de IBAN en el texto de un PDF, sin dependencias externas."""
import io
import logging
import re

_logger = logging.getLogger(__name__)

# Longitud del IBAN por país (registro SWIFT). Para países que no estén aquí se acepta
# cualquier longitud entre 15 y 34 con dígitos de control correctos.
IBAN_LENGTHS = {
    'AD': 24, 'AT': 20, 'BE': 16, 'BG': 22, 'CH': 21, 'CY': 28, 'CZ': 24, 'DE': 22, 'DK': 18,
    'EE': 20, 'ES': 24, 'FI': 18, 'FR': 27, 'GB': 22, 'GI': 23, 'GR': 27, 'HR': 21, 'HU': 28,
    'IE': 22, 'IS': 26, 'IT': 27, 'LI': 21, 'LT': 20, 'LU': 20, 'LV': 21, 'MC': 27, 'MT': 31,
    'NL': 18, 'NO': 15, 'PL': 28, 'PT': 25, 'RO': 24, 'SE': 24, 'SI': 19, 'SK': 24, 'SM': 27,
    'AE': 23, 'MA': 28, 'TR': 26, 'UA': 29,
}

# Países cuyo BBAN (lo que va tras los 4 primeros caracteres) es solo numérico.
NUMERIC_BBAN = {
    'AT', 'BE', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'HR', 'HU', 'LT', 'NO', 'PL', 'PT', 'SE', 'SI',
    'SK', 'AD',
}

# Inicio de un IBAN: dos letras de país + dos dígitos de control.
_START = re.compile(r'(?<![A-Z0-9])([A-Z]{2})\s?(\d{2})')
# Separadores que se toleran dentro de un IBAN escrito en un PDF.
_SEPARATORS = ' \t-. '

MAX_PAGES = 10
MAX_PDF_SIZE = 15 * 1024 * 1024


def normalize_iban(value):
    """Quita separadores y pasa a mayúsculas."""
    return re.sub(r'[^A-Z0-9]', '', (value or '').upper())


def is_valid_iban(iban):
    """Comprueba longitud por país y dígitos de control (ISO 7064 mod 97-10)."""
    iban = normalize_iban(iban)
    if len(iban) < 15 or len(iban) > 34 or not iban[:2].isalpha() or not iban[2:4].isdigit():
        return False
    expected = IBAN_LENGTHS.get(iban[:2])
    if expected and len(iban) != expected:
        return False
    if iban[:2] in NUMERIC_BBAN and not iban[4:].isdigit():
        return False
    rearranged = iban[4:] + iban[:4]
    digits = ''.join(str(int(ch, 36)) for ch in rearranged)
    try:
        return int(digits) % 97 == 1
    except ValueError:
        return False


def find_ibans(text):
    """Devuelve los IBAN válidos (normalizados, sin repetir y en orden de aparición) de un texto."""
    if not text:
        return []
    text = text.upper()
    found = []
    for match in _START.finditer(text):
        country = match.group(1)
        # Recoge caracteres alfanuméricos tolerando separadores hasta 34 caracteres útiles.
        chars = []
        pos = match.start()
        while pos < len(text) and len(chars) < 34:
            ch = text[pos]
            if ch.isalnum():
                chars.append(ch)
            elif ch in _SEPARATORS or ch == '\n':
                # Un salto de línea solo se tolera si aún no tenemos un IBAN completo.
                if ch == '\n' and len(chars) >= IBAN_LENGTHS.get(country, 34):
                    break
            else:
                break
            pos += 1
        candidate = ''.join(chars)
        lengths = [IBAN_LENGTHS[country]] if country in IBAN_LENGTHS else range(34, 14, -1)
        for length in lengths:
            if len(candidate) >= length and is_valid_iban(candidate[:length]):
                iban = candidate[:length]
                if iban not in found:
                    found.append(iban)
                break
    return found


def pdf_text(raw):
    """Extrae el texto de las primeras páginas de un PDF. Devuelve '' si no se puede leer."""
    if not raw or len(raw) > MAX_PDF_SIZE:
        return ''
    try:
        from odoo.tools.pdf import PdfFileReader
        reader = PdfFileReader(io.BytesIO(raw), strict=False)
        texts = []
        for index, page in enumerate(reader.pages):
            if index >= MAX_PAGES:
                break
            extract = getattr(page, 'extract_text', None) or getattr(page, 'extractText')
            texts.append(extract() or '')
        return '\n'.join(texts)
    except Exception as error:  # PDF dañado, cifrado o escaneado sin capa de texto
        _logger.info("No se ha podido leer el texto del PDF: %s", error)
        return ''


def format_iban(iban):
    """ES1234567890… → ES12 3456 7890 …"""
    iban = normalize_iban(iban)
    return ' '.join(iban[i:i + 4] for i in range(0, len(iban), 4))
