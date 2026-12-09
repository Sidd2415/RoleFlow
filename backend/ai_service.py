"""AI analysis, self-checking ATS resume generator, and outreach service for RoleFlow.

Uses the official `google-genai` SDK with Gemini's structured JSON output when
`GEMINI_API_KEY` is configured. Safely falls back to realistic mock data when no key is set.
"""

import json
import os
from pathlib import Path
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel, Field

from models import ProjectItem, UserProfile, WorkExperienceItem

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"
FALLBACK_GEMINI_MODELS = (
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
)
GEMINI_TIMEOUT_MS = 22000


class TailoredProjectSection(BaseModel):
    """A candidate project tailored with impact-driven, ATS-friendly bullets."""

    name: str = Field(..., description="Project title.")
    role: str = Field(default="", description="Candidate's role on the project.")
    tech_stack: str = Field(default="", description="Technologies/tools used.")
    bullets: list[str] = Field(
        default_factory=list,
        description="2-3 concise action-oriented ATS bullets grounded in the project.",
    )


class TailoredResume(BaseModel):
    """Structured single-column ATS resume payload generated from profile + projects."""

    header_name: str = Field(..., description="Candidate full name.")
    header_headline: str = Field(..., description="Target role or headline.")
    contact_line: str = Field(..., description="Clean single-line contact/target info.")
    professional_summary: str = Field(
        ...,
        description="3-4 sentence ATS-friendly summary tailored to the target job.",
    )
    skills_list: list[str] = Field(
        default_factory=list,
        description="Ordered list of relevant skills matching the role.",
    )
    project_sections: list[TailoredProjectSection] = Field(
        default_factory=list,
        description="Projects tailored to highlight relevant impact for the job.",
    )
    experience_highlights: list[str] = Field(
        default_factory=list,
        description="Tailored experience bullets grounded in the candidate's resume_text.",
    )
    education_or_certifications: list[str] = Field(
        default_factory=list,
        description="Education or certifications present in resume_text (empty if none).",
    )


class AnalysisOutput(BaseModel):
    """Structured analysis, outreach, tailored resume, and ATS self-check audit."""

    match_score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Estimated percentage fit between the candidate and job (0-100).",
    )
    summary: str = Field(
        ...,
        description="Concise 2-3 sentence summary of fit, strengths, and gaps.",
    )
    missing_keywords: list[str] = Field(
        default_factory=list,
        description="Important skills or keywords from the job description missing from the profile.",
    )
    tailored_bullets: list[str] = Field(
        default_factory=list,
        description="3-5 tailored resume bullet points aligned with the target role.",
    )
    cold_email: str = Field(
        ...,
        description="Ready-to-send cold outreach email to a hiring manager or recruiter.",
    )
    linkedin_note: str = Field(
        ...,
        description="Short LinkedIn connection note (under 300 characters).",
    )
    ats_resume_score: int = Field(
        default=75,
        ge=0,
        le=100,
        description="Self-check ATS compatibility and keyword coverage score (0-100).",
    )
    ats_matched_keywords: list[str] = Field(
        default_factory=list,
        description="Job description keywords successfully covered in the tailored resume.",
    )
    ats_audit_notes: list[str] = Field(
        default_factory=list,
        description="Concise ATS quality audit findings and refinement notes.",
    )
    tailored_resume: TailoredResume


class AtsRefinementOutput(BaseModel):
    """Targeted second-pass refinement when initial ats_resume_score < 80."""

    ats_resume_score: int = Field(..., ge=0, le=100)
    ats_matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    ats_audit_notes: list[str] = Field(default_factory=list)
    tailored_bullets: list[str] = Field(default_factory=list)
    tailored_resume: TailoredResume


def _parse_skills(profile: UserProfile | None) -> list[str]:
    """Safely convert UserProfile.skills_json into a Python list of strings."""
    if profile is None or not profile.skills_json:
        return []
    try:
        parsed = json.loads(profile.skills_json)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return []


