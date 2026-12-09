"""Database table definitions and API request/response schemas for RoleFlow.

SQLModel combines SQLAlchemy (database tables) and Pydantic (data validation),
so we can define our database tables and request/response shapes in one place.
"""

from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field as PydanticField, field_validator
from sqlmodel import Field, SQLModel


# Allowed workflow statuses for a tracked job application
ApplicationStatus = Literal["Drafted", "Applied", "Interviewing", "Offer"]


# ---------------------------------------------------------------------------
# Database Table Models (SQLite locally or PostgreSQL in production)
# ---------------------------------------------------------------------------


class User(SQLModel, table=True):
    """Registered RoleFlow user supporting Email/Password, Google OAuth, and Email OTP."""

    # Named "users" because "user" is a reserved keyword in PostgreSQL.
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    full_name: str = Field(default="")
    password_hash: Optional[str] = Field(default=None)
    auth_provider: str = Field(default="email")  # "email" | "google" | "otp"
    is_email_verified: bool = Field(default=False)
    otp_code_hash: Optional[str] = Field(default=None)
    otp_expires_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectItem(BaseModel):
    """A single user project stored inside UserProfile.projects_json."""

    name: str = ""
    role: str = ""
    tech_stack: str = ""
    description: str = ""


class WorkExperienceItem(BaseModel):
    """A work experience entry stored inside UserProfile.experiences_json."""

    job_title: str = ""
    description: str = ""


class UserProfile(SQLModel, table=True):
    """Stores the candidate's profile, skills, projects, and experience for AI matching."""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    full_name: str = Field(default="")
    headline: str = Field(default="")
    # Store skills and projects as JSON strings for cross-database compatibility (SQLite & PostgreSQL).
    skills_json: str = Field(default="[]")
    projects_json: str = Field(default="[]")
    experiences_json: str = Field(default="[]")
    resume_text: str = Field(default="")
    target_roles: str = Field(default="")


class JobApplication(SQLModel, table=True):
    """Stores each analyzed job posting, AI-generated outreach, ATS audit, and tailored resume."""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    company: str = Field(default="Target Company")
    role_title: str = Field(default="Target Role")
    job_description: str
    match_score: int
    summary: str
    missing_keywords_json: str = Field(default="[]")
    tailored_bullets_json: str = Field(default="[]")
    cold_email: str
    linkedin_note: str
    ats_resume_score: int = Field(default=0)
    ats_matched_keywords_json: str = Field(default="[]")
    ats_audit_notes_json: str = Field(default="[]")
    tailored_resume_json: str = Field(default="{}")
    status: str = Field(default="Drafted")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Authentication Schemas
# ---------------------------------------------------------------------------


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1] or len(cleaned) < 5:
        raise ValueError("Please enter a valid email address.")
    return cleaned


class RegisterRequest(BaseModel):
    """Payload for POST /api/auth/register."""

    full_name: str = PydanticField(..., min_length=1, max_length=120)
    email: str
    password: str

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name is required.")
        return cleaned

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return _normalize_email(value)


class LoginRequest(BaseModel):
    """Payload for POST /api/auth/login."""

    email: str
    password: str = PydanticField(..., min_length=1)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return _normalize_email(value)


class OtpRequestPayload(BaseModel):
    """Payload for POST /api/auth/otp/request."""

    email: str
    full_name: Optional[str] = None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return _normalize_email(value)


class OtpVerifyPayload(BaseModel):
    """Payload for POST /api/auth/otp/verify."""

    email: str
    otp: str = PydanticField(..., min_length=6, max_length=6)
    full_name: Optional[str] = None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("otp")
    @classmethod
    def validate_otp_digits(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.isdigit() or len(cleaned) != 6:
            raise ValueError("OTP must be a 6-digit number.")
        return cleaned


class DevGoogleLoginPayload(BaseModel):
    """Optional payload for local dev Google sign-in fallback when OAuth keys are unset."""

    email: str = "alex.rivera@gmail.com"
    full_name: str = "Alex Rivera"

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return _normalize_email(value)


class UserResponse(BaseModel):
    """Safe public representation of a User (never exposes password or OTP hashes)."""

    id: int
    email: str
    full_name: str
    auth_provider: str
    is_email_verified: bool
    created_at: datetime


class AuthResponse(BaseModel):
    """Returned after successful sign-in, registration, or OTP verification."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class AuthConfigResponse(BaseModel):
    """Tells the frontend which optional auth providers (Google OAuth, SMTP) are active."""

    google_enabled: bool
    smtp_enabled: bool
    environment: str


# ---------------------------------------------------------------------------
# Profile & Application Schemas
# ---------------------------------------------------------------------------


class UserProfileUpdate(BaseModel):
    """Payload for updating the user's profile via PUT /api/profile."""

    full_name: str = ""
    headline: str = ""
    skills: Optional[list[str]] = None
    skills_json: Optional[str] = None
    projects: Optional[list[ProjectItem]] = None
    projects_json: Optional[str] = None
    experiences: Optional[list[WorkExperienceItem]] = None
    experiences_json: Optional[str] = None
    resume_text: str = ""
    target_roles: str = ""


class UserProfileResponse(BaseModel):
    """Profile response returned by GET /api/profile and PUT /api/profile."""

    id: Optional[int] = None
    full_name: str
    headline: str
    skills: list[str]
    skills_json: str
    projects: list[ProjectItem]
    projects_json: str
    experiences: list[WorkExperienceItem]
    experiences_json: str
    resume_text: str
    target_roles: str


class AnalyzeRequest(BaseModel):
    """Payload for POST /api/analyze."""

    job_description: str = PydanticField(..., min_length=10, description="Full job description text")
    company: Optional[str] = None
    role_title: Optional[str] = None


class JobApplicationResponse(BaseModel):
    """Clean JSON representation of a saved JobApplication."""

    id: int
    company: str
    role_title: str
    job_description: str
    match_score: int
    summary: str
    missing_keywords: list[str]
    missing_keywords_json: str
    tailored_bullets: list[str]
    tailored_bullets_json: str
    cold_email: str
    linkedin_note: str
    ats_resume_score: int
    ats_matched_keywords: list[str]
    ats_audit_notes: list[str]
    tailored_resume: dict
    status: str
    created_at: datetime


class StatusUpdateRequest(BaseModel):
    """Payload for PATCH /api/applications/{app_id}/status."""

    status: ApplicationStatus
