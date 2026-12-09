"""FastAPI entry point for the RoleFlow backend.

Run locally from `C:\\RoleFlow\\backend` with:
    uvicorn main:app --reload
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from google.genai.errors import APIError
from pydantic import BaseModel
from sqlmodel import Session, select

from ai_service import AnalysisOutput, analyze_job_and_generate_outreach
from auth_service import (
    OTP_TTL_MINUTES,
    build_google_auth_url,
    create_access_token,
    create_oauth_state,
    enforce_password_rules,
    exchange_google_code_for_user,
    generate_otp_code,
    get_current_user,
    get_environment,
    get_frontend_url,
    hash_otp_code,
    hash_password,
    is_google_oauth_configured,
    is_otp_expired,
    is_smtp_configured,
    send_otp_email,
    user_to_response,
    verify_oauth_state,
    verify_otp_code,
    verify_password,
)
from database import create_db_and_tables, get_session
from pdf_service import build_ats_resume_pdf
from models import (
    AnalyzeRequest,
    AuthConfigResponse,
    AuthResponse,
    DevGoogleLoginPayload,
    JobApplication,
    JobApplicationResponse,
    LoginRequest,
    OtpRequestPayload,
    OtpVerifyPayload,
    ProjectItem,
    RegisterRequest,
    StatusUpdateRequest,
    User,
    UserProfile,
    UserProfileResponse,
    UserProfileUpdate,
    UserResponse,
    WorkExperienceItem,
)


# ---------------------------------------------------------------------------
# App Lifecycle & Middleware
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup tasks before serving requests (auto-create DB tables)."""
    create_db_and_tables()
    yield


app = FastAPI(
    title="RoleFlow API",
    description="Backend API for RoleFlow — Job-Hunt & Outreach Autopilot",
    version="0.2.0",
    lifespan=lifespan,
)

# Allow local Vite dev servers plus any deployed Vercel frontend origin via CORS_ORIGINS / FRONTEND_URL.
_default_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
_extra_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
_frontend_url = get_frontend_url()
allowed_origins = list(dict.fromkeys([*_default_origins, *_extra_origins, _frontend_url]))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------


def _safe_json_list(raw_json: str) -> list[str]:
    """Parse a JSON string into a list of strings, returning [] if invalid."""
    if not raw_json:
        return []
    try:
        data = json.loads(raw_json)
        if isinstance(data, list):
            return [str(item) for item in data]
    except json.JSONDecodeError:
        pass
    return []


def _safe_json_dict(raw_json: str | None) -> dict:
    """Parse a JSON string into a dict, returning {} if invalid."""
    if not raw_json:
        return {}
    try:
        data = json.loads(raw_json)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return {}


def _safe_projects_list(raw_json: str | None) -> list[ProjectItem]:
    """Parse a JSON string into a list of ProjectItem records."""
    if not raw_json:
        return []
    try:
        data = json.loads(raw_json)
        if isinstance(data, list):
            result: list[ProjectItem] = []
            for item in data:
                if isinstance(item, dict):
                    result.append(ProjectItem.model_validate(item))
            return result
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _safe_experiences_list(raw_json: str | None) -> list[WorkExperienceItem]:
    """Parse a JSON string into a list of work experience records."""
    if not raw_json:
        return []
    try:
        data = json.loads(raw_json)
        if isinstance(data, list):
            return [
                WorkExperienceItem.model_validate(item)
                for item in data
                if isinstance(item, dict)
            ]
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _profile_to_response(
    profile: UserProfile | None,
    fallback_name: str = "",
) -> UserProfileResponse:
    """Convert a UserProfile DB row (or None) into the API response shape."""
    if profile is None:
        return UserProfileResponse(
            id=None,
            full_name=fallback_name,
            headline="",
            skills=[],
            skills_json="[]",
            projects=[],
            projects_json="[]",
            experiences=[],
            experiences_json="[]",
            resume_text="",
            target_roles="",
        )
    projects_json = getattr(profile, "projects_json", "[]") or "[]"
    experiences_json = getattr(profile, "experiences_json", "[]") or "[]"
    return UserProfileResponse(
        id=profile.id,
        full_name=profile.full_name,
        headline=profile.headline,
        skills=_safe_json_list(profile.skills_json),
        skills_json=profile.skills_json,
        projects=_safe_projects_list(projects_json),
        projects_json=projects_json,
        experiences=_safe_experiences_list(experiences_json),
        experiences_json=experiences_json,
        resume_text=profile.resume_text,
        target_roles=profile.target_roles,
    )