def _parse_projects(profile: UserProfile | None) -> list[ProjectItem]:
    """Safely convert UserProfile.projects_json into validated ProjectItem objects."""
    if profile is None or not getattr(profile, "projects_json", None):
        return []
    try:
        parsed = json.loads(profile.projects_json)
        if isinstance(parsed, list):
            projects: list[ProjectItem] = []
            for item in parsed:
                if isinstance(item, dict) and any(str(v).strip() for v in item.values()):
                    projects.append(ProjectItem.model_validate(item))
            return projects
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _parse_experiences(profile: UserProfile | None) -> list[WorkExperienceItem]:
    """Safely convert UserProfile.experiences_json into validated work history."""
    if profile is None or not getattr(profile, "experiences_json", None):
        return []
    try:
        parsed = json.loads(profile.experiences_json)
        if isinstance(parsed, list):
            return [
                WorkExperienceItem.model_validate(item)
                for item in parsed
                if isinstance(item, dict) and any(str(value).strip() for value in item.values())
            ]
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _build_mock_analysis(
    job_description: str,
    profile: UserProfile | None,
    user_email: str = "",
) -> AnalysisOutput:
    """Generate a realistic structured fallback when GEMINI_API_KEY is not configured."""
    candidate_name = (profile.full_name.strip() if profile and profile.full_name else "") or "Candidate"
    candidate_headline = (
        profile.headline.strip() if profile and profile.headline else ""
    ) or "Software Engineer"
    skills = _parse_skills(profile)
    projects = _parse_projects(profile)
    experiences = _parse_experiences(profile)

    jd_lower = job_description.lower()
    common_keywords = [
        "Python",
        "FastAPI",
        "SQL",
        "React",
        "TypeScript",
        "Docker",
        "AWS",
        "REST API",
        "Git",
        "CI/CD",
        "Tailwind CSS",
        "PostgreSQL",
    ]
    jd_keywords = [kw for kw in common_keywords if kw.lower() in jd_lower]
    profile_blob = " ".join(
        [
            " ".join(skills),
            profile.resume_text if profile else "",
            " ".join(f"{p.name} {p.tech_stack} {p.description}" for p in projects),
            " ".join(f"{experience.job_title} {experience.description}" for experience in experiences),
        ]
    ).lower()

    matched = [kw for kw in jd_keywords if kw.lower() in profile_blob]
    missing = [kw for kw in jd_keywords if kw.lower() not in profile_blob]

    if not matched and skills:
        matched = skills[:4]
    if not missing:
        missing = ["System Design", "Automated Testing", "Observability"]

    if jd_keywords:
        score = min(92, max(58, 60 + int((len(matched) / len(jd_keywords)) * 30)))
    elif skills or projects or experiences:
        score = 78
    else:
        score = 68

    skills_preview = ", ".join(skills[:4]) if skills else "software engineering and problem-solving"
    tailored_bullets = [
        f"Engineered full-stack workflows and REST APIs using {skills_preview}, improving reliability and response clarity.",
        "Translated product requirements into clean, modular components with strong input validation and test coverage.",
        "Collaborated across iterative releases to optimize database queries, error handling, and end-user responsiveness.",
    ]

    project_sections = [
        TailoredProjectSection(
            name=proj.name or "Featured Project",
            role=proj.role or "Builder",
            tech_stack=proj.tech_stack or skills_preview,
            bullets=[
                proj.description.strip()
                or f"Designed and shipped {proj.name or 'the application'} using {proj.tech_stack or skills_preview}."
            ],
        )
        for proj in projects
    ]

    ats_score = min(94, max(72, score + 6))
    audit_notes = [
        "Single-column layout with standard section headings passes ATS text extraction.",
        f"Matched {len(matched)} key role keywords across skills and project highlights.",
    ]
    if ats_score < 80:
        refined_score = min(88, ats_score + 9)
        audit_notes.append(
            f"Auto-refined initial bullets ({ats_score}/100 -> {refined_score}/100) to strengthen action verbs and keyword placement."
        )
        ats_score = refined_score

    tailored_resume = TailoredResume(
        header_name=candidate_name,
        header_headline=candidate_headline,
        contact_line=" | ".join(
            part for part in [user_email.strip(), profile.target_roles.strip() if profile else ""] if part
        )
        or "Available for interviews",
        professional_summary=(
            f"{candidate_headline} experienced in {skills_preview}. "
            f"Proven track record delivering maintainable applications and user-centric features."
        ),
        skills_list=skills or ["Python", "FastAPI", "SQL", "React"],
        project_sections=project_sections,
        experience_highlights=tailored_bullets,
        education_or_certifications=[],
    )

    return AnalysisOutput(
        match_score=score,
        summary=(
            f"[Mock Mode - No GEMINI_API_KEY set] {candidate_name} ({candidate_headline}) "
            f"shows solid alignment based on {skills_preview}. "
            f"Highlighting measurable project impact and addressing keywords like "
            f"{', '.join(missing[:2])} will strengthen the application."
        ),
        missing_keywords=missing[:5],
        tailored_bullets=tailored_bullets,
        cold_email=(
            f"Subject: {candidate_headline} excited about your open role\n\n"
            f"Hi Hiring Team,\n\n"
            f"I noticed your job posting and was excited to see the focus on clean engineering "
            f"and shipping user-facing features. With experience in {skills_preview}, "
            f"I would love to bring that energy to your team.\n\n"
            f"Would you be open to a quick 15-minute chat this week?\n\n"
            f"Best,\n{candidate_name}"
        ),
        linkedin_note=(
            f"Hi! I'm {candidate_name}, a {candidate_headline} with experience in "
            f"{skills_preview}. I just applied to your team's open role and would love to connect!"
        )[:300],
        ats_resume_score=ats_score,
        ats_matched_keywords=matched[:8],
        ats_audit_notes=audit_notes,
        tailored_resume=tailored_resume,
    )


