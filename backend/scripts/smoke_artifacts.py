"""Generate synthetic local-model artifacts without touching application records."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.jobs.artifacts import _humanize, _generate_cover
from app.jobs.latex_resume import write_cv_latex_pdf, write_cover_latex_pdf, master_as_tailored
from app.models import Job
master = {"full_name": "Sample Candidate", "email": "candidate@example.test",
    "current_title": "Software Engineer", "experience_years": "4", "location": "Riyadh",
    "summary": "Software engineer with four years of Python and SQL experience building internal reporting services.",
    "skills": {"core": ["Python", "SQL", "FastAPI"]}, "skills_flat": ["Python", "SQL", "FastAPI"],
    "experiences": [{"title": "Software Engineer", "company": "Example Company", "dates": "2022 - 2026",
                     "bullets": ["Built reporting APIs using Python and SQL."]}],
    "projects": [], "education": [], "certifications": []}
job = Job(title="Python Backend Engineer", company="Example Employer",
          description="Build Python APIs with SQL and FastAPI.", location="Riyadh")
summary = _humanize(master["summary"], job)
cover = _generate_cover(master, job, ["Python", "SQL"])
out = Path(__file__).resolve().parents[2] / "output/pdf"
out.mkdir(parents=True, exist_ok=True)
for name, result in [
    ("cv", write_cv_latex_pdf(out / "pipeline-test-cv.pdf", master,
       tailored={**master_as_tailored(master, job.title), "tailored_summary": summary})),
    ("cover", write_cover_latex_pdf(out / "pipeline-test-cover.pdf", master, cover,
       company=job.company, job_title=job.title))]:
    print({"artifact": name, "ok": result.get("ok"), "pages": result.get("page_count"), "error": result.get("error")})
    if not result.get("ok"):
        raise SystemExit(1)