def _application_to_response(app_row: JobApplication) -> JobApplicationResponse:
    """Convert a JobApplication DB row into the API response shape."""
    return JobApplicationResponse(
        id=app_row.id,
        company=app_row.company,
        role_title=app_row.role_title,
        job_description=app_row.job_description,
        match_score=app_row.match_score,
        summary=app_row.summary,
        missing_keywords=_safe_json_list(app_row.missing_keywords_json),
        missing_keywords_json=app_row.missing_keywords_json,
        tailored_bullets=_safe_json_list(app_row.tailored_bullets_json),
        tailored_bullets_json=app_row.tailored_bullets_json,
        cold_email=app_row.cold_email,
        linkedin_note=app_row.linkedin_note,
        ats_resume_score=getattr(app_row, "ats_resume_score", 0) or 0,
        ats_matched_keywords=_safe_json_list(getattr(app_row, "ats_matched_keywords_json", "[]")),
        ats_audit_notes=_safe_json_list(getattr(app_row, "ats_audit_notes_json", "[]")),
        tailored_resume=_safe_json_dict(getattr(app_row, "tailored_resume_json", "{}")),
        status=app_row.status,
        created_at=app_row.created_at,
    )


def _find_or_create_google_user(session: Session, email: str, full_name: str) -> User:
    """Look up an existing user by email or create a verified Google user."""
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=None,
            auth_provider="google",
            is_email_verified=True,
        )
        session.add(user)
    else:
        user.is_email_verified = True
        if not user.full_name and full_name:
            user.full_name = full_name
        session.add(user)

    session.commit()
    session.refresh(user)
    return user


class AnalyzeResponse(BaseModel):
    """Response returned by POST /api/analyze (saved record ID + analysis)."""

    id: int
    company: str
    role_title: str
    status: str
    created_at: datetime
    analysis: AnalysisOutput


# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------


@app.get("/")
def health_check():
    """Simple health check endpoint to verify the server is running."""
    return {"status": "RoleFlow backend is running!"}


# ---------------------------------------------------------------------------
# Authentication Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/auth/config", response_model=AuthConfigResponse)
def get_auth_config():
    """Expose non-secret auth capabilities so the frontend knows what providers are enabled."""
    return AuthConfigResponse(
        google_enabled=is_google_oauth_configured(),
        smtp_enabled=is_smtp_configured(),
        environment=get_environment(),
    )


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register_with_email(
    payload: RegisterRequest,
    session: Session = Depends(get_session),
):
    """Register a new user with email + password after enforcing password rules."""
    enforce_password_rules(payload.password)

    existing = session.exec(select(User).where(User.email == payload.email)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Try signing in instead.",
        )

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        auth_provider="email",
        is_email_verified=False,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=user_to_response(user))


@app.post("/api/auth/login", response_model=AuthResponse)
def login_with_email(
    payload: LoginRequest,
    session: Session = Depends(get_session),
):
    """Sign in an existing user using email and password."""
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"This account uses {user.auth_provider.upper()} sign-in and does not have a "
                "password yet. Use Continue with Google or Email OTP instead."
            ),
        )

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=user_to_response(user))


@app.post("/api/auth/otp/request")
def request_email_otp(
    payload: OtpRequestPayload,
    session: Session = Depends(get_session),
):
    """Generate a 6-digit OTP, store its hash + expiry, and email it (or return a local dev hint)."""
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if user is None:
        user = User(
            email=payload.email,
            full_name=(payload.full_name or "").strip() or payload.email.split("@")[0],
            password_hash=None,
            auth_provider="otp",
            is_email_verified=False,
        )

    otp_code = generate_otp_code()
    user.otp_code_hash = hash_otp_code(payload.email, otp_code)
    user.otp_expires_at = datetime.now(timezone.utc) + timedelta(minutes=OTP_TTL_MINUTES)
    session.add(user)
    session.commit()

    sent_via_smtp, dev_otp = send_otp_email(payload.email, otp_code)
    response: dict = {
        "sent": True,
        "delivery": "smtp" if sent_via_smtp else "dev_fallback",
        "expires_in_minutes": OTP_TTL_MINUTES,
        "message": (
            f"We sent a 6-digit code to {payload.email}."
            if sent_via_smtp
            else "SMTP is not configured locally — use the dev verification code below to test."
        ),
    }
    if dev_otp is not None:
        response["dev_otp"] = dev_otp
    return response


