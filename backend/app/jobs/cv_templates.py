"""CV / cover-letter template catalog — LaTeX templates matching linkedin-automation."""
from __future__ import annotations

from pathlib import Path
import re
from shutil import copyfile

from ..config import CVS_DIR
from .resume_templates import GULF_TEMPLATE, TEMPLATES

WIN_FONTS = Path(r"C:\Windows\Fonts")

REFERENCE_PDF = CVS_DIR / "Muhammad_Sarim_FullStack_Developer.pdf"
REFERENCE_TWO_PAGE_PDF = REFERENCE_PDF.with_name(f"{REFERENCE_PDF.stem}_2pages.pdf")
REFERENCE_TEMPLATE = "reference_pdf"
CV_TEMPLATES = {
    GULF_TEMPLATE: {
        "name": TEMPLATES[GULF_TEMPLATE]["name"],
        "description": TEMPLATES[GULF_TEMPLATE]["description"],
        "kind": "cv",
        "engine": "latex",
    },
    "sarim_2page": {
        "name": TEMPLATES["sarim_2page"]["name"],
        "description": TEMPLATES["sarim_2page"]["description"],
        "kind": "cv",
        "engine": "latex",
    },
    "jake_ats": {
        "name": TEMPLATES["jake_ats"]["name"],
        "description": TEMPLATES["jake_ats"]["description"],
        "kind": "cv",
        "engine": "latex",
    },
}

COVER_TEMPLATES = {
    "classic_letter": {
        "name": "Classic Letter (LaTeX)",
        "description": "Accent letterhead, date line, traditional paragraphs — same as reference repo.",
        "kind": "cover",
        "engine": "latex",
    },
    "modern_letter": {
        "name": "Modern Letter (LaTeX)",
        "description": "Same LaTeX letter engine with compact body spacing.",
        "kind": "cover",
        "engine": "latex",
    },
}

# Fonts are baked into LaTeX templates (lmodern). Kept for API compatibility.
FONT_OPTIONS = {
    "lmodern": {"name": "Latin Modern (LaTeX)", "core": None, "file": None},
    "helvetica": {"name": "Helvetica (legacy fpdf)", "core": "Helvetica", "file": None},
}

DEFAULT_CV_TEMPLATE = "sarim_2page"
DEFAULT_COVER_TEMPLATE = "classic_letter"
DEFAULT_FONT = "lmodern"

LATEX_CV_TEMPLATES = set(CV_TEMPLATES.keys())
LATEX_COVER_TEMPLATES = set(COVER_TEMPLATES.keys())

_GULF_LOCATION = re.compile(
    r"\b(?:saudi(?: arabia)?|ksa|united arab emirates|u\.?a\.?e\.?|qatar|kuwait|oman|bahrain|gcc|"
    r"riyadh|jeddah|dammam|dhahran|khobar|medina|makkah|mecca|dubai|abu dhabi|sharjah|ajman|"
    r"fujairah|ras al khaimah|umm al quwain|al ain|doha|lusail|manama|muscat|salalah|"
    r"السعودية|الإمارات|قطر|الكويت|عمان|البحرين|الرياض|جدة|دبي|الدوحة|مسقط|المنامة)\b",
    re.IGNORECASE,
)


def job_cv_template(preferred: str | None, country: str, location: str) -> str:
    if _GULF_LOCATION.search(f"{country or ''} {location or ''}"):
        return GULF_TEMPLATE
    return preferred or DEFAULT_CV_TEMPLATE


def is_gulf_pdf(path: Path) -> bool:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        with path.open("rb") as stream:
            metadata = PdfReader(stream).metadata
            return bool(metadata and metadata.subject == "GULF CV")
    except (OSError, ValueError, PdfReadError):
        return False


def list_cv_templates() -> list[dict]:
    templates = [{"id": k, **v} for k, v in CV_TEMPLATES.items()]
    if REFERENCE_TWO_PAGE_PDF.is_file():
        templates.insert(0, {
            "id": REFERENCE_TEMPLATE, "name": "Original CV (two pages)",
            "description": "Use the supplied CV with its original fonts and content, spaced to fit two pages.",
            "kind": "cv", "engine": "reference",
        })
    return templates


def write_reference_cv(path: Path) -> dict:
    from pypdf import PdfReader

    if not REFERENCE_TWO_PAGE_PDF.is_file():
        return {"ok": False, "error": "The two-page original CV PDF is missing from data/cvs."}
    try:
        reader = PdfReader(REFERENCE_TWO_PAGE_PDF)
        if len(reader.pages) != 2 or not all(page.extract_text().strip() for page in reader.pages):
            return {"ok": False, "error": "The original CV must have two pages of readable text."}
        copyfile(REFERENCE_TWO_PAGE_PDF, path)
        return {"ok": True, "engine": "reference", "page_count": 2}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def list_cover_templates() -> list[dict]:
    return [{"id": k, **v} for k, v in COVER_TEMPLATES.items()]


def list_fonts() -> list[dict]:
    return [{"id": fid, "name": meta["name"], "available": True} for fid, meta in FONT_OPTIONS.items()]


def resolve_font(font_id: str) -> dict:
    meta = FONT_OPTIONS.get(font_id) or FONT_OPTIONS[DEFAULT_FONT]
    return {**meta, "id": font_id if font_id in FONT_OPTIONS else DEFAULT_FONT}


def is_latex_cv(template: str | None) -> bool:
    return (template or DEFAULT_CV_TEMPLATE) in LATEX_CV_TEMPLATES
