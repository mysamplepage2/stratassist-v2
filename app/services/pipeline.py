"""
Shared per-company pipeline: research -> pain points -> fit -> email -> report.
Used by the single /analyze endpoint and the overnight batch job so the logic
only lives in one place.
"""
import logging
import time
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import database
from app.services.playwright_research import research_company_sync
from app.services.llm_chains import get_chains

logger = logging.getLogger(__name__)
settings = get_settings()


def build_report(
    company_name: str,
    industry: Optional[str],
    location: Optional[str],
    website: Optional[str],
    research_summary: str,
    insights_text: str,
    pain_points_text: str,
    fit_text: str,
    fit_score: float
) -> str:
    """Plain-text report summarizing what the pipeline found and did"""
    return "\n".join([
        f"COMPANY REPORT: {company_name}",
        f"Industry: {industry or 'Unknown'}",
        f"Location: {location or 'Unknown'}",
        f"Website: {website or 'Unknown'}",
        "",
        "RESEARCH SUMMARY",
        research_summary or "No research data available.",
        "",
        "KEY INSIGHTS",
        insights_text or "N/A",
        "",
        "PAIN POINTS IDENTIFIED",
        pain_points_text or "N/A",
        "",
        "FIT ANALYSIS",
        fit_text or "N/A",
        "",
        f"FIT SCORE: {fit_score}/10",
    ])


def run_company_pipeline(
    company_name: str,
    website: Optional[str],
    industry: Optional[str],
    location: Optional[str],
    db: Session
) -> dict:
    """Runs the full pipeline for one company and persists every stage. Returns a dict
    shaped like FullAnalysisResponse plus a 'report' key. Raises on failure - caller decides
    whether that means an HTTP 400 (single analyze) or a per-row failure (batch)."""
    start_time = time.time()
    logger.info(f"Analyzing company: {company_name}")

    company_id = str(uuid.uuid4())
    db_company = database.Company(
        company_id=company_id,
        user_id="default_user",
        company_name=company_name,
        website=website,
        industry=industry,
        location=location
    )
    db.add(db_company)
    db.flush()

    research_data = research_company_sync(company_name)
    db.add(database.CompanyResearch(
        company_id=company_id,
        research_type="web_scrape",
        content=str(research_data),
        confidence_score=0.7
    ))

    chains = get_chains(
        settings.OLLAMA_BASE_URL,
        settings.OLLAMA_MODEL_MAIN,
        settings.OLLAMA_MODEL_FAST,
        settings.OLLAMA_TEMPERATURE
    )

    research_result = chains.process_research(company_name, str(research_data.get("summary", "")))
    insights_text = str(research_result.get("insights", ""))

    pain_points_result = chains.analyze_pain_points(
        company_name, industry or "Technology", str(research_result), "{}"
    )
    pain_points_text = str(pain_points_result.get("pain_points", ""))

    fit_result = chains.analyze_fit(company_name, str(pain_points_result), "{}")
    fit_text = str(fit_result.get("fit_analysis", ""))
    fit_score = 7.5  # Default score - no separate numeric scoring chain yet

    email_result = chains.generate_email(
        company_name,
        "Company being analyzed",
        str(pain_points_result),
        "BGCC can help with strategy",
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
        str(research_data.get("summary", "")), insights_text, pain_points_text, fit_text, fit_score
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
        "processing_time_seconds": processing_time,
        "status": "success"
    }