def _format_profile_context(profile: UserProfile | None, user_email: str = "") -> str:
    """Serialize profile, skills, projects, and resume text into a clear LLM prompt block."""
    if not profile:
        return (
            f"Email: {user_email or 'Not provided'}\n"
            "No candidate profile provided yet. Give honest general tailoring without inventing facts."
        )

    skills = _parse_skills(profile)
    projects = _parse_projects(profile)
    experiences = _parse_experiences(profile)
    if projects:
        project_lines = []
        for idx, proj in enumerate(projects, start=1):
            project_lines.append(
                f"{idx}. {proj.name or 'Untitled Project'} | Role: {proj.role or 'Contributor'} | "
                f"Tech Stack: {proj.tech_stack or 'Not specified'}\n"
                f"   Description/Impact: {proj.description or 'Not provided'}"
            )
        projects_block = "\n".join(project_lines)
    else:
        projects_block = "No structured projects added yet."

    if experiences:
        experience_block = "\n".join(
            f"{idx}. {experience.job_title or 'Untitled Role'}\n"
            f"   Description: {experience.description or 'Not provided'}"
            for idx, experience in enumerate(experiences, start=1)
        )
    else:
        experience_block = "No structured work experience added yet."

    return (
        f"Full Name: {profile.full_name or 'Not provided'}\n"
        f"Email: {user_email or 'Not provided'}\n"
        f"Headline: {profile.headline or 'Not provided'}\n"
        f"Target Roles: {profile.target_roles or 'Not provided'}\n"
        f"Skills: {', '.join(skills) if skills else 'Not provided'}\n"
        f"Projects:\n{projects_block}\n\n"
        f"Work Experience:\n{experience_block}\n\n"
        f"Resume / Background:\n{profile.resume_text or 'Not provided'}"
    )


def _build_prompt(
    job_description: str,
    profile: UserProfile | None,
    user_email: str = "",
) -> str:
    """Create the main prompt for analysis, outreach, tailored resume, and ATS self-check."""
    profile_section = _format_profile_context(profile, user_email=user_email)
    return (
        "You are an expert career coach, technical recruiter, and ATS resume auditor.\n"
        "Analyze how well the candidate matches the job description below, generate tailored outreach, "
        "draft a single-column ATS-optimized resume grounded strictly in the candidate's real profile "
        "and projects, and run a self-check ATS audit.\n\n"
        "Strict Grounding Rules:\n"
        "- NEVER invent fake employers, degrees, metrics, or skills the candidate does not have.\n"
        "- Reframe and spotlight the candidate's real skills, projects, and experience using terminology "
        "from the job description where genuinely accurate.\n\n"
        "Output Requirements:\n"
        "- match_score: integer 0-100 reflecting realistic candidate-to-job fit.\n"
        "- summary: 2-3 concise, honest sentences about strengths and gaps.\n"
        "- missing_keywords: 3-7 concrete skills/tools in the job description missing from the profile.\n"
        "- tailored_bullets: 3-5 strong action-oriented resume bullets aligned to this role.\n"
        "- cold_email: concise, polite outreach email with a Subject line.\n"
        "- linkedin_note: warm connection note strictly under 300 characters.\n"
        "- tailored_resume: complete ATS resume structure with header_name, header_headline, contact_line, "
        "professional_summary (3-4 sentences), ordered skills_list, project_sections (tailored bullets for "
        "each saved project), experience_highlights, and education_or_certifications (only if present in background).\n"
        "- ats_resume_score: integer 0-100 rating how well the drafted tailored_resume passes ATS parsing "
        "and keyword coverage for this job description.\n"
        "- ats_matched_keywords: concrete keywords from the job description present in tailored_resume.\n"
        "- ats_audit_notes: 2-4 crisp bullet observations from your ATS audit.\n\n"
        f"=== CANDIDATE PROFILE ===\n{profile_section}\n\n"
        f"=== JOB DESCRIPTION ===\n{job_description.strip()}"
    )


