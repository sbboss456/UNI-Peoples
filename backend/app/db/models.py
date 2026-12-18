"""Pydantic schemas and constants for the University Student Networking & Outreach Agent."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class DegreeLevel(str, Enum):
    BACHELORS = "Bachelor's"
    MASTERS = "Master's"
    PHD = "PhD"


class StudentStatus(str, Enum):
    OFFICIAL_AMBASSADOR = "Official Ambassador"
    CURRENT_STUDENT = "Current Student"
    RECENT_ALUMNI = "Recent Alumni"
    COMMUNITY_POSTER = "Community Poster"
    UNKNOWN = "Unknown"


class VerificationStatus(str, Enum):
    VERIFIED = "Verified"
    PARTIALLY_VERIFIED = "Partially Verified"
    UNVERIFIED = "Unverified"


class OutreachStatus(str, Enum):
    NOT_CONTACTED = "Not Contacted"
    REVIEWED = "Reviewed"
    READY_TO_CONTACT = "Ready to Contact"
    CONTACTED = "Contacted"
    REPLIED = "Replied"
    NO_RESPONSE = "No Response"
    NOT_INTERESTED = "Not Interested"
    ARCHIVED = "Archived"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


EXPORT_COLUMNS: list[str] = [
    "Lead ID",
    "Name / Username",
    "University",
    "Program / Degree",
    "Status",
    "Platform",
    "Public Profile or Post URL",
    "Public Context / Bio Snippet",
    "Match Score (1-10)",
    "Drafted Outreach Message",
    "Outreach Status",
]


# --- Universities & Programs ---

class UniversityCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    country: str = Field(default="Germany", min_length=2, max_length=100)
    aliases: list[str] = Field(default_factory=list)
    official_domain: str = Field(default="", max_length=200)
    ambassador_urls: list[str] = Field(default_factory=list)
    subreddits: list[str] = Field(default_factory=list)


class UniversityUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    country: str | None = Field(default=None, min_length=2, max_length=100)
    aliases: list[str] | None = None
    official_domain: str | None = Field(default=None, max_length=200)
    ambassador_urls: list[str] | None = None
    subreddits: list[str] | None = None


class UniversityOut(BaseModel):
    id: str
    name: str
    country: str
    aliases: list[str]
    official_domain: str
    ambassador_urls: list[str]
    subreddits: list[str]
    created_at: str
    updated_at: str


class ProgramCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    degree_level: DegreeLevel = DegreeLevel.MASTERS
    department_keywords: list[str] = Field(default_factory=list)


class ProgramUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    degree_level: DegreeLevel | None = None
    department_keywords: list[str] | None = None


class ProgramOut(BaseModel):
    id: str
    name: str
    degree_level: str
    department_keywords: list[str]
    created_at: str


# --- Research Configurations ---

class ResearchConfigCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    target_country: str = Field(default="Germany", min_length=2, max_length=100)
    university_ids: list[str] = Field(..., min_length=1)
    program_ids: list[str] = Field(..., min_length=1)
    degree_level: DegreeLevel = DegreeLevel.MASTERS
    undergrad_field: str = Field(default="", max_length=200)
    home_country: str = Field(default="", max_length=120)
    research_interests: str = Field(default="", max_length=500)
    application_year: str = Field(default="", max_length=20)
    max_results_per_university: int = Field(default=20, ge=1, le=100)
    min_match_score: int = Field(default=5, ge=1, le=10)
    enabled_platforms: list[str] = Field(
        default_factory=lambda: [
            "linkedin",
            "ambassador",
            "reddit",
            "youtube_instagram",
            "github_portfolio",
        ]
    )


class ResearchConfigOut(BaseModel):
    id: str
    name: str
    target_country: str
    university_ids: list[str]
    program_ids: list[str]
    degree_level: str
    undergrad_field: str
    home_country: str
    research_interests: str
    application_year: str
    max_results_per_university: int
    min_match_score: int
    enabled_platforms: list[str]
    created_at: str
    updated_at: str


# --- Research Execution ---

class StartResearchRequest(BaseModel):
    project_name: str | None = Field(default=None, max_length=200)
    config_id: str | None = None
    config: ResearchConfigCreate | None = None
    save_config: bool = False


class SearchTaskOut(BaseModel):
    id: str
    job_id: str
    university_id: str
    university_name: str
    program_name: str
    platform: str
    provider_name: str
    query_text: str
    intent_label: str
    priority: int
    status: str
    result_count: int
    error_message: str
    executed_at: str | None


class JobLogOut(BaseModel):
    id: int
    job_id: str
    level: str
    stage: str
    message: str
    created_at: str


class ResearchJobOut(BaseModel):
    id: str
    project_name: str
    config_id: str | None
    config_snapshot: dict[str, Any]
    status: str
    current_stage: str
    current_message: str
    total_queries: int
    completed_queries: int
    failed_queries: int
    raw_results_count: int
    verified_count: int
    leads_created_count: int
    error_summary: str
    started_at: str | None
    completed_at: str | None
    created_at: str
    updated_at: str


# --- Leads ---

class LeadSourceOut(BaseModel):
    id: str
    lead_id: str
    platform: str
    provider_name: str
    source_url: str
    search_query: str
    evidence_snippet: str
    publication_date: str
    discovered_at: str


class ScoreBreakdown(BaseModel):
    university_match: int = Field(ge=0, le=2)
    program_match: int = Field(ge=0, le=3)
    status_match: int = Field(ge=0, le=2)
    activity_match: int = Field(ge=0, le=2)
    prospective_info_match: int = Field(ge=0, le=1)


class VerificationDetails(BaseModel):
    mentions_target_university: bool = False
    program_identifiable: bool = False
    current_or_recent_student: bool = False
    reasonably_recent: bool = False
    provides_prospective_info: bool = False
    sufficient_connection_evidence: bool = False
    notes: str = ""


class LeadOut(BaseModel):
    id: str
    lead_code: str
    job_id: str
    name_or_username: str
    university: str
    program_degree: str
    status: str
    platform: str
    profile_url: str
    public_context_snippet: str
    verification_status: str
    verification_details: dict[str, Any]
    match_score: int
    score_breakdown: dict[str, Any]
    match_reason: str
    drafted_outreach_message: str
    outreach_needs_review: bool
    outreach_status: str
    possible_duplicate_of: str | None
    duplicate_confidence: str
    discovered_at: str
    publication_date: str
    updated_at: str
    sources: list[LeadSourceOut] = Field(default_factory=list)


class LeadUpdateRequest(BaseModel):
    drafted_outreach_message: str | None = None
    outreach_status: OutreachStatus | None = None
    outreach_needs_review: bool | None = None
    verification_status: VerificationStatus | None = None


class MergeDuplicateRequest(BaseModel):
    target_lead_id: str


# --- Dashboard & Privacy ---

class DashboardOverviewOut(BaseModel):
    total_leads: int
    verified_leads: int
    partially_verified_leads: int
    unverified_leads: int
    official_ambassadors: int
    current_students: int
    recent_alumni: int
    community_posters: int
    average_match_score: float
    leads_not_contacted: int
    messages_drafted: int
    total_projects: int
    active_jobs: int
    possible_duplicates: int


class GdprReviewCreate(BaseModel):
    purpose: str = Field(..., min_length=5, max_length=1000)
    lawful_basis: str = Field(..., min_length=3, max_length=200)
    balancing_test_notes: str = Field(..., min_length=5, max_length=2000)
    legal_review_completed: bool = False
    reviewer_name: str = Field(default="", max_length=120)


class GdprReviewOut(BaseModel):
    id: str
    purpose: str
    lawful_basis: str
    balancing_test_notes: str
    legal_review_completed: bool
    reviewer_name: str
    created_at: str
