"""Database models for the Job module."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Profile(SQLModel, table=True):
    """Single application profile used to fill forms and draft outreach."""

    __tablename__ = "jam_profile"

    id: Optional[int] = Field(default=1, primary_key=True)
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    current_title: str = ""
    experience_years: str = ""
    linkedin_url: str = ""
    portfolio_url: str = ""
    skills: str = ""
    summary: str = ""
    notice_period: str = ""
    expected_salary: str = ""
    willing_to_relocate: bool = True
    work_authorized: bool = True
    needs_sponsorship: bool = False
    default_years: str = ""
    qa_json: str = "[]"
    cv_template: str = "sarim_2page"
    cv_font: str = "lmodern"
    cover_template: str = "classic_letter"
    cover_font: str = "lmodern"
    updated_at: datetime = Field(default_factory=utcnow)


class JobConfig(SQLModel, table=True):
    """Targeting + automation config for the jobs module (single row)."""

    __tablename__ = "jam_job_config"

    id: Optional[int] = Field(default=1, primary_key=True)
    titles_json: str = (
        '["Software Engineer","Senior Software Engineer","Team Lead",'
        '"Technical Lead","Full Stack Developer","Backend Developer",'
        '"Senior Backend Developer","Frontend Developer","Solutions Architect",'
        '"Integration Engineer","AI Engineer","ELT Developer",'
        '"Forward Deployed Engineer","Go Developer","Golang Developer",'
        '"Rust Developer",".NET Developer","C# Developer",'
        '"ASP.NET Developer"]'
    )
    countries_json: str = (
        '["Saudi Arabia","Remote - Europe","Remote - United Kingdom",'
        '"Remote - Australia","Remote - Canada","Remote - United States",'
        '"Ireland","United Arab Emirates","Qatar","Bahrain","Remote"]'
    )
    sources_json: str = '["linkedin","li_google","li_posts","indeed","bayt","naukrigulf"]'
    easy_apply: bool = True
    email_recruiters: bool = True
    daily_apply_cap: int = 20
    daily_connect_cap: int = 10
    max_messages_per_recruiter: int = 2
    min_days_between_recruiter_msgs: int = 7
    automation_enabled: bool = False
    min_match_score: int = 50
    artifact_match_score: int = 65
    fetch_hours: int = 8
    strict_match: bool = True
    exclude_keywords_json: str = '["DevOps"]'
    # indeed → linkedin → Google LI jobs → LI posts → bayt → naukrigulf → careers
    source_order_json: str = (
        '["indeed","linkedin","li_google","li_posts","bayt","naukrigulf","careers"]'
    )
    external_apply_enabled: bool = True
    careers_search_enabled: bool = False
    updated_at: datetime = Field(default_factory=utcnow)


class Cv(SQLModel, table=True):
    """A CV file mapped to a role keyword."""

    __tablename__ = "jam_cv"

    id: Optional[int] = Field(default=None, primary_key=True)
    role: str = Field(index=True)
    file_path: str
    original_name: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Job(SQLModel, table=True):
    """A discovered job posting."""

    __tablename__ = "jam_job"

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = ""
    company: str = ""
    location: str = ""
    country: str = ""
    url: str = Field(default="", index=True)
    normalized_url: str = Field(default="", index=True)
    fingerprint: str = Field(default="", index=True)
    source_job_id: str = ""
    source: str = "linkedin"
    description: str = ""
    description_verified: bool = False
    description_checked_at: Optional[datetime] = None
    matched_cv_role: Optional[str] = None
    match_score: int = 0
    match_reasons: str = ""
    has_easy_apply: bool = False
    # linkedin_easy | indeed | external_careers
    apply_channel: str = Field(default="linkedin_easy", index=True)
    external_apply_url: Optional[str] = None
    recruiter_email: Optional[str] = None
    role_family: str = Field(default="software_engineering", index=True)
    tailored_resume_id: Optional[int] = Field(default=None, index=True)
    tailored_pdf_path: Optional[str] = None
    cover_letter_pdf_path: Optional[str] = None
    cover_letter_text: Optional[str] = None
    artifact_prepared_at: Optional[datetime] = None
    # new | queued | prepared | applied | connected | messaged | skipped | failed | needs_review
    status: str = Field(default="new", index=True)
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    applied_at: Optional[datetime] = None
    last_application_at: Optional[datetime] = None
    application_attempts: int = 0


class RecruiterContact(SQLModel, table=True):
    """Recruiter outreach with patience / rate-limit fields."""

    __tablename__ = "jam_recruiter_contact"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: Optional[int] = Field(default=None, index=True)
    profile_url: str = Field(default="", index=True)
    full_name: str = ""
    company: str = ""
    # none | pending | accepted | withdrawn | unknown
    connection_status: str = Field(default="none", index=True)
    message_count: int = 0
    last_message_at: Optional[datetime] = None
    next_allowed_at: Optional[datetime] = None
    connection_sent_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class OutreachLog(SQLModel, table=True):
    """Immutable audit row for connection / message / email attempts."""

    __tablename__ = "jam_outreach_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    recruiter_id: Optional[int] = Field(default=None, index=True)
    job_id: Optional[int] = Field(default=None, index=True)
    channel: str = Field(default="linkedin", index=True)  # linkedin | email | telegram
    action: str = Field(default="", index=True)  # connect | message | email
    body: str = ""
    status: str = Field(default="pending", index=True)  # sent | failed | dry_run | skipped
    error: str = ""
    created_at: datetime = Field(default_factory=utcnow, index=True)


class MasterProfile(SQLModel, table=True):
    """Structured master candidate profile for CV generation."""

    __tablename__ = "jam_master_profile"

    id: Optional[int] = Field(default=1, primary_key=True)
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    portfolio_url: str = ""
    github_url: str = ""
    summary: str = ""
    skills_json: str = "{}"
    experiences_json: str = "[]"
    projects_json: str = "[]"
    education_json: str = "[]"
    certifications_json: str = "[]"
    updated_at: datetime = Field(default_factory=utcnow)


class TailoredResume(SQLModel, table=True):
    """Generated job-specific CV + cover letter."""

    __tablename__ = "jam_tailored_resume"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: Optional[int] = Field(default=None, index=True)
    cache_key: str = Field(default="", index=True)
    role_family: str = Field(default="software_engineering", index=True)
    job_title: str = ""
    company: str = ""
    job_description: str = ""
    pdf_path: str = ""
    cover_letter_path: str = ""
    cover_letter_text: str = ""
    match_score: int = 0
    matched_keywords_json: str = "[]"
    missing_keywords_json: str = "[]"
    summary_pitch: str = ""
    humanized: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ApplicationEvent(SQLModel, table=True):
    """Durable command outcome, retained across API restarts."""
    __tablename__ = "jam_application_event"
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(index=True)
    command_id: str = Field(index=True)
    action: str
    status: str
    reason: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class JobSeen(SQLModel, table=True):
    """Durable memory of applied/discarded jobs — survives Clear & refetch."""

    __tablename__ = "jam_job_seen"

    id: Optional[int] = Field(default=None, primary_key=True)
    source: str = Field(default="", index=True)
    source_job_id: str = Field(default="", index=True)
    url: str = Field(default="", index=True)
    normalized_url: str = Field(default="", index=True)
    fingerprint: str = Field(default="", index=True)
    title_company_key: str = Field(default="", index=True)
    title: str = ""
    company: str = ""
    # applied | skipped | discarded
    status: str = Field(default="applied", index=True)
    reason: str = ""
    updated_at: datetime = Field(default_factory=utcnow)
