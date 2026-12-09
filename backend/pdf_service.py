"""Single-column, ATS-parseable PDF resume generator using fpdf2.

Why single-column + standard fonts?
Applicant Tracking Systems (Greenhouse, Lever, Workday) read PDFs linearly from top
to bottom. Multi-column tables, icons, and graphics often scramble extracted text.
Using Helvetica with crisp section headings ensures clean 100% ATS text parsing.
"""

import json
import re
from fpdf import FPDF

from models import JobApplication, ProjectItem, UserProfile


def _latin1_safe(text: str) -> str:
    """Normalize smart typography to Latin-1 characters supported by core Helvetica fonts."""
    if not text:
        return ""
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2022": "-",
        "\u25cf": "-",
        "\u00a0": " ",
    }
    cleaned = text
    for bad, good in replacements.items():
        cleaned = cleaned.replace(bad, good)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1").strip()


def _safe_json_dict(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _safe_json_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


class AtsResumePDF(FPDF):
    """Minimal single-column ATS resume layout."""

    def add_section_heading(self, title: str) -> None:
        self.ln(3)
        self.set_font("Helvetica", "B", 10.5)
        self.set_text_color(35, 35, 55)
        self.cell(0, 6, _latin1_safe(title.upper()), new_x="LMARGIN", new_y="NEXT")
        # Clean horizontal rule underneath section heading
        y = self.get_y()
        self.set_draw_color(190, 185, 210)
        self.line(self.l_margin, y, self.w - self.r_margin, y)
        self.ln(2.5)

    def add_bullet(self, text: str) -> None:
        safe = _latin1_safe(text)
        if not safe:
            return
        self.set_font("Helvetica", "", 9.5)
        self.set_text_color(40, 45, 58)
        self.set_x(self.l_margin + 3)
        self.multi_cell(0, 4.8, f"- {safe}", new_x="LMARGIN", new_y="NEXT")
        self.ln(0.6)


def build_ats_resume_pdf(
    application: JobApplication,
    profile: UserProfile | None,
    user_email: str = "",
) -> tuple[bytes, str]:
    """Build a single-column ATS PDF resume and return (pdf_bytes, download_filename)."""
    resume_data = _safe_json_dict(getattr(application, "tailored_resume_json", "{}"))

    # Fall back gracefully to profile fields when rendering older saved records.
    profile_skills = [str(s).strip() for s in _safe_json_list(profile.skills_json if profile else "[]") if str(s).strip()]
    profile_projects = [
        ProjectItem.model_validate(p)
        for p in _safe_json_list(getattr(profile, "projects_json", "[]") if profile else "[]")
        if isinstance(p, dict)
    ]

    header_name = (
        resume_data.get("header_name")
        or (profile.full_name if profile else "")
        or "Candidate Name"
    )
    header_headline = (
        resume_data.get("header_headline")
        or (profile.headline if profile else "")
        or application.role_title
    )
    contact_line = (
        resume_data.get("contact_line")
        or " | ".join(part for part in [user_email, application.role_title] if part)
    )
    summary_text = (
        resume_data.get("professional_summary")
        or application.summary
        or ""
    )
    skills_list = [
        str(s).strip()
        for s in (resume_data.get("skills_list") or profile_skills)
        if str(s).strip()
    ]
    project_sections = resume_data.get("project_sections") or [
        {
            "name": p.name,
            "role": p.role,
            "tech_stack": p.tech_stack,
            "bullets": [p.description] if p.description else [],
        }
        for p in profile_projects
        if p.name or p.description
    ]
    experience_highlights = [
        str(b).strip()
        for b in (
            resume_data.get("experience_highlights")
            or _safe_json_list(application.tailored_bullets_json)
        )
        if str(b).strip()
    ]
    education_items = [
        str(e).strip()
        for e in (resume_data.get("education_or_certifications") or [])
        if str(e).strip()
    ]

    pdf = AtsResumePDF(orientation="P", unit="mm", format="Letter")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.set_margins(left=15, top=14, right=15)
    pdf.add_page()

    # 1. Header
    pdf.set_font("Helvetica", "B", 17)
    pdf.set_text_color(23, 32, 51)
    pdf.cell(0, 7.5, _latin1_safe(header_name), new_x="LMARGIN", new_y="NEXT")

    if header_headline:
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(95, 50, 195)
        pdf.cell(0, 5.5, _latin1_safe(header_headline), new_x="LMARGIN", new_y="NEXT")

    if contact_line:
        pdf.set_font("Helvetica", "", 9.2)
        pdf.set_text_color(85, 95, 112)
        pdf.cell(0, 5, _latin1_safe(contact_line), new_x="LMARGIN", new_y="NEXT")

    # 2. Professional Summary
    if summary_text:
        pdf.add_section_heading("Professional Summary")
        pdf.set_font("Helvetica", "", 9.6)
        pdf.set_text_color(40, 45, 58)
        pdf.multi_cell(0, 4.9, _latin1_safe(summary_text), new_x="LMARGIN", new_y="NEXT")

    # 3. Core Skills
    if skills_list:
        pdf.add_section_heading("Core Skills")
        pdf.set_font("Helvetica", "", 9.6)
        pdf.set_text_color(40, 45, 58)
        pdf.multi_cell(0, 4.9, _latin1_safe(", ".join(skills_list)), new_x="LMARGIN", new_y="NEXT")

    # 4. Projects
    if project_sections:
        pdf.add_section_heading("Projects")
        for proj in project_sections:
            if not isinstance(proj, dict):
                continue
            p_name = _latin1_safe(str(proj.get("name", "")))
            p_role = _latin1_safe(str(proj.get("role", "")))
            p_stack = _latin1_safe(str(proj.get("tech_stack", "")))
            title_line = f"{p_name} - {p_role}" if p_name and p_role else (p_name or p_role or "Project")

            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(28, 35, 52)
            pdf.cell(0, 5.2, title_line, new_x="LMARGIN", new_y="NEXT")

            if p_stack:
                pdf.set_font("Helvetica", "I", 9)
                pdf.set_text_color(85, 92, 108)
                pdf.cell(0, 4.6, f"Tech Stack: {p_stack}", new_x="LMARGIN", new_y="NEXT")

            for bullet in proj.get("bullets") or []:
                pdf.add_bullet(str(bullet))
            pdf.ln(1)

    # 5. Experience & Tailored Highlights
    if experience_highlights:
        pdf.add_section_heading("Experience & Key Highlights")
        for bullet in experience_highlights:
            pdf.add_bullet(bullet)

    # 6. Education & Certifications (only if provided)
    if education_items:
        pdf.add_section_heading("Education & Certifications")
        for item in education_items:
            pdf.add_bullet(item)

    raw_output = pdf.output()
    pdf_bytes = bytes(raw_output) if not isinstance(raw_output, bytes) else raw_output

    slug_base = f"{header_name}_{application.company}_{application.role_title}_ATS_Resume"
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", slug_base).strip("_")[:80] or "RoleFlow_ATS_Resume"
    return pdf_bytes, f"{safe_slug}.pdf"