def _build_refinement_prompt(
    job_description: str,
    profile: UserProfile | None,
    initial: AnalysisOutput,
    user_email: str = "",
) -> str:
    """Ask Gemini to strengthen weak bullets when the initial ATS score is under 80."""
    profile_section = _format_profile_context(profile, user_email=user_email)
    return (
        "You are an ATS Resume Auditor performing a targeted second-pass refinement.\n"
        f"The initial drafted resume scored {initial.ats_resume_score}/100 against the target job.\n"
        "Strengthen weak or generic bullets in `tailored_bullets` and `tailored_resume` by:\n"
        "1. Using stronger action verbs and clearer impact framing.\n"
        "2. Incorporating relevant keywords from the job description ONLY where supported by the candidate's "
        "real skills, projects, or background (never fabricate experience or fake numbers).\n"
        "3. Re-evaluating `ats_resume_score`, `ats_matched_keywords`, `missing_keywords`, and `ats_audit_notes`.\n\n"
        f"=== INITIAL AUDIT NOTES ===\n{json.dumps(initial.ats_audit_notes)}\n"
        f"=== INITIAL MISSING KEYWORDS ===\n{json.dumps(initial.missing_keywords)}\n"
        f"=== INITIAL TAILORED RESUME ===\n{initial.tailored_resume.model_dump_json()}\n\n"
        f"=== CANDIDATE PROFILE ===\n{profile_section}\n\n"
        f"=== JOB DESCRIPTION ===\n{job_description.strip()}"
    )


def _call_gemini_structured(
    client: genai.Client,
    prompt: str,
    schema_cls: type[BaseModel],
):
    """Call Gemini with structured JSON output + retry/model fallback on transient 5xx/429 errors."""
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema_cls,
        temperature=0.35,
    )
    attempts = [DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_MODEL, *FALLBACK_GEMINI_MODELS[1:]]
    last_error: APIError | None = None

    for idx, model_name in enumerate(attempts):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            if isinstance(response.parsed, schema_cls):
                return response.parsed
            if response.text:
                return schema_cls.model_validate_json(response.text)
            raise RuntimeError("Gemini returned an empty response when generating structured output.")
        except APIError as err:
            last_error = err
            if err.code not in (404, 429, 500, 503, 504) or idx == len(attempts) - 1:
                raise
            time.sleep(1.5)

    if last_error is not None:
        raise last_error
    raise RuntimeError("Gemini failed to generate structured output.")


def analyze_job_and_generate_outreach(
    job_description: str,
    profile: UserProfile | None,
    user_email: str = "",
) -> AnalysisOutput:
    """Analyze a job posting, draft a tailored ATS resume, self-check ATS score, and generate outreach."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key or api_key == "your_api_key_here":
        return _build_mock_analysis(job_description, profile, user_email=user_email)

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
    )
    prompt = _build_prompt(job_description, profile, user_email=user_email)
    analysis: AnalysisOutput = _call_gemini_structured(client, prompt, AnalysisOutput)

    # Self-checking ATS refinement pass: if initial score < 80, refine weak bullets and re-audit.
    if analysis.ats_resume_score < 80:
        initial_score = analysis.ats_resume_score
        try:
            refine_prompt = _build_refinement_prompt(
                job_description=job_description,
                profile=profile,
                initial=analysis,
                user_email=user_email,
            )
            refined: AtsRefinementOutput = _call_gemini_structured(
                client,
                refine_prompt,
                AtsRefinementOutput,
            )
            refinement_note = (
                f"Self-check refined weak bullets ({initial_score}/100 -> {refined.ats_resume_score}/100)."
            )
            analysis = analysis.model_copy(
                update={
                    "ats_resume_score": refined.ats_resume_score,
                    "ats_matched_keywords": refined.ats_matched_keywords or analysis.ats_matched_keywords,
                    "missing_keywords": refined.missing_keywords or analysis.missing_keywords,
                    "ats_audit_notes": [refinement_note, *refined.ats_audit_notes][:5],
                    "tailored_bullets": refined.tailored_bullets or analysis.tailored_bullets,
                    "tailored_resume": refined.tailored_resume,
                }
            )
        except Exception:
            # Keep the valid first-pass analysis if the optional refinement pass fails transiently.
            analysis.ats_audit_notes = [
                f"Initial ATS score {initial_score}/100; refinement skipped due to transient AI load.",
                *analysis.ats_audit_notes,
            ][:5]

    return analysis
