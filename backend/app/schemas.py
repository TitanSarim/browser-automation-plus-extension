"""Pydantic / API schemas for the Job module."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    current_title: Optional[str] = None
    experience_years: Optional[str] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    skills: Optional[str] = None
    summary: Optional[str] = None
    notice_period: Optional[str] = None
    expected_salary: Optional[str] = None
    willing_to_relocate: Optional[bool] = None
    work_authorized: Optional[bool] = None
    needs_sponsorship: Optional[bool] = None
    default_years: Optional[str] = None
    qa_json: Optional[str] = None
    cv_template: Optional[str] = None
    cv_font: Optional[str] = None
    cover_template: Optional[str] = None
    cover_font: Optional[str] = None


class JobConfigUpdate(BaseModel):
    titles: Optional[list[str]] = None
    countries: Optional[list[str]] = None
    sources: Optional[list[str]] = None
    easy_apply: Optional[bool] = None
    email_recruiters: Optional[bool] = None
    daily_apply_cap: Optional[int] = None
    daily_connect_cap: Optional[int] = None
    max_messages_per_recruiter: Optional[int] = None
    min_days_between_recruiter_msgs: Optional[int] = None
    automation_enabled: Optional[bool] = None
    min_match_score: Optional[int] = None
    artifact_match_score: Optional[int] = None
    fetch_hours: Optional[int] = None
    strict_match: Optional[bool] = None
    exclude_keywords: Optional[list[str]] = None
    dry_run: Optional[bool] = None
    careers_search_enabled: Optional[bool] = None


class JobConfigOut(BaseModel):
    titles: list[str]
    countries: list[str]
    sources: list[str]
    easy_apply: bool
    email_recruiters: bool
    daily_apply_cap: int
    daily_connect_cap: int
    max_messages_per_recruiter: int
    min_days_between_recruiter_msgs: int
    automation_enabled: bool
    min_match_score: int
    artifact_match_score: int
    fetch_hours: int
    strict_match: bool
    exclude_keywords: list[str]
    dry_run: bool = True
    careers_search_enabled: bool = False


class OllamaTestRequest(BaseModel):
    prompt: str = Field(default="Reply with exactly: ok")


class HealthOut(BaseModel):
    status: str
    dry_run: bool
    database: dict
    ollama: dict
    timestamp: datetime