@app.post("/api/auth/otp/verify", response_model=AuthResponse)
def verify_email_otp(
    payload: OtpVerifyPayload,
    session: Session = Depends(get_session),
):
    """Verify a 6-digit OTP code, mark email verified, and return a signed session token."""
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if user is None or not user.otp_code_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active verification code found for this email. Request a new code first.",
        )

    if is_otp_expired(user.otp_expires_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This verification code has expired. Please request a new 6-digit code.",
        )

    if not verify_otp_code(payload.email, payload.otp, user.otp_code_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect 6-digit code. Please double-check and try again.",
        )

    user.is_email_verified = True
    user.otp_code_hash = None
    user.otp_expires_at = None
    if payload.full_name and payload.full_name.strip() and not user.full_name:
        user.full_name = payload.full_name.strip()

    session.add(user)
    session.commit()
    session.refresh(user)

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=user_to_response(user))


@app.get("/api/auth/google/login")
def google_oauth_login():
    """Redirect the browser to Google's OAuth 2.0 consent screen."""
    if not is_google_oauth_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google OAuth is not configured yet. Add GOOGLE_CLIENT_ID and "
                "GOOGLE_CLIENT_SECRET to backend/.env to enable real Google Sign-In."
            ),
        )
    state = create_oauth_state()
    return RedirectResponse(url=build_google_auth_url(state))


@app.get("/api/auth/google/callback")
def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    session: Session = Depends(get_session),
):
    """Handle Google's OAuth redirect, create/fetch the User, and redirect back with a token."""
    frontend_url = get_frontend_url()
    if error:
        return RedirectResponse(url=f"{frontend_url}/#{urlencode({'auth_error': error})}")

    if not code or not state or not verify_oauth_state(state):
        return RedirectResponse(
            url=f"{frontend_url}/#{urlencode({'auth_error': 'Invalid or expired Google sign-in state.'})}"
        )

    try:
        google_user = exchange_google_code_for_user(code)
    except HTTPException as exc:
        return RedirectResponse(
            url=f"{frontend_url}/#{urlencode({'auth_error': str(exc.detail)})}"
        )

    user = _find_or_create_google_user(
        session=session,
        email=google_user["email"],
        full_name=google_user["full_name"],
    )
    token = create_access_token(user)
    # Pass token in URL hash fragment so it stays client-side and out of server logs.
    return RedirectResponse(url=f"{frontend_url}/#{urlencode({'auth_token': token})}")


@app.post("/api/auth/google/dev", response_model=AuthResponse)
def google_oauth_dev_fallback(
    payload: DevGoogleLoginPayload | None = None,
    session: Session = Depends(get_session),
):
    """Local-dev-only Google sign-in fallback when GOOGLE_CLIENT_ID isn't configured yet."""
    if get_environment() == "production" or is_google_oauth_configured():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Dev Google fallback is disabled when Google OAuth is configured or in production.",
        )

    info = payload or DevGoogleLoginPayload()
    user = _find_or_create_google_user(session=session, email=info.email, full_name=info.full_name)
    token = create_access_token(user)
    return AuthResponse(access_token=token, user=user_to_response(user))


