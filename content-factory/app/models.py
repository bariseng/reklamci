"""Pydantic v2 models for request/response validation."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


# ── Request Models ───────────────────────────────────────────────


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    path: str = Field(min_length=1)


class ContentCreate(BaseModel):
    project_id: int
    title: str = Field(min_length=1)
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    keyword: str | None = None
    template_type: str | None = None
    scheduled_date: str | None = None


# ── Response Models ──────────────────────────────────────────────


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    path: str
    framework: str | None = None
    language: str | None = None
    css_framework: str | None = None
    site_language: str = "tr"
    sector: str | None = None
    brand: str | None = None
    location: str | None = None
    content_dir: str | None = None
    content_format: str = "mdx"
    image_dir: str | None = None
    analysis_json: str | None = None
    strategy_md: str | None = None
    calendar_md: str | None = None
    trend_report_md: str | None = None
    status: str = "new"
    created_at: str | None = None
    updated_at: str | None = None


class ContentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    title: str
    slug: str
    keyword: str | None = None
    template_type: str | None = None
    pillar: str | None = None
    scheduled_date: str | None = None
    status: str = "planned"
    quality_score: int = 0
    seo_score: int = 0
    geo_score: int = 0
    brief_md: str | None = None
    outline_md: str | None = None
    research_md: str | None = None
    blog_content: str | None = None
    images_json: str | None = None
    linkedin_md: str | None = None
    twitter_md: str | None = None
    instagram_md: str | None = None
    youtube_md: str | None = None
    email_md: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class TaskLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    content_id: int | None = None
    task_name: str
    status: str = "pending"
    output: str | None = None
    error: str | None = None
    duration_seconds: float | None = None
    started_at: str | None = None
    finished_at: str | None = None


# ── Settings ─────────────────────────────────────────────────────


class AppSettings(BaseModel):
    gemini_api_key: str = ""
    openai_api_key: str = ""
    xai_api_key: str = ""
    scrapecreators_api_key: str = ""


# ── Pipeline Status ──────────────────────────────────────────────


class PipelineProgress(BaseModel):
    total: int
    completed: int
    in_progress: int
    pending: int
    failed: int
    current_step: str | None = None
