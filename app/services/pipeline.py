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
from app.services import graph_rag, strategy

logger = logging.getLogger(__name__)
settings = get_settings()

DEFAULT_FIT_CRITERIA = (
    "No company profile uploaded - score using general B2B criteria: industry relevance, "
    "company size/budget signals, and how severe the identified pain points are."
)


def get_company_profile(db: Session) -> tuple[str, str]:
    """Every active, completed 'teach it about your company' doc, concatenated into
    one context used for fit scoring and email generation. Falls back to a fixed
    generic rubric when nothing is active (nothing uploaded, or all toggled off)."""
    uploads = (
        db.query(database.DocumentUpload)
        .filter(database.DocumentUpload.status == "completed", database.DocumentUpload.active == True)
        .order_by(database.DocumentUpload.created_at.asc())
        .all()
    )
    uploads = [u for u in uploads if u.extracted_text]
    if not uploads:
        return DEFAULT_FIT_CRITERIA, "general B2B criteria (no company doc uploaded)"

    context = "\n\n".join(f"=== {u.file_name} ===\n{u.extracted_text}" for u in uploads)
    names = ", ".join(u.file_name for u in uploads)
    return context, names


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

    checkpoints: list = []

    def step(label: str):
        """Marks the previous checkpoint done (or failed, if flagged) and opens
        a new one. Also fires on_step so callers can show live progress."""
        now = time.time()
        if checkpoints and checkpoints[-1]["status"] == "running":
            checkpoints[-1]["duration"] = round(now - checkpoints[-1]["_start"], 1)
            checkpoints[-1]["status"] = "ok"
        checkpoints.append({"label": label, "status": "running", "_start": now})
        if on_step:
            on_step(label)
        logger.info(f"[{company_name}] {label}")

    def fail_checkpoint(error: str):
        """A chain reported its own failure (status != success) instead of raising -
        without this, the pipeline would silently continue with an empty string and
        produce a report that looks fine but contains nothing the AI actually said."""
        now = time.time()
        checkpoints[-1]["status"] = "failed"
        checkpoints[-1]["error"] = error
        checkpoints[-1]["duration"] = round(now - checkpoints[-1]["_start"], 1)
        raise RuntimeError(f"{checkpoints[-1]['label']} {error}")

    # company_id is generated here (not via flush) so the slow scrape + LLM calls below
    # run without an open SQLite write transaction - flushing early would hold the
    # write lock for the whole pipeline and block any other writer for minutes.
    company_id = str(uuid.uuid4())

    bgcc_context, scored_against = get_company_profile(db)
    guidance_note = f"\n\nAdditional guidance from the user for this analysis: {guidance}" if guidance else ""

    try:
        step("Scraping website and LinkedIn...")
        research_data = research_company_sync(company_name, website)
        if research_data.get("error"):
            # Non-fatal: the LLM can still work off whatever partial data came back,
            # but flag it so the checkpoint list shows the scrape was degraded.
            checkpoints[-1]["status"] = "failed"
            checkpoints[-1]["error"] = research_data["error"]
            checkpoints[-1]["duration"] = round(time.time() - checkpoints[-1]["_start"], 1)
            checkpoints.append({"label": "Scraping website and LinkedIn...", "status": "running", "_start": time.time()})

        chains = get_chains(
            settings.OLLAMA_BASE_URL,
            settings.OLLAMA_MODEL_MAIN,
            settings.OLLAMA_MODEL_FAST,
            settings.OLLAMA_TEMPERATURE,
            settings.OLLAMA_NUM_CTX,
            settings.OLLAMA_EMBED_MODEL
        )

        # GraphRAG: build a small entity-relationship graph from what was actually
        # scraped, plus one from the company-capabilities doc(s). Downstream stages
        # retrieve only the facts relevant to their own question instead of every
        # stage reading the entire blob - this is also what stops an unrelated
        # example client mentioned in a capabilities doc from bleeding into another
        # company's pain points/email (nothing about them ranks as "relevant" to a
        # query about a different target company).
        step("Building research knowledge graph...")
        website_data = research_data.get("research", {}).get("website") or {}
        company_sources = [("homepage", website_data.get("body_text", ""))] + [
            (p.get("title") or p.get("url", "page"), p.get("text", ""))
            for p in website_data.get("pages", [])
        ]
        company_graph = graph_rag.build_graph(chains, company_name, company_sources)

        step("Building capabilities knowledge graph...")
        # Skip the LLM call entirely when there's nothing real to extract from (no
        # doc uploaded - bgcc_context is just the generic fallback rubric text).
        library_graph = (
            graph_rag.build_graph(chains, "BGCC", [("company capabilities", bgcc_context)])
            if scored_against != "general B2B criteria (no company doc uploaded)"
            else graph_rag.build_graph(chains, "BGCC", [])
        )

        step("Processing research...")
        research_result = chains.process_research(company_name, str(research_data.get("summary", "")))
        if research_result.get("status") != "success":
            fail_checkpoint(f"— the local model failed: {research_result.get('error', 'unknown error')}")
        insights_text = str(research_result.get("insights", ""))

        step("Identifying pain points...")
        company_facts = graph_rag.retrieve_relevant_facts(
            chains, company_graph, f"{company_name} business, products, challenges"
        )
        capability_facts = graph_rag.retrieve_relevant_facts(
            chains, library_graph, f"services relevant to {industry or company_name}"
        )
        company_info = insights_text + (f"\n\nKey facts:\n{company_facts}" if company_facts else "") + guidance_note
        knowledge_graph_text = capability_facts or bgcc_context
        pain_points_result = chains.analyze_pain_points(
            company_name, industry or "Technology", company_info, knowledge_graph_text
        )
        if pain_points_result.get("status") != "success":
            fail_checkpoint(f"— the local model failed: {pain_points_result.get('error', 'unknown error')}")
        pain_points_text = str(pain_points_result.get("pain_points", ""))

        step("Scoring fit...")
        fit_capability_facts = graph_rag.retrieve_relevant_facts(chains, library_graph, pain_points_text[:300])
        fit_result = chains.analyze_fit(
            company_name, pain_points_text + guidance_note, fit_capability_facts or bgcc_context
        )
        if fit_result.get("status") != "success":
            fail_checkpoint(f"— the local model failed: {fit_result.get('error', 'unknown error')}")
        fit_text = str(fit_result.get("fit_analysis", ""))
        fit_score = _parse_fit_score(fit_text)

        step("Writing outreach email...")
        email_capability_facts = graph_rag.retrieve_relevant_facts(chains, library_graph, pain_points_text[:300])
        email_result = chains.generate_email(
            company_name,
            insights_text,
            pain_points_text + guidance_note,
            email_capability_facts or bgcc_context,
            "Schedule a discovery call"
        )
        if email_result.get("status") != "success":
            fail_checkpoint(f"— the local model failed: {email_result.get('error', 'unknown error')}")

        email_body = email_result.get("email", "")
        email_subject = "Business Growth Opportunity"
        # Only require a SUBJECT marker, not BODY too - models often skip the BODY:
        # label entirely since real emails don't have one (just Subject, then the
        # body). Case-insensitive and tolerant of markdown bold around the marker.
        subject_match = re.search(r"\**\s*subject\s*:\s*\**\s*(.+)", email_body, re.IGNORECASE)
        if subject_match:
            # Slice from the marker itself (not split-from-start) so any preamble the
            # model adds before it doesn't leak into the subject line.
            email_subject = subject_match.group(1).strip().strip("*").strip()
            email_body = email_body[subject_match.end():].strip()
            # Drop a redundant BODY: label if the model did include one
            email_body = re.sub(r"^\**\s*body\s*:\s*\**\s*", "", email_body, flags=re.IGNORECASE)

        step("Writing strategy report...")
        strategy_result = strategy.build_strategy(
            chains,
            {
                "company": company_name,
                "industry": industry or "",
                "location": location or "",
                "website": website or "",
                "research": str(research_data.get("summary", "")),
                "insights": insights_text,
                "pain_points": pain_points_text,
                "fit": fit_text,
                "capabilities": bgcc_context,
            },
            on_step=on_step,
        )

        step("Saving...")
    except Exception:
        if checkpoints and checkpoints[-1]["status"] == "running":
            checkpoints[-1]["status"] = "failed"
            checkpoints[-1].setdefault("error", "did not complete")
            checkpoints[-1]["duration"] = round(time.time() - checkpoints[-1]["_start"], 1)
        raise

    if checkpoints and checkpoints[-1]["status"] == "running":
        checkpoints[-1]["duration"] = round(time.time() - checkpoints[-1]["_start"], 1)
        checkpoints[-1]["status"] = "ok"
    public_checkpoints = [{k: v for k, v in cp.items() if k != "_start"} for cp in checkpoints]

    db.add(database.Company(
        company_id=company_id,
        user_id="default_user",
        company_name=company_name,
        website=website,
        industry=industry,
        location=location,
        checkpoints=public_checkpoints,
        strategy=strategy_result
    ))
    db.add(database.CompanyResearch(
        company_id=company_id,
        research_type="web_scrape",
        content=str(research_data.get("summary", "")),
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

    processing_time = time.time() - start_time
    logger.info(f"Analysis complete: {company_name} ({processing_time:.2f}s)")

    return {
        "company_id": company_id,
        "company_name": company_name,
        "research": research_data,
        "pain_points": [{"data": pain_points_text}],
        "fit_score": fit_score,
        "email": {"subject": email_subject, "body": email_body},
        "scored_against": scored_against,
        "processing_time_seconds": processing_time,
        "status": "success"
    }
