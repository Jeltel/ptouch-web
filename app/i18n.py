"""Server-side texts in English and Dutch. Choose with the LANGUAGE environment variable (en or nl)."""

from __future__ import annotations

import os

LANGUAGES = ("en", "nl")
LANG = os.environ.get("LANGUAGE", "en").strip().lower()[:2]
if LANG not in LANGUAGES:
    LANG = "en"

MESSAGES = {
    "en": {
        "no_printer": "No printer configured (PRINTER_HOST)",
        "no_printer_print": "No printer configured. Set PRINTER_HOST in .env.",
        "unreachable": "Printer unreachable: {error}",
        "not_printed": "Not printed. The printer reports: {errors}",
        "wrong_tape": "Not printed. The printer has {have} mm tape, but the label is for {want} mm",
        "sent_but": "Sent, but the printer reports: {errors}",
        "store_broken": "The saved labels were unreadable. The file was moved aside as {name}",
        "store_full": "There are already {max} saved labels. Delete one first.",
        "font_invalid": "That is not a font file. Use a .ttf, .otf, .woff or .woff2 file.",
        "font_too_big": "That font file is too big (at most 5 MB)",
        "fonts_full": "There are already {max} fonts. Delete one first.",
        "font_not_found": "Font not found",
    },
    "nl": {
        "no_printer": "Geen printer ingesteld (PRINTER_HOST)",
        "no_printer_print": "Geen printer ingesteld. Zet PRINTER_HOST in .env.",
        "unreachable": "Printer niet bereikbaar: {error}",
        "not_printed": "Niet geprint. Printer meldt: {errors}",
        "wrong_tape": "Niet geprint. In de printer zit {have} mm tape, maar het label is voor {want} mm",
        "sent_but": "Wel verstuurd, maar de printer meldt: {errors}",
        "store_broken": "De bewaarde labels waren onleesbaar. Het bestand is apart gezet als {name}",
        "store_full": "Er zijn al {max} labels bewaard. Verwijder er eerst een.",
        "font_invalid": "Dat is geen fontbestand. Gebruik een .ttf-, .otf-, .woff- of .woff2-bestand.",
        "font_too_big": "Dat fontbestand is te groot (maximaal 5 MB)",
        "fonts_full": "Er zijn al {max} fonts. Verwijder er eerst een.",
        "font_not_found": "Font niet gevonden",
    },
}

# Printer status texts from app/ptouch.py, in Dutch.
STATUS_NL = {
    "no tape": "geen tape",
    "laminated tape": "gelamineerde tape",
    "non-laminated tape": "niet-gelamineerde tape",
    "heat-shrink tube": "krimpkous",
    "flexible tape": "flexibele tape",
    "unknown": "onbekend",
    "tape ran out": "tape is op",
    "cutter jammed": "cutter vast",
    "battery low": "accu bijna leeg",
    "printer busy": "printer bezet",
    "power off / too weak": "voeding uit / te zwak",
    "wrong tape loaded": "verkeerde tape geplaatst",
    "no tape found": "geen tape gevonden",
    "cover open": "klep open",
    "print head too hot": "printkop te warm",
    "unexpected reply from printer": "onverwacht antwoord van printer",
    "printer returned no status": "printer gaf geen status terug",
}


def t(key: str, **kw) -> str:
    return MESSAGES[LANG][key].format(**kw)


def status(text: str | None) -> str | None:
    """Translate a printer status text from ptouch."""
    if text is None or LANG != "nl":
        return text
    return STATUS_NL.get(text, text)


def mm(value: float) -> str:
    """A tape width the way the language writes it: 3.5 or 3,5."""
    s = f"{value:g}"
    return s.replace(".", ",") if LANG == "nl" else s
