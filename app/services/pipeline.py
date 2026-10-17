"""
Shared per-company pipeline: research -> pain points -> fit -> email -> report.
Used by the single /analyze endpoint and the overnight batch job so the logic
only lives in one place.
"""
import json
import logging
import re
import time
import uuid
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import database
from app.services.playwright_research import research_company_sync
from app.services.llm_chains import get_chains

logger = logging.getLogger(__name__)
settings = get_settings()

DEFAULT_FIT_CRITERIA = (
    "No company profile uploaded - score using general B2B criteria: industry relevance, "
    "company size/budget signals, and how severe the identified pain points are."
)


def get_latest_company_profile(db: Session) -> tuple[str, str]:
    """The most recently uploaded 'teach it about your company' doc, used as the
    context the fit score and email are generated against. Falls back to a fixed
    generic rubric when nothing has been uploaded yet."""
    upload = (
        db.query(database.DocumentUpload)
        .filter(database.DocumentUpload.status == "completed")
        .order_by(database.DocumentUpload.created_at.desc())
        .first()
    )
    if upload and upload.extracted_text:
        return upload.extracted_text, upload.file_name
    return DEFAULT_FIT_CRITERIA, "general B2B criteria (no company doc uploaded)"


def _parse_fit_score(fit_analysis_raw: str) -> float:
    """The fit chain is asked for strict JSON with a fit_score field; parse it out,
    falling back to pulling the first 1-10 number if the model didn't comply."""
    try:
        data = json.loads(fit_analysis_raw)
        score = float(data.get("fit_score"))
        if 1 <= score <= 10:
            return score
    except (json.JSONDecodeError, TypeError, ValueError):
        pass

    match = re.search(r"\b([1-9]|10)\b", fit_analysis_raw)
    if match:
        return float(match.group(1))

    logger.warning("Could not parse a fit_score from the model's response, defaulting to 5.0")
    return 5.0


def build_report(
    company_name: str,
    industry: Optional[str],
    location: Optional[str],
    website: Optional[str],
    research_summary: str,
    insights_text: str,
    pain_points_text: str,
    fit_text: str,
    fit_score: float,
    scored_against: str = ""
) -> str:
    """Markdown report summarizing what the pipeline found and did"""
    return "\n".join([
        f"# {company_name}",
        "",
        f"**Industry:** {industry or 'Unknown'}  ",
        f"**Location:** {location or 'Unknown'}  ",
        f"**Website:** {website or 'Unknown'}  ",
        f"**Fit score:** {fit_score}/10" + (f" (scored against {scored_against})" if scored_against else ""),
        "",
        "## Research summary",
        research_summary or "No research data available.",
        "",
        "## Key insights",
        insights_text or "N/A",
        "",
        "## Pain points identified",
        pain_points_text or "N/A",
        "",
        "## Fit analysis",
        fit_text or "N/A",
        "",
    ])


def run_company_pipeline(
    company_name: str,
    website: Optional[str],
    industry: Optional[str],
    location: Optional[str],
    db: Session,
    guidance: Optional[str] = None,
    on_step: Optional[Callable[[str], None]] = None
) -> dict:
    """Runs the full pipeline for one company and persists every stage. Returns a dict
    shaped like FullAnalysisResponse plus a 'report' key. Raises on failure - caller decides
    whether that means an HTTP 400 (single analyze) or a per-row failure (batch).

    guidance: free-text instructions from the user (e.g. "focus on hiring pain points")
    that get folded into the pain-point, fit, and email prompts for this run.
    on_step: optional callback fired with a short human-readable label before each stage,
    so callers can surface live progress."""
    start_time = time.time()
    logger.info(f"Analyzing company: {company_name}")

    def step(label: str):
        if on_step:
            on_step(label)
        logger.info(f"[{company_name}] {label}")

    # company_id is generated here (not via flush) so the slow scrape + LLM calls below
    # run without an open SQLite write transaction - flushing early would hold the
    # write lock for the whole pipeline and block any other writer for minutes.
    company_id = str(uuid.uuid4())

    bgcc_context, scored_against = get_latest_company_profile(db)
    guidance_note = f"\n\nAdditional guidance from the user for this analysis: {guidance}" if guidance else ""

    step("Scraping website and LinkedIn...")
    research_data = research_company_sync(company_name)

    chains = get_chains(
        settings.OLLAMA_BASE_URL,
        settings.OLLAMA_MODEL_MAIN,
        settings.OLLAMA_MODEL_FAST,
        settings.OLLAMA_TEMPERATURE
    )

    step("Processing research...")
    research_result = chains.process_research(company_name, str(research_data.get("summary", "")))
    insights_text = str(research_result.get("insights", ""))

    step("Identifying pain points...")
    pain_points_result = chains.analyze_pain_points(
        company_name, industry or "Technology", str(research_result) + guidance_note, bgcc_context
    )
    pain_points_text = str(pain_points_result.get("pain_points", ""))

    step("Scoring fit...")
    fit_result = chains.analyze_fit(company_name, str(pain_points_result) + guidance_note, bgcc_context)
    fit_text = str(fit_result.get("fit_analysis", ""))
    fit_score = _parse_fit_score(fit_text)

    step("Writing outreach email...")
    email_result = chains.generate_email(
        company_name,
        "Company being analyzed",
        str(pain_points_result) + guidance_note,
        bgcc_context,
        "Schedule a discovery call"
    )

    email_body = email_result.get("email", "")
    email_subject = "Business Growth Opportunity"
    if "SUBJECT:" in email_body and "BODY:" in email_body:
        # Slice from the markers themselves (not split-from-start) so any preamble
        # the model adds before "SUBJECT:" doesn't leak into the subject line.
        subject_start = email_body.index("SUBJECT:") + len("SUBJECT:")
        body_start = email_body.index("BODY:")
        email_subject = email_body[subject_start:body_start].strip().strip("*").strip()
        email_body = email_body[body_start + len("BODY:"):].strip()

    step("Saving...")
    db.add(database.Company(
        company_id=company_id,
        user_id="default_user",
        company_name=company_name,
        website=website,
        industry=industry,
        location=location
    ))
    db.add(database.CompanyResearch(
        company_id=company_id,
        research_type="web_scrape",
        content=str(research_data),
        confidence_score=0.7
    ))
    db.add(database.CompanyInsight(
        company_id=company_id,
        market_research=str(research_result),
        pain_points={"data": pain_points_text},
        fit_analysis=fit_text,
        fit_score=fit_score
    ))
    db.add(database.OutreachResult(
        company_id=company_id,
        email_subject=email_subject,
        email_body=email_body,
        personalization_score=0.85
    ))
    db.commit()

    report = build_report(
        company_name, industry, location, website,
        str(research_data.get("summary", "")), insights_text, pain_points_text, fit_text, fit_score,
        scored_against
    )

    processing_time = time.time() - start_time
    logger.info(f"Analysis complete: {company_name} ({processing_time:.2f}s)")

    return {
        "company_id": company_id,
        "company_name": company_name,
        "research": research_data,
        "pain_points": [{"data": pain_points_text}],
        "fit_score": fit_score,
        "email": {"subject": email_subject, "body": email_body},
        "report": report,
        "scored_against": scored_against,
        "processing_time_seconds": processing_time,
        "status": "success"
    }
