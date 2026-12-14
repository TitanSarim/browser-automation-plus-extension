"""ATS-friendly PDF rendering with selectable templates + fonts (fpdf2)."""
from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

from .cv_templates import (
    DEFAULT_COVER_TEMPLATE,
    DEFAULT_CV_TEMPLATE,
    DEFAULT_FONT,
    WIN_FONTS,
    resolve_font,
)


def _safe(text: str) -> str:
    return (text or "").encode("latin-1", "replace").decode("latin-1")


class _BaseDoc(FPDF):
    def __init__(self, font_id: str = DEFAULT_FONT):
        super().__init__()
        self._font_id = font_id
        self._family = "Helvetica"
        self._unicode = False
        self._setup_font(font_id)

    def _setup_font(self, font_id: str) -> None:
        meta = resolve_font(font_id)
        if meta.get("core"):
            self._family = meta["core"]
            self._unicode = False
            return
        regular = WIN_FONTS / (meta.get("file") or "")
        bold = WIN_FONTS / (meta.get("file_bold") or meta.get("file") or "")
        if not regular.exists():
            self._family = "Helvetica"
            self._unicode = False
            return
        family = f"cv_{meta.get('id') or font_id}"
        try:
            self.add_font(family, "", str(regular))
            if bold.exists():
                self.add_font(family, "B", str(bold))
            else:
                self.add_font(family, "B", str(regular))
            self._family = family
            self._unicode = True
        except Exception:
            self._family = "Helvetica"
            self._unicode = False

    def _t(self, text: str) -> str:
        if self._unicode:
            return text or ""
        return _safe(text)

    def use(self, style: str = "", size: float = 10) -> None:
        self.set_font(self._family, style, size)

    def footer(self):
        self.set_y(-12)
        self.use("", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, f"Page {self.page_no()}", align="C")


def _contact_line(profile: dict) -> str:
    return " | ".join(
        x
        for x in [
            profile.get("email"),
            profile.get("phone"),
            profile.get("location"),
            profile.get("linkedin_url"),
            profile.get("portfolio_url"),
        ]
        if x
    )


def _section(pdf: _BaseDoc, title: str, accent: tuple[int, int, int] | None = None) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.ln(2)
    pdf.use("B", 12)
    if accent:
        pdf.set_text_color(*accent)
    pdf.cell(0, 7, pdf._t(title), ln=True)
    if accent:
        pdf.set_draw_color(*accent)
        y = pdf.get_y()
        pdf.set_line_width(0.6)
        pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
        pdf.ln(3)
        pdf.set_text_color(30, 30, 30)
    else:
        pdf.ln(1)
    pdf.use("", 10)
    pdf.set_x(pdf.l_margin)


def _para(pdf: _BaseDoc, text: str, h: float = 5) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, h, pdf._t(text))
    pdf.set_x(pdf.l_margin)


def _render_classic(pdf: _BaseDoc, profile: dict, summary: str, bullets: list[str], skills: list[str], role: str) -> None:
    pdf.use("B", 16)
    pdf.cell(0, 9, pdf._t(profile.get("full_name") or "Candidate"), ln=True, align="C")
    if role:
        pdf.use("B", 11)
        pdf.cell(0, 6, pdf._t(role), ln=True, align="C")
    pdf.use("", 9)
    pdf.multi_cell(0, 5, pdf._t(_contact_line(profile)), align="C")
    pdf.ln(2)
    _section(pdf, "Professional Summary")
    _para(pdf, summary)
    if skills:
        _section(pdf, "Skills")
        _para(pdf, ", ".join(skills))
    if bullets:
        _section(pdf, "Experience Highlights")
        for b in bullets:
            _para(pdf, f"- {b}")


