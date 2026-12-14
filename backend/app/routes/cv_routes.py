"""CV / cover-letter templates, prefs, and preview builds."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..config import RESUMES_DIR
from ..database import get_session
from ..jobs import cv_templates
from ..jobs.artifacts import (
    _fallback_cover,
    _master_bundle,
    _safe_name,
    _sync_master_from_profile,
)
from ..jobs.latex_compiler import get_compiler_info
from ..jobs.latex_resume import write_cover_latex_pdf, write_cv_latex_pdf
from ..jobs.service import get_profile, update_profile
from ..schemas import ProfileUpdate

router = APIRouter(prefix="/api/cv", tags=["cv"])


class PreviewIn(BaseModel):
    kind: str = Field(default="cv", description="cv | cover")
    template: str | None = None
    font: str | None = None
    job_title: str = ""
    company: str = "Example Corp"
    save_prefs: bool = True


@router.get("/templates")
def templates():
    return {
        "ok": True,
        "cv": cv_templates.list_cv_templates(),
        "cover": cv_templates.list_cover_templates(),
        "fonts": cv_templates.list_fonts(),
        "compiler": get_compiler_info(),
        "defaults": {
            "cv_template": cv_templates.DEFAULT_CV_TEMPLATE,
            "cover_template": cv_templates.DEFAULT_COVER_TEMPLATE,
            "font": cv_templates.DEFAULT_FONT,
        },
    }


@router.get("/prefs")
def prefs(session: Session = Depends(get_session)):
    p = get_profile(session)
    return {
        "ok": True,
        "cv_template": getattr(p, "cv_template", None) or cv_templates.DEFAULT_CV_TEMPLATE,
        "cv_font": getattr(p, "cv_font", None) or cv_templates.DEFAULT_FONT,
        "cover_template": getattr(p, "cover_template", None) or cv_templates.DEFAULT_COVER_TEMPLATE,
        "cover_font": getattr(p, "cover_font", None) or cv_templates.DEFAULT_FONT,
    }


@router.put("/prefs")
def save_prefs(payload: ProfileUpdate, session: Session = Depends(get_session)):
    data = payload.model_dump(exclude_unset=True)
    allowed = {"cv_template", "cv_font", "cover_template", "cover_font"}
    slim = ProfileUpdate(**{k: v for k, v in data.items() if k in allowed})
    p = update_profile(session, slim)
    return {
        "ok": True,
        "cv_template": p.cv_template,
        "cv_font": p.cv_font,
        "cover_template": p.cover_template,
        "cover_font": p.cover_font,
    }


@router.post("/preview")
def preview(body: PreviewIn, session: Session = Depends(get_session)):
    profile = get_profile(session)
    mp = _sync_master_from_profile(session, profile)
    master = _master_bundle(mp, profile)

    if body.save_prefs:
        updates = {}
        if body.kind == "cover":
            if body.template:
                updates["cover_template"] = body.template
            if body.font:
                updates["cover_font"] = body.font
        else:
            if body.template:
                updates["cv_template"] = body.template
            if body.font:
                updates["cv_font"] = body.font
        if updates:
            profile = update_profile(session, ProfileUpdate(**updates))

    class _Job:
        title = body.job_title or profile.current_title or "Full Stack Developer"
        company = body.company or "Example Corp"
        description = f"{body.job_title} {profile.skills}"
        country = profile.location or ""
        location = profile.location or ""

    job = _Job()
    matched = [s.strip() for s in (profile.skills or "").split(",") if s.strip()][:8]
    cover = _fallback_cover(master, job, matched)

    candidate = _safe_name(master.get("full_name") or "Candidate", 40)
    if body.kind == "cover":
        template = body.template or profile.cover_template or cv_templates.DEFAULT_COVER_TEMPLATE
        font = body.font or profile.cover_font or cv_templates.DEFAULT_FONT
        path = RESUMES_DIR / f"{candidate} - preview-cover.pdf"
        res = write_cover_latex_pdf(
            path,
            master,
            cover,
            company=job.company,
            job_title=job.title,
        )
        if not res.get("ok"):
            raise HTTPException(500, res.get("error") or "Cover letter LaTeX compile failed")
        return {
            "ok": True,
            "kind": "cover",
            "template": template,
            "font": font,
            "engine": res.get("engine"),
            "page_count": res.get("page_count"),
            "path": str(path),
            "url": f"/api/cv/file/{quote(path.name)}",
            "download_url": f"/api/cv/download/{quote(path.name)}",
        }

    template = body.template or profile.cv_template or cv_templates.DEFAULT_CV_TEMPLATE
    if template != cv_templates.REFERENCE_TEMPLATE and template not in cv_templates.LATEX_CV_TEMPLATES:
        template = cv_templates.DEFAULT_CV_TEMPLATE
    font = body.font or profile.cv_font or cv_templates.DEFAULT_FONT
    path = RESUMES_DIR / f"{candidate} - preview-cv.pdf"
    res = cv_templates.write_reference_cv(path) if template == cv_templates.REFERENCE_TEMPLATE else write_cv_latex_pdf(
        path,
        master,
        template=template,
        target_role=job.title,
    )
    if not res.get("ok"):
        raise HTTPException(500, res.get("error") or "CV LaTeX compile failed")
    return {
        "ok": True,
        "kind": "cv",
        "template": template,
        "font": font,
        "engine": res.get("engine"),
        "page_count": res.get("page_count"),
        "path": str(path),
        "url": f"/api/cv/file/{quote(path.name)}",
        "download_url": f"/api/cv/download/{quote(path.name)}",
    }


@router.get("/file/{name}")
def get_file(name: str):
    """Inline PDF for iframe preview (Content-Disposition: inline)."""
    safe = Path(name).name
    path = RESUMES_DIR / safe
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "file not found")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'inline; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/download/{name}")
def download_file(name: str):
    """Attachment download."""
    safe = Path(name).name
    path = RESUMES_DIR / safe
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "file not found")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=safe,
        content_disposition_type="attachment",
    )
