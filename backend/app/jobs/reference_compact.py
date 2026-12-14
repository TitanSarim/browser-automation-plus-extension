"""One-page CV using the attached reference's typography and photo."""
from __future__ import annotations

import io
import re
import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from fpdf import FPDF
from pypdf import PdfReader

from .cv_templates import REFERENCE_PDF

REFERENCE_DOCX = REFERENCE_PDF.with_suffix(".docx")
ORANGE = (196, 83, 10)
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def reference_font_bytes() -> dict[str, bytes]:
    fonts = {}
    with zipfile.ZipFile(REFERENCE_DOCX) as archive:
        table = ElementTree.fromstring(archive.read("word/fontTable.xml"))
        relations = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in ElementTree.fromstring(archive.read("word/_rels/fontTable.xml.rels"))
        }
        font = next(node for node in table if node.get(WORD + "name") == "Century Gothic")
        for variation in ("embedRegular", "embedBold"):
            entry = font.find(WORD + variation)
            if entry is None:
                raise ValueError(f"Missing Century Gothic {variation} in the reference")
            target = relations[entry.attrib[REL + "id"]]
            key = uuid.UUID(entry.attrib[WORD + "fontKey"]).bytes[::-1]
            data = bytearray(archive.read(f"word/{target}"))
            for index in range(32):
                data[index] ^= key[index % len(key)]
            fonts[variation] = bytes(data)
    return fonts


def _load_reference_fonts(pdf: FPDF, temp: Path) -> None:
    for variation, data in reference_font_bytes().items():
        file = temp / f"{variation}.ttf"
        file.write_bytes(data)
        pdf.add_font("Reference Gothic", style="B" if variation == "embedBold" else "", fname=file)


def write_compact_reference_cv(path: Path, master: dict, summary: str | None = None) -> dict:
    pdf = FPDF(unit="mm", format="A4")
    pdf.set_margins(16, 12, 16)
    pdf.set_auto_page_break(True, margin=12)
    pdf.add_page()
    with tempfile.TemporaryDirectory() as directory:
        _load_reference_fonts(pdf, Path(directory))
        page = PdfReader(REFERENCE_PDF).pages[0]
        portrait = next((image for image in page.images if image.name.lower().endswith(".jpg")), None)
        if portrait:
            pdf.image(io.BytesIO(portrait.data), x=178, y=12, w=16)

        def paragraph(text: str, size: float = 9.2, *, bold: bool = False, height: float = 4.2) -> None:
            pdf.set_font("Reference Gothic", style="B" if bold else "", size=size)
            pdf.multi_cell(0, height, text, new_x="LMARGIN", new_y="NEXT")

        def section(label: str) -> None:
            pdf.ln(2.5)
            y = pdf.get_y()
            pdf.set_draw_color(*ORANGE)
            pdf.set_dash_pattern(dash=1.5, gap=0.8)
            pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
            pdf.set_dash_pattern()
            pdf.ln(1.6)
            pdf.set_text_color(*ORANGE)
            paragraph(label, 10.4, bold=True, height=4.7)
            pdf.set_text_color(24, 24, 24)

        pdf.set_text_color(*ORANGE)
        paragraph(master.get("full_name") or "Candidate", 23, bold=True, height=9.2)
        paragraph(master.get("current_title") or "Full Stack Developer", 10.5, bold=True, height=5.0)
        pdf.set_text_color(24, 24, 24)
        phone = str(master.get("phone") or "").split("|")[0].split("(")[0].strip()
        location = str(master.get("location") or "").split("(")[0].strip()
        paragraph("  |  ".join(value for value in [phone, master.get("email"), location] if value), 8.7)
        pdf.set_font("Reference Gothic", size=8.7)
        for label, url in (("LinkedIn", master.get("linkedin_url")), ("Portfolio", master.get("portfolio_url"))):
            if url:
                pdf.cell(19, 4, label, link=url)
        pdf.ln(4)

        section("SUMMARY")
        paragraph(summary or master.get("summary") or "")

        section("TECHNICAL SKILLS")
        skills = master.get("skills") or {}
        groups = (
            ("Languages", ("languages",)),
            ("Frontend", ("frontend",)),
            ("Backend", ("backend",)),
            ("Databases", ("data", "databases")),
            ("Cloud and delivery", ("cloud_devops", "cloud")),
        )
        if isinstance(skills, dict):
            for label, keys in groups:
                values = next((skills[key] for key in keys if skills.get(key)), [])
                if isinstance(values, list):
                    values = ", ".join(str(value) for value in values[:7])
                if values:
                    paragraph(f"{label}: {values}")
        elif skills:
            paragraph(", ".join(map(str, skills[:16])))

        section("PROFESSIONAL EXPERIENCE")
        for index, role in enumerate(master.get("experiences") or []):
            if not isinstance(role, dict):
                continue
            if index:
                pdf.ln(1.25)
            title = role.get("title") or role.get("role") or ""
            company = role.get("company") or ""
            dates = role.get("date_range") or role.get("dates") or ""
            pdf.set_text_color(*ORANGE)
            paragraph("  |  ".join(value for value in [title, company] if value), 9.4, bold=True)
            pdf.set_text_color(24, 24, 24)
            if dates:
                paragraph(str(dates), 8.5, height=3.75)
            for bullet in (role.get("bullets") or [])[: (2 if index < 3 else 1 if index == 3 else 0)]:
                paragraph("• " + str(bullet))

        section("EDUCATION AND CERTIFICATIONS")
        for item in master.get("education") or []:
            if isinstance(item, dict):
                item = item.get("degree") or item.get("name")
            if item:
                paragraph(str(item))
        certificates = [
            str(item.get("name") or item.get("title") or "") if isinstance(item, dict) else str(item)
            for item in master.get("certifications") or []
        ]
        if any(certificates):
            paragraph("  |  ".join(filter(None, certificates)))

        if len(pdf.pages) != 1:
            return {"ok": False, "error": "The compact content exceeds one page. Shorten a section and retry."}
        pdf.set_title("Compact Full Stack Developer CV")
        pdf.output(path)
    return {"ok": True, "engine": "reference_compact", "page_count": 1}
