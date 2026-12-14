"""LaTeX resume / cover-letter fill + compile (ported from linkedin-automation)."""
from __future__ import annotations

import ast
import json
import logging
import re
from datetime import datetime
from pathlib import Path

from .latex_compiler import compile_latex_to_pdf
from .resume_templates import GULF_TEMPLATE, TEMPLATES

log = logging.getLogger(__name__)

DEFAULT_TAGLINE = "Versatile & Results-Driven Full-Stack Development Engineer"
DEFAULT_INTERPERSONAL = (
    "Communication -- Critical Thinking -- Problem Solving -- "
    "Collaboration -- Attention to Detail -- Leadership"
)


def escape_latex(text: str) -> str:
    if not text:
        return ""
    text = str(text)
    text = text.replace("—", " -- ").replace("–", " -- ")
    text = text.replace("\u201c", "``").replace("\u201d", "''")
    text = text.replace("\u2018", "`").replace("\u2019", "'")

    result = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            if i + 1 < n and text[i + 1] in r"&%$#_{}":
                result.append(text[i : i + 2])
                i += 2
                continue
            if i + 1 < n and text[i + 1].isalpha():
                result.append(ch)
                i += 1
                continue
            result.append(r"\textbackslash{}")
            i += 1
            continue
        mapping = {
            "&": r"\&",
            "%": r"\%",
            "$": r"\$",
            "#": r"\#",
            "_": r"\_",
            "{": r"\{",
            "}": r"\}",
            "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}",
        }
        result.append(mapping.get(ch, ch))
        i += 1
    return "".join(result)


def format_certification_item(c) -> str:
    if not c:
        return ""
    if isinstance(c, str):
        c_str = c.strip().replace("\u2018", "'").replace("\u2019", "'")
        c_str = c_str.replace("\u201c", '"').replace("\u201d", '"')
        if (c_str.startswith("{") and c_str.endswith("}")) or ("'name':" in c_str or '"name":' in c_str):
            try:
                parsed = ast.literal_eval(c_str)
                if isinstance(parsed, dict):
                    c = parsed
            except Exception:  # noqa: BLE001
                try:
                    parsed = json.loads(c_str)
                    if isinstance(parsed, dict):
                        c = parsed
                except Exception:  # noqa: BLE001
                    pass

    if isinstance(c, dict):
        name = str(
            c.get("name") or c.get("title") or c.get("certification") or c.get("cert") or ""
        ).strip()
        issuer = str(
            c.get("issuer") or c.get("issuing_body") or c.get("organization") or c.get("authority") or ""
        ).strip()
        date = str(c.get("date") or c.get("year") or c.get("date_range") or "").strip()
        if date.upper() in ("YYYY", "YEAR", "NONE", "NULL", "N/A", "MON YYYY", "YYYY OR MON YYYY", ""):
            date = ""
        name_esc = escape_latex(name)
        issuer_esc = escape_latex(issuer)
        date_esc = escape_latex(date)
        if name_esc and issuer_esc:
            res = f"\\textbf{{{name_esc}}} -- {issuer_esc}"
            if date_esc:
                res += f" ({date_esc})"
            return res
        if name_esc:
            return f"\\textbf{{{name_esc}}} ({date_esc})" if date_esc else f"\\textbf{{{name_esc}}}"
        return issuer_esc

    c_str = str(c).strip()
    if not c_str or (c_str.startswith("{") and c_str.endswith("}")):
        return ""
    if " -- " in c_str:
        parts = c_str.split(" -- ", 1)
        return f"\\textbf{{{escape_latex(parts[0].strip())}}} -- {escape_latex(parts[1].strip())}"
    if " - " in c_str:
        parts = c_str.split(" - ", 1)
        return f"\\textbf{{{escape_latex(parts[0].strip())}}} -- {escape_latex(parts[1].strip())}"
    return f"\\textbf{{{escape_latex(c_str)}}}"


def normalize_certifications(value) -> list:
    if not value:
        return []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        items = []
        for item in value:
            items.extend(normalize_certifications(item))
        return items
    text = str(value).strip()
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    chunks = re.findall(r"\{[^{}]*\}", text)
    if chunks:
        parsed = []
        for chunk in chunks:
            try:
                item = ast.literal_eval(chunk)
                if isinstance(item, dict):
                    parsed.append(item)
                    continue
            except Exception:  # noqa: BLE001
                pass
            try:
                item = json.loads(chunk)
                if isinstance(item, dict):
                    parsed.append(item)
            except Exception:  # noqa: BLE001
                continue
        if parsed:
            return parsed
    return [text]