@app.get("/api/auth/me", response_model=UserResponse)
def get_signed_in_user(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's account details."""
    return user_to_response(current_user)


# ---------------------------------------------------------------------------
# User-Scoped Profile, Analysis, and Application Tracker Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/profile", response_model=UserProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Fetch the signed-in user's profile (returns an empty template if none is saved yet)."""
    profile = session.exec(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).first()
    return _profile_to_response(profile, fallback_name=current_user.full_name)


@app.put("/api/profile", response_model=UserProfileResponse)
def upsert_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Create or update the signed-in user's profile in the database."""
    if payload.skills is not None:
        cleaned_skills = [s.strip() for s in payload.skills if s.strip()]
        skills_json_str = json.dumps(cleaned_skills)
    elif payload.skills_json is not None:
        parsed = _safe_json_list(payload.skills_json)
        skills_json_str = json.dumps(parsed)
    else:
        skills_json_str = "[]"

    if payload.projects is not None:
        cleaned_projects = [
            {
                "name": p.name.strip(),
                "role": p.role.strip(),
                "tech_stack": p.tech_stack.strip(),
                "description": p.description.strip(),
            }
            for p in payload.projects
            if any(v.strip() for v in (p.name, p.role, p.tech_stack, p.description))
        ]
        projects_json_str = json.dumps(cleaned_projects)
    elif payload.projects_json is not None:
        parsed_projects = _safe_projects_list(payload.projects_json)
        projects_json_str = json.dumps([p.model_dump() for p in parsed_projects])
    else:
        projects_json_str = "[]"

    if payload.experiences is not None:
        cleaned_experiences = [
            {"job_title": experience.job_title.strip(), "description": experience.description.strip()}
            for experience in payload.experiences
            if experience.job_title.strip() or experience.description.strip()
        ]
        experiences_json_str = json.dumps(cleaned_experiences)
    elif payload.experiences_json is not None:
        parsed_experiences = _safe_experiences_list(payload.experiences_json)
        experiences_json_str = json.dumps([experience.model_dump() for experience in parsed_experiences])
    else:
        experiences_json_str = None

    profile = session.exec(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).first()
    if profile is None:
        profile = UserProfile(
            user_id=current_user.id,
            full_name=payload.full_name,
            headline=payload.headline,
            skills_json=skills_json_str,
            projects_json=projects_json_str,
            experiences_json=experiences_json_str or "[]",
            resume_text=payload.resume_text,
            target_roles=payload.target_roles,
        )
        session.add(profile)
    else:
        profile.full_name = payload.full_name
        profile.headline = payload.headline
        profile.skills_json = skills_json_str
        profile.projects_json = projects_json_str
        if experiences_json_str is not None:
            profile.experiences_json = experiences_json_str
        profile.resume_text = payload.resume_text
        profile.target_roles = payload.target_roles
        session.add(profile)

    session.commit()
    session.refresh(profile)
    return _profile_to_response(profile)


@app.post("/api/analyze", response_model=AnalyzeResponse, status_code=status.HTTP_201_CREATED)
def analyze_job(
    payload: AnalyzeRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Analyze a job description against the user's profile, save to DB, and return it."""
    profile = session.exec(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).first()
    try:
        analysis = analyze_job_and_generate_outreach(
            job_description=payload.job_description,
            profile=profile,
            user_email=current_user.email,
        )
    except APIError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"The AI provider could not generate an analysis: {error}",
        ) from error

    company = (payload.company or "").strip() or "Target Company"
    role_title = (payload.role_title or "").strip() or "Target Role"

    application = JobApplication(
        user_id=current_user.id,
        company=company,
        role_title=role_title,
        job_description=payload.job_description,
        match_score=analysis.match_score,
        summary=analysis.summary,
        missing_keywords_json=json.dumps(analysis.missing_keywords),
        tailored_bullets_json=json.dumps(analysis.tailored_bullets),
        cold_email=analysis.cold_email,
        linkedin_note=analysis.linkedin_note,
        ats_resume_score=analysis.ats_resume_score,
        ats_matched_keywords_json=json.dumps(analysis.ats_matched_keywords),
        ats_audit_notes_json=json.dumps(analysis.ats_audit_notes),
        tailored_resume_json=analysis.tailored_resume.model_dump_json(),
        status="Drafted",
    )
    session.add(application)
    session.commit()
    session.refresh(application)

    return AnalyzeResponse(
        id=application.id,
        company=application.company,
        role_title=application.role_title,
        status=application.status,
        created_at=application.created_at,
        analysis=analysis,
    )


@app.get("/api/applications", response_model=list[JobApplicationResponse])
def list_applications(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Return all saved job applications for the signed-in user, ordered newest first."""
    statement = (
        select(JobApplication)
        .where(JobApplication.user_id == current_user.id)
        .order_by(JobApplication.created_at.desc(), JobApplication.id.desc())
    )
    applications = session.exec(statement).all()
    return [_application_to_response(app_row) for app_row in applications]


@app.patch("/api/applications/{app_id}/status", response_model=JobApplicationResponse)
def update_application_status(
    app_id: int,
    payload: StatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Update the status of a saved job application owned by the signed-in user."""
    application = session.exec(
        select(JobApplication).where(
            JobApplication.id == app_id,
            JobApplication.user_id == current_user.id,
        )
    ).first()
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job application with id={app_id} was not found.",
        )

    application.status = payload.status
    session.add(application)
    session.commit()
    session.refresh(application)
    return _application_to_response(application)


@app.get("/api/applications/{app_id}/resume-pdf")
def download_ats_resume_pdf(
    app_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Generate and return a clean, single-column ATS-parseable PDF resume."""
    application = session.exec(
        select(JobApplication).where(
            JobApplication.id == app_id,
            JobApplication.user_id == current_user.id,
        )
    ).first()
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job application with id={app_id} was not found.",
        )

    profile = session.exec(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).first()
    pdf_bytes, filename = build_ats_resume_pdf(
        application=application,
        profile=profile,
        user_email=current_user.email,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.delete("/api/applications/{app_id}")
def delete_application(
    app_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Delete a saved job application owned by the signed-in user."""
    application = session.exec(
        select(JobApplication).where(
            JobApplication.id == app_id,
            JobApplication.user_id == current_user.id,
        )
    ).first()
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job application with id={app_id} was not found.",
        )

    session.delete(application)
    session.commit()
    return {"deleted": True, "id": app_id}
