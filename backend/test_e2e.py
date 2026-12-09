"""End-to-end QA verification script for the RoleFlow FastAPI backend.

Usage (from C:\\RoleFlow\\backend):
    .\\venv\\Scripts\\python.exe test_e2e.py

Tests against the live server at http://127.0.0.1:8000:
1. Pre-flight health check (GET /) and profile round-trip (PUT/GET /api/profile)
2. Five diverse POST /api/analyze cases hitting the live Gemini API
3. SQLite tracker persistence, status PATCH, and DELETE cleanup
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

BASE_URL = os.getenv("ROLEFLOW_API_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT_SECONDS = 90


@dataclass
class CaseResult:
    name: str
    passed: bool
    latency_s: float
    app_id: int | None = None
    match_score: int | None = None
    missing_keywords_count: int | None = None
    linkedin_len: int | None = None
    notes: list[str] = field(default_factory=list)
    error_detail: str | None = None


def http_json(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> tuple[int, Any, str, float]:
    """Perform an HTTP request using urllib.request and return (status, parsed_json, raw_text, latency_s)."""
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_text = resp.read().decode("utf-8", errors="replace")
            elapsed = time.perf_counter() - start
            parsed = json.loads(raw_text) if raw_text else None
            return resp.status, parsed, raw_text, elapsed
    except urllib.error.HTTPError as exc:
        raw_text = exc.read().decode("utf-8", errors="replace")
        elapsed = time.perf_counter() - start
        try:
            parsed = json.loads(raw_text) if raw_text else None
        except json.JSONDecodeError:
            parsed = None
        return exc.code, parsed, raw_text, elapsed


def validate_analysis_schema(analysis: Any) -> list[str]:
    """Verify AnalysisOutput shape and basic field sanity."""
    issues: list[str] = []
    if not isinstance(analysis, dict):
        return [f"analysis is not a dict: {type(analysis).__name__}"]

    required_fields = {
        "match_score": int,
        "summary": str,
        "missing_keywords": list,
        "tailored_bullets": list,
        "cold_email": str,
        "linkedin_note": str,
    }
    for key, expected_type in required_fields.items():
        if key not in analysis:
            issues.append(f"Missing field '{key}' in analysis")
        elif not isinstance(analysis[key], expected_type):
            issues.append(
                f"Field '{key}' expected {expected_type.__name__}, got {type(analysis[key]).__name__}"
            )

    if isinstance(analysis.get("match_score"), int):
        score = analysis["match_score"]
        if not (0 <= score <= 100):
            issues.append(f"match_score out of bounds (0-100): {score}")

    if isinstance(analysis.get("summary"), str):
        if not analysis["summary"].strip():
            issues.append("summary is empty")
        if "[Mock Mode" in analysis["summary"]:
            issues.append("Hit mock fallback instead of live Gemini API (check GEMINI_API_KEY in .env)")

    if isinstance(analysis.get("tailored_bullets"), list):
        if len(analysis["tailored_bullets"]) == 0:
            issues.append("tailored_bullets is empty")

    if isinstance(analysis.get("cold_email"), str) and not analysis["cold_email"].strip():
        issues.append("cold_email is empty")

    if isinstance(analysis.get("linkedin_note"), str) and not analysis["linkedin_note"].strip():
        issues.append("linkedin_note is empty")

    return issues


def run_suite() -> int:
    print(f"=== RoleFlow E2E QA Suite against {BASE_URL} ===\n")

    crud_checks: dict[str, bool] = {
        "health_check": False,
        "profile_put_get": False,
        "applications_list": False,
        "status_patch": False,
        "cleanup_delete": False,
    }
    analysis_results: list[CaseResult] = []
    created_ids: list[int] = []
    original_profile: dict[str, Any] | None = None
    profile_modified = False

    try:
        # ------------------------------------------------------------------
        # 1. Pre-flight & Profile Check
        # ------------------------------------------------------------------
        print("[1/3] Pre-flight & Profile Check...")
        status_code, body, raw_text, latency = http_json("GET", "/")
        if status_code != 200:
            print(f"  FAIL GET / -> HTTP {status_code}: {raw_text}")
            return 1
        crud_checks["health_check"] = True
        print(f"  PASS GET / -> {body} ({latency:.2f}s)")

        # Snapshot existing profile so we can restore it after tests if user had one
        p_code, p_body, _, _ = http_json("GET", "/api/profile")
        if p_code == 200 and isinstance(p_body, dict) and p_body.get("id") is not None:
            original_profile = p_body

        test_profile = {
            "full_name": "Jordan Patel",
            "headline": "Full Stack & Applied AI Engineer",
            "skills": [
                "Python",
                "FastAPI",
                "React",
                "Tailwind CSS",
                "SQL",
                "LLM integrations",
            ],
            "resume_text": (
                "Full Stack & Applied AI Engineer with 3 years of experience building "
                "production web apps with React, Tailwind CSS, FastAPI, and SQL databases. "
                "Designed structured-output LLM pipelines, RAG workflows, and REST APIs."
            ),
            "target_roles": "Full Stack Engineer, Applied AI Engineer",
        }
        put_code, put_body, put_raw, put_lat = http_json("PUT", "/api/profile", test_profile)
        if put_code != 200:
            print(f"  FAIL PUT /api/profile -> HTTP {put_code}: {put_raw}")
            return 1
        profile_modified = True

        get_code, get_body, get_raw, get_lat = http_json("GET", "/api/profile")
        if get_code != 200 or not isinstance(get_body, dict):
            print(f"  FAIL GET /api/profile -> HTTP {get_code}: {get_raw}")
            return 1

        profile_ok = (
            get_body.get("full_name") == test_profile["full_name"]
            and get_body.get("headline") == test_profile["headline"]
            and get_body.get("skills") == test_profile["skills"]
            and get_body.get("resume_text") == test_profile["resume_text"]
            and get_body.get("target_roles") == test_profile["target_roles"]
        )
        if not profile_ok:
            print(f"  FAIL Profile mismatch after PUT/GET: {get_body}")
            return 1

        crud_checks["profile_put_get"] = True
        print(f"  PASS PUT/GET /api/profile verified ({put_lat + get_lat:.2f}s)\n")

        # ------------------------------------------------------------------
        # 2. Run 5 Diverse POST /api/analyze Test Cases
        # ------------------------------------------------------------------
        print("[2/3] Running 5 diverse POST /api/analyze cases (live Gemini API)...")

        test_cases = [
            {
                "id": "T1",
                "name": "Test 1: Strong Match (Full-Stack + AI)",
                "payload": {
                    "company": "NovaAI Labs",
                    "role_title": "Full-Stack Applied AI Engineer",
                    "job_description": (
                        "We are hiring a Full-Stack Applied AI Engineer to build customer-facing AI workflows. "
                        "You will design FastAPI backends, SQL data models, and responsive React + Tailwind CSS interfaces. "
                        "Hands-on experience integrating LLM APIs with structured outputs and prompt engineering is required."
                    ),
                },
            },
            {
                "id": "T2",
                "name": "Test 2: Stretch Match (Senior Cloud DevOps & K8s)",
                "payload": {
                    "company": "Stratos Cloud",
                    "role_title": "Senior Cloud DevOps & Kubernetes Architect",
                    "job_description": (
                        "Lead multi-region infrastructure automation on AWS and GCP. "
                        "Required: 7+ years with Kubernetes (EKS), Helm, Terraform, ArgoCD, Prometheus, Grafana, "
                        "Istio service mesh, Linux kernel networking, and SOC2/ISO-27001 infrastructure compliance."
                    ),
                },
            },
            {
                "id": "T3",
                "name": "Test 3: Short / Messy Startup Post",
                "payload": {
                    "company": "StealthSeed",
                    "role_title": "Founding AI Intern",
                    "job_description": (
                        "yo we're a 3-person YC-backed team building crazy AI agents for sales teams. "
                        "looking for a Founding AI Intern who ships fast with Python and React, doesnt need hand-holding, "
                        "and loves hacking on prompts at 2am. dm or apply!!"
                    ),
                },
            },
            {
                "id": "T4",
                "name": "Test 4: Non-Tech Mismatched Role (Supply Chain)",
                "payload": {
                    "company": "GlobalFreight Logistics",
                    "role_title": "Supply Chain & Logistics Operations Manager",
                    "job_description": (
                        "Manage regional warehouse fulfillment, ocean/air freight vendor contracts, customs clearance, "
                        "SAP ERP inventory forecasting, OSHA safety audits, forklift fleet scheduling, and 3PL carrier SLAs. "
                        "Requires 5+ years in physical distribution, Six Sigma Green Belt, and APICS CSCP certification."
                    ),
                },
            },
            {
                "id": "T5",
                "name": "Test 5: Missing Optional Fields (company & role_title empty)",
                "payload": {
                    "company": "",
                    "role_title": "",
                    "job_description": (
                        "Seeking a Software Engineer comfortable with Python REST APIs, SQL databases, "
                        "modern frontend React components, and automated testing."
                    ),
                },
            },
        ]

        test1_score: int | None = None

        for tc in test_cases:
            case_name = tc["name"]
            payload = tc["payload"]
            try:
                code, body, raw_text, lat = http_json("POST", "/api/analyze", payload)
            except Exception as exc:
                tb = traceback.format_exc()
                analysis_results.append(
                    CaseResult(
                        name=case_name,
                        passed=False,
                        latency_s=0.0,
                        error_detail=f"Request exception: {exc}\n{tb}",
                    )
                )
                print(f"  FAIL {case_name} -> Exception: {exc}\n{tb}")
                continue

            if code != 201 or not isinstance(body, dict):
                analysis_results.append(
                    CaseResult(
                        name=case_name,
                        passed=False,
                        latency_s=lat,
                        error_detail=f"HTTP {code} response body: {raw_text}",
                    )
                )
                print(f"  FAIL {case_name} -> HTTP {code} ({lat:.2f}s)\n  Body: {raw_text}")
                continue

            app_id = body.get("id")
            if isinstance(app_id, int):
                created_ids.append(app_id)

            analysis = body.get("analysis")
            schema_issues = validate_analysis_schema(analysis)
            notes: list[str] = []
            failures: list[str] = list(schema_issues)

            score = analysis.get("match_score") if isinstance(analysis, dict) else None
            missing_kw = analysis.get("missing_keywords", []) if isinstance(analysis, dict) else []
            linkedin_note = analysis.get("linkedin_note", "") if isinstance(analysis, dict) else ""
            linkedin_len = len(linkedin_note) if isinstance(linkedin_note, str) else 0

            if linkedin_len > 320:
                notes.append(f"WARN: linkedin_note is {linkedin_len} chars (> 320)")
            elif linkedin_len > 300:
                notes.append(f"WARN: linkedin_note is {linkedin_len} chars (> 300 LinkedIn limit)")

            # Case-specific assertions
            tc_id = tc["id"]
            if tc_id == "T1":
                test1_score = score if isinstance(score, int) else None
                if not isinstance(score, int) or score < 70:
                    failures.append(f"Expected match_score >= 70 for strong match, got {score}")
            elif tc_id == "T2":
                if test1_score is not None and isinstance(score, int):
                    if score >= test1_score:
                        failures.append(
                            f"Expected stretch match score < Test 1 ({test1_score}), got {score}"
                        )
                    elif test1_score - score < 10:
                        notes.append(
                            f"WARN: small gap vs Test 1 ({score} vs {test1_score})"
                        )
                if not missing_kw:
                    failures.append("Expected missing_keywords for DevOps/K8s stretch role, got []")
                else:
                    kw_blob = " ".join(str(k).lower() for k in missing_kw)
                    expected_terms = ["kubernetes", "terraform", "aws", "helm", "argocd", "gcp"]
                    if not any(term in kw_blob for term in expected_terms):
                        notes.append(
                            f"WARN: missing_keywords {missing_kw} didn't include core terms like Kubernetes/Terraform/AWS"
                        )
            elif tc_id == "T3":
                # Main check is structured JSON without crashing; schema_issues covers that.
                pass
            elif tc_id == "T4":
                if not isinstance(score, int) or score > 45:
                    failures.append(f"Expected match_score <= 45 for supply chain role, got {score}")
            elif tc_id == "T5":
                if body.get("company") != "Target Company" or body.get("role_title") != "Target Role":
                    failures.append(
                        f"Expected defaults Target Company / Target Role, got "
                        f"{body.get('company')!r} / {body.get('role_title')!r}"
                    )

            passed = len(failures) == 0
            err_detail = None if passed else f"Failures: {failures}\nResponse body: {raw_text}"
            analysis_results.append(
                CaseResult(
                    name=case_name,
                    passed=passed,
                    latency_s=lat,
                    app_id=app_id,
                    match_score=score,
                    missing_keywords_count=len(missing_kw) if isinstance(missing_kw, list) else 0,
                    linkedin_len=linkedin_len,
                    notes=notes,
                    error_detail=err_detail,
                )
            )
            status_tag = "PASS" if passed else "FAIL"
            print(
                f"  {status_tag} {case_name} -> id={app_id}, score={score}, "
                f"missing_kw={len(missing_kw)}, linkedin_len={linkedin_len}, {lat:.2f}s"
            )
            for n in notes:
                print(f"       {n}")
            if not passed:
                print(f"       Detail: {err_detail}")

        # ------------------------------------------------------------------
        # 3. Tracker & Cleanup Verification
        # ------------------------------------------------------------------
        print("\n[3/3] Tracker Persistence & Cleanup Verification...")

        list_code, list_body, list_raw, list_lat = http_json("GET", "/api/applications")
        if list_code != 200 or not isinstance(list_body, list):
            print(f"  FAIL GET /api/applications -> HTTP {list_code}: {list_raw}")
        else:
            persisted_ids = {item.get("id") for item in list_body if isinstance(item, dict)}
            missing_ids = [cid for cid in created_ids if cid not in persisted_ids]
            if len(created_ids) == 5 and not missing_ids:
                crud_checks["applications_list"] = True
                print(
                    f"  PASS GET /api/applications -> verified all {len(created_ids)} "
                    f"test IDs persisted ({list_lat:.2f}s)"
                )
            else:
                print(
                    f"  FAIL GET /api/applications -> created={created_ids}, missing={missing_ids}"
                )

        # PATCH Test 1 status -> "Applied"
        test1_id = analysis_results[0].app_id if analysis_results else None
        if test1_id is not None:
            patch_code, patch_body, patch_raw, patch_lat = http_json(
                "PATCH",
                f"/api/applications/{test1_id}/status",
                {"status": "Applied"},
            )
            if patch_code == 200 and isinstance(patch_body, dict) and patch_body.get("status") == "Applied":
                # Confirm via GET /api/applications
                _, verify_list, _, _ = http_json("GET", "/api/applications")
                matched_row = next(
                    (row for row in (verify_list or []) if row.get("id") == test1_id),
                    None,
                )
                if matched_row and matched_row.get("status") == "Applied":
                    crud_checks["status_patch"] = True
                    print(f"  PASS PATCH /api/applications/{test1_id}/status -> 'Applied' ({patch_lat:.2f}s)")
                else:
                    print(f"  FAIL PATCH verify in GET /api/applications: {matched_row}")
            else:
                print(f"  FAIL PATCH status -> HTTP {patch_code}: {patch_raw}")
        else:
            print("  SKIP PATCH status -> Test 1 did not produce an application ID")

        # Cleanup created test records
        if created_ids:
            delete_failures: list[str] = []
            for cid in created_ids:
                del_code, del_body, del_raw, _ = http_json("DELETE", f"/api/applications/{cid}")
                if del_code != 200 or not (isinstance(del_body, dict) and del_body.get("deleted") is True):
                    delete_failures.append(f"id={cid}: HTTP {del_code} {del_raw}")
            if not delete_failures:
                crud_checks["cleanup_delete"] = True
                print(f"  PASS DELETE cleanup -> removed {len(created_ids)} test records {created_ids}")
            else:
                print(f"  FAIL DELETE cleanup -> {delete_failures}")
        else:
            print("  SKIP DELETE cleanup -> no test records created")

    except Exception as exc:
        print("\nUNEXPECTED EXCEPTION IN QA SUITE:")
        traceback.print_exc()
        return 1
    finally:
        # Restore user's original profile if they had one saved before this QA run
        if profile_modified and original_profile is not None:
            restore_payload = {
                "full_name": original_profile.get("full_name", ""),
                "headline": original_profile.get("headline", ""),
                "skills": original_profile.get("skills", []),
                "resume_text": original_profile.get("resume_text", ""),
                "target_roles": original_profile.get("target_roles", ""),
            }
            r_code, _, r_raw, _ = http_json("PUT", "/api/profile", restore_payload)
            if r_code == 200:
                print("  Restored pre-existing UserProfile in SQLite.")
            else:
                print(f"  WARN: Failed to restore original UserProfile: HTTP {r_code} {r_raw}")

    # ----------------------------------------------------------------------
    # 4. Summary Scorecard
    # ----------------------------------------------------------------------
    passed_analyses = sum(1 for r in analysis_results if r.passed)
    passed_crud = sum(1 for v in crud_checks.values() if v)
    total_crud = len(crud_checks)

    print("\n" + "=" * 72)
    print("ROLEFLOW E2E QA SCORECARD")
    print("=" * 72)
    print(f"Analysis Cases : {passed_analyses} / 5 passed")
    print(f"CRUD & Health  : {passed_crud} / {total_crud} checks passed")
    for k, v in crud_checks.items():
        print(f"  - {k:<20} : {'PASS' if v else 'FAIL'}")

    print("\nPer-Case Breakdown:")
    print(f"{'Case':<48} {'Result':<7} {'Score':<6} {'MissKW':<7} {'LI_Len':<7} {'Latency'}")
    print("-" * 88)
    for r in analysis_results:
        res_str = "PASS" if r.passed else "FAIL"
        score_str = str(r.match_score) if r.match_score is not None else "-"
        kw_str = str(r.missing_keywords_count) if r.missing_keywords_count is not None else "-"
        li_str = str(r.linkedin_len) if r.linkedin_len is not None else "-"
        print(f"{r.name:<48} {res_str:<7} {score_str:<6} {kw_str:<7} {li_str:<7} {r.latency_s:.2f}s")

    warnings = [f"{r.name}: {n}" for r in analysis_results for n in r.notes]
    if warnings:
        print("\nWarnings / Observations:")
        for w in warnings:
            print(f"  * {w}")

    failures_list = [r for r in analysis_results if not r.passed]
    if failures_list:
        print("\nFailure Details:")
        for r in failures_list:
            print(f"  * {r.name}\n    {r.error_detail}")

    print("=" * 72)

    all_ok = (passed_analyses == 5) and (passed_crud == total_crud)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(run_suite())