def format_education_item(edu) -> str:
    if not edu:
        return ""
    if isinstance(edu, str):
        edu_str = edu.strip()
        if (edu_str.startswith("{") and edu_str.endswith("}")) or (
            "'degree':" in edu_str or '"degree":' in edu_str
        ):
            try:
                parsed = ast.literal_eval(edu_str)
                if isinstance(parsed, dict):
                    edu = parsed
            except Exception:  # noqa: BLE001
                try:
                    parsed = json.loads(edu_str)
                    if isinstance(parsed, dict):
                        edu = parsed
                except Exception:  # noqa: BLE001
                    pass

    if isinstance(edu, dict):
        inst = escape_latex(str(edu.get("institution", "")).strip())
        deg = escape_latex(str(edu.get("degree", "")).strip())
        edate = str(edu.get("date_range", edu.get("grad_date", ""))).strip()
        if edate.upper() in ("YYYY", "NONE", "NULL", "N/A", "YYYY OR MON YYYY", "PRESENT OR MON YYYY"):
            edate = ""
        edate_esc = escape_latex(edate)
        if inst and deg:
            if edate_esc:
                return f"\\textbf{{{deg}}} \\hfill \\textit{{{edate_esc}}} \\\\\n\\textit{{{inst}}}"
            return f"\\textbf{{{deg}}} \\\\\n\\textit{{{inst}}}"
        if deg:
            return f"\\textbf{{{deg}}} \\hfill \\textit{{{edate_esc}}}" if edate_esc else f"\\textbf{{{deg}}}"
        if inst:
            return f"\\textit{{{inst}}}"
        return ""
    return f"\\textbf{{{escape_latex(str(edu).strip())}}}"