def _render_executive(pdf: _BaseDoc, profile: dict, summary: str, bullets: list[str], skills: list[str], role: str) -> None:
    accent = (26, 82, 118)
    pdf.use("B", 20)
    pdf.set_text_color(*accent)
    pdf.cell(0, 10, pdf._t(profile.get("full_name") or "Candidate"), ln=True, align="C")
    pdf.set_text_color(75, 85, 99)
    pdf.use("", 9)
    pdf.cell(0, 5, pdf._t(role or profile.get("current_title") or "Software Engineer"), ln=True, align="C")
    pdf.set_text_color(30, 30, 30)
    pdf.use("", 9)
    pdf.multi_cell(0, 5, pdf._t(_contact_line(profile)), align="C")
    pdf.ln(1)
    _section(pdf, "PROFESSIONAL SUMMARY", accent)
    _para(pdf, summary)
    if skills:
        _section(pdf, "TECHNICAL SKILLS", accent)
        pdf.use("", 10)
        _para(pdf, ", ".join(skills))
    if bullets:
        _section(pdf, "SELECTED EXPERIENCE", accent)
        for b in bullets:
            pdf.set_text_color(30, 30, 30)
            _para(pdf, f"- {b}")
            pdf.ln(1)


def _render_jake(pdf: _BaseDoc, profile: dict, summary: str, bullets: list[str], skills: list[str], role: str) -> None:
    pdf.use("B", 14)
    pdf.cell(0, 7, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.use("", 8)
    bits = [role or profile.get("current_title") or "", _contact_line(profile)]
    pdf.multi_cell(0, 4, pdf._t(" | ".join(x for x in bits if x)))
    pdf.set_draw_color(40, 40, 40)
    pdf.set_line_width(0.4)
    y = pdf.get_y() + 1
    pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
    pdf.ln(3)
    pdf.use("B", 10)
    pdf.cell(0, 5, "SUMMARY", ln=True)
    pdf.use("", 9)
    _para(pdf, summary, 4)
    if skills:
        pdf.ln(1)
        pdf.use("B", 10)
        pdf.cell(0, 5, "SKILLS", ln=True)
        pdf.use("", 9)
        _para(pdf, " · ".join(skills), 4)
    if bullets:
        pdf.ln(1)
        pdf.use("B", 10)
        pdf.cell(0, 5, "EXPERIENCE", ln=True)
        pdf.use("", 9)
        for b in bullets:
            _para(pdf, f"- {b}", 4)


def _render_modern(pdf: _BaseDoc, profile: dict, summary: str, bullets: list[str], skills: list[str], role: str) -> None:
    accent = (15, 110, 110)
    # Left accent bar
    pdf.set_fill_color(*accent)
    pdf.rect(0, 0, 8, pdf.h, style="F")
    pdf.set_left_margin(16)
    pdf.set_x(16)
    pdf.use("B", 18)
    pdf.set_text_color(*accent)
    pdf.cell(0, 10, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.set_text_color(40, 40, 40)
    pdf.use("B", 11)
    pdf.cell(0, 6, pdf._t(role or profile.get("current_title") or ""), ln=True)
    pdf.use("", 9)
    pdf.multi_cell(0, 5, pdf._t(_contact_line(profile)))
    pdf.ln(2)
    _section(pdf, "About", accent)
    _para(pdf, summary)
    if skills:
        _section(pdf, "Skills", accent)
        _para(pdf, ", ".join(skills))
    if bullets:
        _section(pdf, "Highlights", accent)
        for b in bullets:
            _para(pdf, f"- {b}")


def _render_minimal(pdf: _BaseDoc, profile: dict, summary: str, bullets: list[str], skills: list[str], role: str) -> None:
    pdf.use("B", 15)
    pdf.cell(0, 9, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.use("", 9)
    pdf.set_text_color(90, 90, 90)
    pdf.cell(0, 5, pdf._t(role or profile.get("current_title") or ""), ln=True)
    pdf.multi_cell(0, 5, pdf._t(_contact_line(profile)))
    pdf.set_text_color(30, 30, 30)
    pdf.ln(4)
    pdf.set_draw_color(200, 200, 200)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(5)
    pdf.use("B", 10)
    pdf.cell(0, 6, "Summary", ln=True)
    pdf.use("", 10)
    _para(pdf, summary, 6)
    pdf.ln(3)
    if skills:
        pdf.use("B", 10)
        pdf.cell(0, 6, "Skills", ln=True)
        pdf.use("", 10)
        _para(pdf, ", ".join(skills), 6)
        pdf.ln(2)
    if bullets:
        pdf.use("B", 10)
        pdf.cell(0, 6, "Experience", ln=True)
        pdf.use("", 10)
        for b in bullets:
            _para(pdf, f"- {b}", 6)
            pdf.ln(1)


_CV_RENDERERS = {
    "classic": _render_classic,
    "executive": _render_executive,
    "jake_ats": _render_jake,
    "modern": _render_modern,
    "minimal": _render_minimal,
}


def write_cv_pdf(
    path: Path,
    profile: dict,
    summary: str,
    bullets: list[str],
    skills: list[str],
    *,
    template: str = DEFAULT_CV_TEMPLATE,
    font: str = DEFAULT_FONT,
    target_role: str = "",
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf = _BaseDoc(font)
    # Margins before first page — mid-render set_margins breaks multi_cell width.
    if template == "jake_ats":
        pdf.set_margins(12, 12, 12)
    elif template == "minimal":
        pdf.set_margins(18, 18, 18)
    elif template == "modern":
        pdf.set_margins(16, 14, 14)
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()
    role = target_role or profile.get("current_title") or ""
    renderer = _CV_RENDERERS.get(template) or _render_executive
    renderer(pdf, profile, summary, bullets, skills, role)
    pdf.output(str(path))
    return str(path)


def _cover_classic(pdf: _BaseDoc, profile: dict, body: str) -> None:
    pdf.use("B", 14)
    pdf.cell(0, 8, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.use("", 10)
    pdf.multi_cell(0, 5, pdf._t(_contact_line(profile)))
    pdf.ln(8)
    pdf.multi_cell(0, 6, pdf._t(body))


def _cover_modern(pdf: _BaseDoc, profile: dict, body: str) -> None:
    accent = (15, 110, 110)
    pdf.use("B", 16)
    pdf.set_text_color(*accent)
    pdf.cell(0, 9, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.set_text_color(40, 40, 40)
    pdf.use("", 9)
    pdf.multi_cell(0, 5, pdf._t(_contact_line(profile)))
    pdf.set_draw_color(*accent)
    pdf.set_line_width(0.8)
    y = pdf.get_y() + 2
    pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
    pdf.ln(8)
    pdf.use("", 10)
    pdf.multi_cell(0, 6, pdf._t(body))


def _cover_compact(pdf: _BaseDoc, profile: dict, body: str) -> None:
    pdf.set_margins(14, 14, 14)
    pdf.use("B", 12)
    pdf.cell(0, 6, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.use("", 8)
    pdf.multi_cell(0, 4, pdf._t(_contact_line(profile)))
    pdf.ln(4)
    pdf.use("", 9)
    pdf.multi_cell(0, 5, pdf._t(body))


def _cover_formal(pdf: _BaseDoc, profile: dict, body: str) -> None:
    pdf.use("B", 13)
    pdf.cell(0, 7, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.use("", 9)
    for line in [
        profile.get("email"),
        profile.get("phone"),
        profile.get("location"),
        profile.get("linkedin_url"),
    ]:
        if line:
            pdf.cell(0, 5, pdf._t(str(line)), ln=True)
    pdf.ln(6)
    pdf.use("", 10)
    pdf.multi_cell(0, 6, pdf._t(body))


def _cover_brief(pdf: _BaseDoc, profile: dict, body: str) -> None:
    pdf.use("B", 12)
    pdf.cell(0, 7, pdf._t(profile.get("full_name") or "Candidate"), ln=True)
    pdf.use("", 9)
    pdf.cell(0, 5, pdf._t(profile.get("email") or ""), ln=True)
    pdf.ln(6)
    # Keep brief — first ~1200 chars
    short = (body or "").strip()
    if len(short) > 1200:
        short = short[:1200].rsplit(" ", 1)[0] + "…"
    pdf.use("", 10)
    pdf.multi_cell(0, 6, pdf._t(short))


_COVER_RENDERERS = {
    "classic_letter": _cover_classic,
    "modern_letter": _cover_modern,
    "compact_letter": _cover_compact,
    "formal_letter": _cover_formal,
    "brief_letter": _cover_brief,
}


def write_cover_letter_pdf(
    path: Path,
    profile: dict,
    body: str,
    *,
    template: str = DEFAULT_COVER_TEMPLATE,
    font: str = DEFAULT_FONT,
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf = _BaseDoc(font)
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()
    renderer = _COVER_RENDERERS.get(template) or _cover_classic
    renderer(pdf, profile, body)
    pdf.output(str(path))
    return str(path)