def _clip_words(value, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    clipped = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return clipped + "."


def generate_latex_source(
    tailored_data: dict,
    master_profile: dict,
    template_name: str = "sarim_2page",
) -> str:
    tmpl_info = TEMPLATES.get(template_name, TEMPLATES["sarim_2page"])
    latex_code = tmpl_info["template"]
    gulf = template_name == GULF_TEMPLATE
    compact = gulf or template_name == "sarim_2page"

    full_name = escape_latex(master_profile.get("full_name") or "Candidate Name")
    tagline = escape_latex(tailored_data.get("tagline") or DEFAULT_TAGLINE)
    target_role = escape_latex(
        tailored_data.get("target_role") or tailored_data.get("job_title") or "Software Engineer"
    )
    phone = escape_latex(master_profile.get("phone") or "")
    email = master_profile.get("email") or "email@example.com"
    linkedin_url = master_profile.get("linkedin_url") or "https://linkedin.com"
    portfolio_url = (
        master_profile.get("portfolio_url") or master_profile.get("github_url") or "https://github.com"
    )
    location = escape_latex(master_profile.get("location") or "")
    contact_bits = [
        escape_latex(str(master_profile.get("phone") or "").split("|")[0].split("(Call)")[0].strip()),
        escape_latex(master_profile.get("email") or ""),
        escape_latex(str(master_profile.get("location") or "").split("(")[0].strip()),
    ]
    for label, url in (("LinkedIn", master_profile.get("linkedin_url")), ("Portfolio", master_profile.get("portfolio_url"))):
        if url:
            contact_bits.append(r"\href{" + escape_latex(url) + "}{" + label + "}")

    summary_text = _clip_words(
        tailored_data.get("tailored_summary") or master_profile.get("summary") or "",
        590 if compact else 1600,
    )
    summary_section = (
        "\\section{Summary}\n\\noindent{" + escape_latex(summary_text) + "}\\par\n"
        if summary_text
        else ""
    )

    interpersonal_text = tailored_data.get("interpersonal_skills") or DEFAULT_INTERPERSONAL
    interpersonal_section = (
        "\\section{Interpersonal Skills}\n\\noindent\\small{"
        + escape_latex(interpersonal_text)
        + "}\n"
        if interpersonal_text
        else ""
    )

    skills = tailored_data.get("skills") or {}
    if not isinstance(skills, dict):
        skills = {"core": skills} if skills else {}
    category_map = [
        ("API \\& Integration", ["api_integration", "integration", "apis"]),
        ("Backend", ["backend", "frameworks"]),
        ("Cloud \\& DevOps", ["cloud_devops", "cloud", "devops"]),
        ("Data", ["data", "databases"]),
        ("Engineering", ["engineering", "tools_concepts", "tools_architecture"]),
        ("Frontend", ["frontend"]),
        ("Languages", ["languages"]),
        ("Other", ["other", "core"]),
    ]
    priority_skills = tailored_data.get("priority_skills") or []
    priority_keys = {value.casefold() for value in priority_skills}
    skills_lines = []
    if priority_skills:
        skills_lines.append(
            "\\noindent\\textbf{Relevant skills:} "
            + escape_latex(", ".join(priority_skills))
            + "\\par\\vspace{2pt}"
        )
    used_keys: set[str] = set()
    skill_label = r"\gulfSkill" if gulf else r"\textbf"
    for label, keys in category_map:
        val = None
        for k in keys:
            if k in skills and k not in used_keys:
                val = skills[k]
                used_keys.add(k)
                break
        if val:
            if isinstance(val, list):
                val = [skill for skill in val if skill.casefold() not in priority_keys]
                if not val:
                    continue
            if compact and isinstance(val, list):
                val = val[:8]
            val_str = ", ".join(val) if isinstance(val, list) else str(val)
            if compact:
                val_str = _clip_words(val_str, 280)
            # Each skill row starts with \noindent so wrapped lines stay aligned.
            skills_lines.append(
                f"\\noindent{skill_label}{{{label}:}} {escape_latex(val_str)}\\par\\vspace{{2pt}}"
            )

    if not used_keys:
        for k, v in skills.items():
            val_str = ", ".join(v) if isinstance(v, list) else str(v)
            skills_lines.append(
                "\\noindent\\textbf{"
                + escape_latex(k.replace("_", " ").title())
                + ":} "
                + escape_latex(val_str)
                + "\\par\\vspace{2pt}"
            )

    if skills_lines:
        skills_section = (
            "\\section{Technical Skills}\n{\\small\n"
            + "\n".join(skills_lines)
            + "\n}\n"
        )
    else:
        skills_section = ""

    experiences = tailored_data.get("experiences") or master_profile.get("experiences") or []
    exp_blocks = []
    for exp in experiences:
        if not isinstance(exp, dict):
            continue
        comp = escape_latex(exp.get("company", ""))
        title = escape_latex(exp.get("title", ""))
        loc = escape_latex(exp.get("location", ""))
        dates = escape_latex(exp.get("date_range") or exp.get("dates") or exp.get("period") or "")
        tech_raw = exp.get("technologies", "")
        if isinstance(tech_raw, list):
            tech_raw = ", ".join(tech_raw)
        if compact:
            tech_raw = _clip_words(tech_raw, 220)
        tech = escape_latex(tech_raw)

        bullets = exp.get("bullets", [])
        if not bullets and not gulf:
            continue
        if compact:
            if gulf:
                limit = 6 if not exp_blocks else 5
            else:
                limit = 4 if len(exp_blocks) < 2 else 3
            bullets = [_clip_words(b, 220) for b in bullets[:limit]]
        bullets_code = "\n".join(
            f"  \\item {escape_latex(b)}" for b in bullets if b and str(b).strip()
        )
        if not bullets_code.strip() and not gulf:
            continue

        loc_dates = f"{dates}, {loc}" if loc else dates
        if gulf:
            block = f"\\experienceHeader{{{title}}}{{{comp}}}{{{loc_dates}}}\n"
            if tech and len(exp_blocks) < 3:
                block += f"\\techStackRow{{{tech}}}\n"
            if bullets_code:
                block += f"\\begin{{itemize}}\n{bullets_code}\n\\end{{itemize}}\n"
            exp_blocks.append(block)
        elif compact:
            tech_line = f"\\techStackRow{{{tech}}}\n" if tech and not priority_skills else ""
            exp_blocks.append(
                f"\\par\\noindent\\begin{{minipage}}{{\\linewidth}}\n"
                f"\\experienceHeader{{{title}}}{{{comp}}}{{{loc_dates}}}\n"
                f"\\begin{{itemize}}\n{bullets_code}\n\\end{{itemize}}\n{tech_line}\\end{{minipage}}\\par\\smallskip\n"
            )
        else:
            exp_blocks.append(
                f"    \\resumeSubheading\n"
                f"      {{{comp}}}{{{loc}}}\n"
                f"      {{{title}}}{{{dates}}}\n"
                f"      \\resumeItemListStart\n{bullets_code}\n"
                f"      \\resumeItemListEnd\n"
            )

    if exp_blocks and template_name == "jake_ats":
        experience_section = (
            "\\section{Professional Experience}\n"
            "\\resumeSubHeadingListStart\n"
            + "\n".join(exp_blocks)
            + "\n\\resumeSubHeadingListEnd\n"
        )
    elif exp_blocks:
        experience_section = (
            "\\section{Professional Experience}\n\n" + "\n".join(exp_blocks) + "\n"
        )
    else:
        experience_section = ""

    projects = tailored_data.get("projects") or master_profile.get("projects") or []
    if compact and (priority_skills or gulf):
        def project_fit(project: dict) -> int:
            evidence = str(project.get("technologies") or project.get("stack") or "").casefold()
            return sum(skill.casefold() in evidence for skill in priority_skills)
        projects = sorted((project for project in projects if isinstance(project, dict)),
                          key=project_fit, reverse=True)[:2]
    project_blocks: list[str] = []
    for proj in projects:
        if not isinstance(proj, dict):
            continue
        name = escape_latex(proj.get("name") or proj.get("title") or "")
        if not name:
            continue
        role = escape_latex(proj.get("role") or "")
        dates = escape_latex(proj.get("date_range") or proj.get("dates") or "")
        tech_raw = proj.get("technologies") or proj.get("stack") or ""
        if isinstance(tech_raw, list):
            tech_raw = ", ".join(str(t) for t in tech_raw if t)
        tech = escape_latex(_clip_words(str(tech_raw), 240) if compact else str(tech_raw))
        bullets = proj.get("bullets") or proj.get("highlights") or []
        if isinstance(bullets, str):
            bullets = [bullets]
        if compact:
            bullets = [_clip_words(b, 210) for b in bullets[:3 if gulf else 5]]
        bullets_code = "\n".join(
            f"  \\item {escape_latex(b)}" for b in bullets if b and str(b).strip()
        )
        header_right = dates or role
        if role and dates:
            header_right = f"{role} \\textbullet{{}} {dates}"
        if compact:
            tech_line = f"\\techStackRow{{{tech}}}\n" if tech else ""
            block = (
                f"\\experienceHeader{{{name}}}{{}}{{{header_right}}}\n"
            )
            if bullets_code:
                block += f"\\begin{{itemize}}\n{bullets_code}\n\\end{{itemize}}\n"
            block += tech_line
            project_blocks.append(block)
        else:
            project_blocks.append(
                f"    \\resumeSubheading\n"
                f"      {{{name}}}{{{dates}}}\n"
                f"      {{{role}}}{{}}\n"
                f"      \\resumeItemListStart\n{bullets_code}\n"
                f"      \\resumeItemListEnd\n"
            )

    if project_blocks and template_name == "jake_ats":
        projects_section = (
            "\\section{Selected Projects}\n"
            "\\resumeSubHeadingListStart\n"
            + "\n".join(project_blocks)
            + "\n\\resumeSubHeadingListEnd\n"
        )
    elif project_blocks:
        projects_section = (
            "\\section{Selected Projects}\n\n" + "\n".join(project_blocks) + "\n"
        )
    else:
        projects_section = ""

    edu_list = tailored_data.get("education") or master_profile.get("education") or []
    edu_blocks = [format_education_item(edu) for edu in edu_list]
    edu_blocks = [e for e in edu_blocks if e]
    if edu_blocks:
        edu_lines = [
            f"\\noindent {e}\\par\\vspace{{4pt}}" for e in edu_blocks
        ]
        education_section = (
            "\\section{Education}\n{\\small\n" + "\n".join(edu_lines) + "\n}\n"
        )
    else:
        education_section = ""

    certs = normalize_certifications(
        tailored_data.get("certifications") or master_profile.get("certifications") or []
    )
    if certs:
        cert_items = []
        for c in certs:
            formatted = format_certification_item(c)
            if formatted:
                cert_items.append(f"  \\item {formatted}")
        certifications_section = (
            "\\section{Certifications}\n\\begin{itemize}\n"
            + "\n".join(cert_items)
            + "\n\\end{itemize}\n"
            if cert_items
            else ""
        )
    else:
        certifications_section = ""

    links = [r"\href{" + escape_latex(url) + "}{" + label + "}" for label, url in
             (("LinkedIn", master_profile.get("linkedin_url")), ("Portfolio", master_profile.get("portfolio_url"))) if url]
    gulf_contact = r"\par ".join(filter(None, (contact_bits[0], escape_latex(email), r" \textbar{} ".join(links), location)))
    replacements = {
        "<<FULL_NAME>>": full_name,
        "<<TAGLINE>>": tagline,
        "<<TARGET_ROLE>>": target_role,
        "<<CV_HEADLINE>>": escape_latex(master_profile.get("current_title") or "Software Engineer"),
        "<<CONTACT_LINE>>": r" \enspace\textbar\enspace ".join(value for value in contact_bits if value),
        "<<GULF_CONTACT>>": gulf_contact,
        "<<PHONE_CALL>>": phone,
        "<<PHONE>>": phone,
        "<<EMAIL>>": email,
        "<<LINKEDIN_URL>>": linkedin_url,
        "<<PORTFOLIO_URL>>": portfolio_url,
        "<<LOCATION>>": location,
        "<<SUMMARY_SECTION>>": summary_section,
        "<<INTERPERSONAL_SECTION>>": interpersonal_section,
        "<<SKILLS_SECTION>>": skills_section,
        "<<EXPERIENCE_SECTION>>": experience_section,
        "<<PROJECTS_SECTION>>": projects_section,
        "<<EDUCATION_SECTION>>": education_section,
        "<<CERTIFICATIONS_SECTION>>": certifications_section,
    }
    rendered = latex_code
    for placeholder, val in replacements.items():
        if gulf and placeholder.endswith("_SECTION>>"):
            val = val.replace(r"\section{", r"\gulfSection{")
        rendered = rendered.replace(placeholder, val)
    return rendered


def master_as_tailored(master: dict, target_role: str = "") -> dict:
    """Build tailored_data directly from master profile (no LLM) for previews."""
    skills = master.get("skills") or {}
    if isinstance(skills, list):
        skills = {"core": skills}
    return {
        "tagline": master.get("tagline") or DEFAULT_TAGLINE,
        "target_role": target_role or master.get("current_title") or "Full Stack Developer",
        "job_title": target_role or master.get("current_title") or "Full Stack Developer",
        "tailored_summary": master.get("summary") or "",
        "interpersonal_skills": master.get("interpersonal_skills") or DEFAULT_INTERPERSONAL,
        "skills": skills,
        "experiences": master.get("experiences") or [],
        "projects": master.get("projects") or [],
        "education": master.get("education") or [],
        "certifications": master.get("certifications") or [],
        "matched_keywords": [],
        "missing_keywords": [],
        "match_score": 0,
    }


def render_cover_letter_latex(text: str, profile: dict, company: str, job_title: str) -> str:
    # Preserve letter paragraphs; keep soft line breaks inside a block rare.
    blocks = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    paragraphs = "\n\n".join(
        "\\noindent "
        + escape_latex(p).replace("\n", " ")
        + "\\par\\vspace{9pt}"
        for p in blocks
    )
    template = r"""\documentclass[letterpaper,11pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{helvet}
\renewcommand{\familydefault}{\sfdefault}
\usepackage[hidelinks]{hyperref}
\usepackage{xcolor}
\usepackage{geometry}
\usepackage{fancyhdr}
\geometry{top=0.7in,bottom=0.7in,left=0.9in,right=0.9in}
\definecolor{accent}{HTML}{1A5276}
\definecolor{subtext}{HTML}{4B5563}
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}
\fancyfoot[R]{\small\color{subtext}Cover Letter}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0pt}
\begin{document}
{header}
\vspace{10pt}
{\color{accent}\rule{\textwidth}{1.0pt}}
\vspace{8pt}
{meta}
\vspace{8pt}
{body}
\end{document}
"""
    contact_bits = [
        escape_latex(profile.get("email") or ""),
        escape_latex(str(profile.get("phone") or "").split("|")[0].split("(Call)")[0].strip()),
        escape_latex(str(profile.get("location") or "").split("(")[0].strip()),
    ]
    contact = " \\textbullet{} ".join(b for b in contact_bits if b)
    header = (
        "{\\color{accent}\\textbf{\\LARGE "
        + escape_latex(profile.get("full_name") or "Candidate")
        + "}}\\\\[4pt]\n"
        + "{\\color{subtext}\\small "
        + contact
        + "}\\par"
    )
    # Prefer a clean company label in the letterhead (not job-board names).
    company_label = company or "Hiring Team"
    if company_label.lower() in {
        "linkedin",
        "indeed",
        "bayt",
        "bayt.com",
        "naukrigulf",
        "google",
        "careers",
    }:
        company_label = "Hiring Team"
    meta = (
        "{\\small "
        + datetime.now().strftime("%B %d, %Y")
        + "}\\\\[8pt]\n"
        + "{\\textbf{"
        + escape_latex(company_label)
        + "}}\\\\[2pt]\n"
        + "{\\color{subtext}Re: "
        + escape_latex(job_title or "Application")
        + "}\\par"
    )
    return (
        template.replace("{header}", header)
        .replace("{meta}", meta)
        .replace("{body}", paragraphs)
    )


def write_cv_latex_pdf(
    path: Path,
    master: dict,
    *,
    template: str = "sarim_2page",
    target_role: str = "",
    tailored: dict | None = None,
) -> dict:
    data = tailored or master_as_tailored(master, target_role=target_role)
    latex_code = generate_latex_source(data, master, template_name=template or "sarim_2page")
    if template == GULF_TEMPLATE:
        assets = gulf_assets()
        result = compile_latex_to_pdf(latex_code, path, assets=assets)
        if result.get("ok") and (result.get("page_count") or 0) > 2:
            latex_code = latex_code.replace("top=12mm,bottom=12mm", "top=9mm,bottom=9mm")
            latex_code = latex_code.replace("itemsep=1pt", "itemsep=0pt").replace("{8pt}{3pt}", "{5pt}{2pt}")
            result = compile_latex_to_pdf(latex_code, path, assets=assets)
        if result.get("ok") and (result.get("page_count") or 0) > 2:
            result.update(ok=False, error="GULF content exceeds the two-page limit")
        result["latex_code"] = latex_code
        return result
    result = compile_latex_to_pdf(latex_code, path)
    if (
        (template or "sarim_2page") == "sarim_2page"
        and result.get("ok")
        and (result.get("page_count") or 0) > 2
    ):
        latex_code = (
            latex_code.replace("top=0.4in", "top=0.3in")
            .replace("bottom=0.4in", "bottom=0.3in")
            .replace("itemsep=1.5pt", "itemsep=0.5pt")
            .replace("topsep=2pt", "topsep=1pt")
            .replace("\\small", "\\footnotesize")
            .replace("\\vspace{4pt}", "\\vspace{2pt}")
        )
        result = compile_latex_to_pdf(latex_code, path)
    result["latex_code"] = latex_code
    return result


def gulf_assets() -> dict[str, bytes]:
    from pypdf import PdfReader

    from .cv_templates import REFERENCE_PDF
    from .reference_compact import REFERENCE_DOCX, reference_font_bytes

    assets = {}
    if REFERENCE_DOCX.is_file():
        fonts = reference_font_bytes()
        assets.update({"gulf-regular.ttf": fonts["embedRegular"], "gulf-bold.ttf": fonts["embedBold"]})
    if REFERENCE_PDF.is_file():
        portrait = next((image for image in PdfReader(REFERENCE_PDF).pages[0].images
                         if image.name.lower().endswith((".jpg", ".jpeg"))), None)
        if portrait:
            assets["gulf-portrait.jpg"] = portrait.data
    return assets


def write_cover_latex_pdf(
    path: Path,
    master: dict,
    cover_text: str,
    *,
    company: str = "",
    job_title: str = "",
) -> dict:
    latex_code = render_cover_letter_latex(cover_text, master, company, job_title)
    return compile_latex_to_pdf(latex_code, path)
