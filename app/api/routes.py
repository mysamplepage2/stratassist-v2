"""
API routes for StratAssist V2
"""
import logging
import re
import requests
import openpyxl
import io
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, BackgroundTasks
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import desc
import uuid

from app.config import get_settings
from app.models import schemas, database
from app.services.graphify_parser import get_graphify_parser
from app.services.pipeline import run_company_pipeline, get_company_profile
from app.services.typst_report import build_typst_source, compile_typst_to_pdf, typst_available

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["stratassist"])

settings = get_settings()


def get_db(request=None):
    """Get database session"""
    if hasattr(request.app.state if request else None, 'session_factory'):
        SessionLocal = request.app.state.session_factory
    else:
        # Fallback
        engine = database.init_db(settings.DATABASE_URL)
        SessionLocal = database.get_session_factory(engine)

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/health", response_model=schemas.HealthCheckResponse)
async def health_check():
    """Health check endpoint - also reports whether the local Ollama server is reachable
    and whether the GraphRAG embedding model has been pulled."""
    ollama_ready = False
    embeddings_ready = False
    try:
        r = requests.get(f"{settings.OLLAMA_BASE_URL}/api/tags", timeout=2)
        ollama_ready = r.status_code == 200
        if ollama_ready:
            models = [m.get("name", "") for m in r.json().get("models", [])]
            embeddings_ready = any(m.split(":")[0] == settings.OLLAMA_EMBED_MODEL for m in models)
    except requests.RequestException:
        pass

    return {
        "status": "healthy",
        "service": "StratAssist V2",
        "version": "2.0",
        "ollama_ready": ollama_ready,
        "typst_ready": typst_available(),
        "embeddings_ready": embeddings_ready
    }


@router.get("/companies", response_model=list[schemas.CompanyHistoryItem])
def list_companies(db: Session = Depends(get_db)):
    """Past analyses, most recent first"""
    companies = db.query(database.Company).order_by(desc(database.Company.created_at)).all()

    items = []
    for company in companies:
        insight = (
            db.query(database.CompanyInsight)
            .filter(database.CompanyInsight.company_id == company.company_id)
            .order_by(desc(database.CompanyInsight.created_at))
            .first()
        )
        result = (
            db.query(database.OutreachResult)
            .filter(database.OutreachResult.company_id == company.company_id)
            .order_by(desc(database.OutreachResult.created_at))
            .first()
        )
        items.append(schemas.CompanyHistoryItem(
            company_id=company.company_id,
            company_name=company.company_name,
            industry=company.industry,
            fit_score=insight.fit_score if insight else None,
            email_subject=result.email_subject if result else None,
            created_at=company.created_at
        ))
    return items


def _load_company_bundle(company_id: str, db: Session):
    """Fetches a company plus its latest research/insight/outreach rows - shared by
    the JSON detail view and the PDF report, so the query logic only lives once."""
    company = db.query(database.Company).filter(database.Company.company_id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    insight = (
        db.query(database.CompanyInsight)
        .filter(database.CompanyInsight.company_id == company_id)
        .order_by(desc(database.CompanyInsight.created_at))
        .first()
    )
    result = (
        db.query(database.OutreachResult)
        .filter(database.OutreachResult.company_id == company_id)
        .order_by(desc(database.OutreachResult.created_at))
        .first()
    )
    research = (
        db.query(database.CompanyResearch)
        .filter(database.CompanyResearch.company_id == company_id)
        .order_by(desc(database.CompanyResearch.created_at))
        .first()
    )
    return company, insight, result, research


@router.get("/companies/{company_id}", response_model=schemas.FullAnalysisResponse)
def get_company(company_id: str, db: Session = Depends(get_db)):
    """Full stored analysis for one past company"""
    company, insight, result, research = _load_company_bundle(company_id, db)

    fit_score = insight.fit_score if insight and insight.fit_score is not None else 0.0
    _, scored_against = get_company_profile(db)

    return schemas.FullAnalysisResponse(
        company_id=company.company_id,
        company_name=company.company_name,
        research={"summary": research.content if research else ""},
        pain_points=[insight.pain_points] if insight and insight.pain_points else [],
        fit_score=fit_score,
        email={
            "subject": result.email_subject if result else "",
            "body": result.email_body if result else ""
        },
        scored_against=scored_against,
        processing_time_seconds=0.0,
        status="success"
    )


@router.get("/companies/{company_id}/report")
def download_company_report(company_id: str, db: Session = Depends(get_db)):
    """The company report as a PDF, compiled on demand via Typst."""
    company, insight, result, research = _load_company_bundle(company_id, db)

    pain_points_text = str(insight.pain_points.get("data", "")) if insight and insight.pain_points else ""
    fit_score = insight.fit_score if insight and insight.fit_score is not None else 0.0
    _, scored_against = get_company_profile(db)

    source = build_typst_source(
        company.company_name, company.industry, company.location, company.website,
        research.content if research else "",
        insight.market_research if insight else "",
        pain_points_text,
        insight.fit_analysis if insight else "",
        fit_score,
        scored_against,
        company.checkpoints,
        outreach_subject=result.email_subject if result else "",
        outreach_body=result.email_body if result else "",
        generated_on=(company.created_at.strftime("%d %b %Y") if company.created_at else ""),
        strategy=company.strategy
    )
    try:
        pdf_bytes = compile_typst_to_pdf(source)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    filename = re.sub(r"[^A-Za-z0-9_.-]+", "_", company.company_name) + ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


def _extract_text_from_upload(content: bytes, filename: str) -> str:
    """Extracts readable text from an uploaded file. PDF/DOCX get real parsing
    (the libraries were already a dependency but unused); anything else falls
    back to treating it as plain text."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext == "pdf":
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(io.BytesIO(content))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as e:
            logger.error(f"PDF extraction failed for {filename}: {e}")

    if ext == "docx":
        try:
            from docx import Document
            doc = Document(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception as e:
            logger.error(f"DOCX extraction failed for {filename}: {e}")

    return content.decode("utf-8", errors="ignore")


def _save_one_upload(file_bytes: bytes, filename: str, db: Session) -> database.DocumentUpload:
    """Shared by every file in a multi-file upload - parses, stores, and returns the row."""
    upload_id = str(uuid.uuid4())

    file_path = f"{settings.UPLOAD_DIR}/{upload_id}_{filename}"
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    text_content = _extract_text_from_upload(file_bytes, filename)

    parser = get_graphify_parser(settings.GRAPH_OUTPUT_DIR)
    graph = parser.parse_document(text_content, filename)
    graph_path = parser.save_graph(graph, upload_id)

    db_upload = database.DocumentUpload(
        upload_id=upload_id,
        user_id="default_user",
        file_name=filename,
        file_type=filename.split(".")[-1] if "." in filename else "",
        file_path=file_path,
        file_size_bytes=len(file_bytes),
        status="completed",
        extracted_text=text_content[:5000],
        graph_json_path=str(graph_path),
        active=True
    )
    db.add(db_upload)
    db.add(database.KnowledgeGraph(
        upload_id=upload_id,
        graph_json=graph,
        entities_count=len(graph.get("nodes", [])),
        relationships_count=len(graph.get("edges", []))
    ))
    return db_upload


@router.post("/upload", response_model=list[schemas.DocumentUploadResponse])
async def upload_document(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    """Upload one or more BGCC documents - every active one is used together
    (concatenated) for fit scoring and email generation."""
    uploaded = []
    try:
        for file in files:
            logger.info(f"Uploading document: {file.filename}")
            content = await file.read()
            uploaded.append(_save_one_upload(content, file.filename, db))
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"Upload error: {e}")
        raise HTTPException(status_code=400, detail=str(e))

    return [
        schemas.DocumentUploadResponse(
            upload_id=u.upload_id,
            file_name=u.file_name,
            file_type=u.file_type,
            status=u.status,
            graph_json_path=u.graph_json_path,
            created_at=u.created_at,
            is_active=u.active
        )
        for u in uploaded
    ]


@router.get("/documents", response_model=list[schemas.DocumentUploadResponse])
def list_documents(db: Session = Depends(get_db)):
    """Uploaded 'teach it about your company' docs, most recent first. Every doc
    marked active is used together for fit scoring and email generation."""
    uploads = db.query(database.DocumentUpload).order_by(desc(database.DocumentUpload.created_at)).all()
    return [
        schemas.DocumentUploadResponse(
            upload_id=u.upload_id,
            file_name=u.file_name,
            file_type=u.file_type,
            status=u.status,
            graph_json_path=u.graph_json_path,
            created_at=u.created_at,
            is_active=bool(u.active)
        )
        for u in uploads
    ]


@router.patch("/documents/{upload_id}", response_model=schemas.DocumentUploadResponse)
def set_document_active(upload_id: str, request: schemas.DocumentActiveUpdate, db: Session = Depends(get_db)):
    """Toggle whether a doc is included in fit scoring/email context."""
    u = db.query(database.DocumentUpload).filter(database.DocumentUpload.upload_id == upload_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Document not found")
    u.active = request.active
    db.commit()
    return schemas.DocumentUploadResponse(
        upload_id=u.upload_id, file_name=u.file_name, file_type=u.file_type,
        status=u.status, graph_json_path=u.graph_json_path, created_at=u.created_at,
        is_active=bool(u.active)
    )


@router.delete("/documents/{upload_id}")
def delete_document(upload_id: str, db: Session = Depends(get_db)):
    """Removes a doc from the library - it stops counting toward fit scoring/email context."""
    u = db.query(database.DocumentUpload).filter(database.DocumentUpload.upload_id == upload_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Document not found")
    db.query(database.KnowledgeGraph).filter(database.KnowledgeGraph.upload_id == upload_id).delete()
    db.delete(u)
    db.commit()
    return {"status": "deleted", "upload_id": upload_id}


def _start_batch_job(db: Session, background_tasks: BackgroundTasks, rows: list[dict], guidance: Optional[str]) -> database.BatchJob:
    """Creates the BatchJob row and schedules _run_batch_job - shared by /analyze
    (a batch of one, so it gets the same live progress as a real batch run),
    /batch-analyze, and /batch-analyze-rows."""
    job = database.BatchJob(
        total=len(rows), status="running",
        row_status=[{"company_name": r["company_name"], "status": "pending"} for r in rows]
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(_run_batch_job, job.job_id, rows, guidance)
    return job


@router.post("/analyze", response_model=schemas.BatchJobResponse)
def analyze_company(
    request: schemas.CompanyInput,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Kick off analysis for one company in the background - poll /batch-jobs/{id}
    for live progress, then GET /companies/{company_id} (from company_ids) for the result."""
    row = {
        "company_name": request.company_name,
        "website": str(request.website) if request.website else None,
        "industry": request.industry,
        "location": request.location,
    }
    job = _start_batch_job(db, background_tasks, [row], request.guidance)
    return job


def _parse_batch_sheet(content: bytes) -> list[dict]:
    """Reads an uploaded .xlsx into a list of row dicts. First row must be headers
    and must include a 'company_name' column; website/industry/location are optional."""
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValueError("Spreadsheet is empty")

    headers = [str(h).strip().lower() if h else "" for h in rows[0]]
    if "company_name" not in headers:
        raise ValueError("Spreadsheet must have a 'company_name' column")

    out = []
    for row in rows[1:]:
        record = dict(zip(headers, row))
        name = record.get("company_name")
        if not name or not str(name).strip():
            continue
        out.append({
            "company_name": str(name).strip(),
            "website": str(record["website"]).strip() if record.get("website") else None,
            "industry": str(record["industry"]).strip() if record.get("industry") else None,
            "location": str(record["location"]).strip() if record.get("location") else None,
        })
    return out


def _run_batch_job(job_id: str, rows: list[dict], guidance: Optional[str] = None):
    """Runs in the background: works through every row sequentially, updating
    the BatchJob row after each one (and after each pipeline stage) so progress
    is visible while it runs."""
    engine = database.init_db(settings.DATABASE_URL)
    SessionLocal = database.get_session_factory(engine)
    db = SessionLocal()

    def set_row_status(index: int, **fields):
        """Replaces the whole row_status list (not an in-place mutation) so
        SQLAlchemy's change detection on the JSON column actually picks it up."""
        j = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
        updated = list(j.row_status or [])
        updated[index] = {**updated[index], **fields}
        j.row_status = updated
        db.commit()

    try:
        for index, row in enumerate(rows):
            job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
            job.current_company = row["company_name"]
            job.current_step = "Starting..."
            db.commit()
            set_row_status(index, status="running")

            def on_step(label: str, job_id=job_id):
                step_db = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
                step_db.current_step = label
                db.commit()

            try:
                result = run_company_pipeline(
                    row["company_name"], row["website"], row["industry"], row["location"],
                    db, guidance=guidance, on_step=on_step
                )
                job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
                job.completed += 1
                job.company_ids = (job.company_ids or []) + [result["company_id"]]
                db.commit()
                set_row_status(index, status="completed", company_id=result["company_id"])
            except Exception as e:
                logger.error(f"Batch row failed for {row['company_name']}: {e}")
                db.rollback()
                job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
                job.failed += 1
                db.commit()
                set_row_status(index, status="failed", error=str(e))

        job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
        job.status = "completed"
        job.current_company = None
        job.current_step = None
        job.finished_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


@router.post("/batch-analyze", response_model=schemas.BatchJobResponse)
async def batch_analyze(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    guidance: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Upload a spreadsheet of companies (column: company_name, optional: website/industry/location)
    and process all of them one by one in the background - safe to kick off and leave running overnight."""
    content = await file.read()
    try:
        rows = _parse_batch_sheet(content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not rows:
        raise HTTPException(status_code=400, detail="No valid rows found (need a 'company_name' column with values)")

    return _start_batch_job(db, background_tasks, rows, guidance)


@router.post("/batch-analyze-rows", response_model=schemas.BatchJobResponse)
def batch_analyze_rows(
    request: schemas.BatchRowsRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Companies entered directly in the sheet popup instead of an .xlsx upload."""
    rows = []
    for raw in request.rows:
        name = (raw.get("company_name") or "").strip()
        if not name:
            continue
        rows.append({
            "company_name": name,
            "website": (raw.get("website") or "").strip() or None,
            "industry": (raw.get("industry") or "").strip() or None,
            "location": (raw.get("location") or "").strip() or None,
        })

    if not rows:
        raise HTTPException(status_code=400, detail="No rows with a company name were entered")

    return _start_batch_job(db, background_tasks, rows, request.guidance)


@router.get("/batch-jobs", response_model=list[schemas.BatchJobResponse])
def list_batch_jobs(db: Session = Depends(get_db)):
    """Recent batch runs, most recent first"""
    jobs = db.query(database.BatchJob).order_by(desc(database.BatchJob.created_at)).limit(20).all()
    return jobs


@router.get("/batch-jobs/{job_id}", response_model=schemas.BatchJobResponse)
def get_batch_job(job_id: str, db: Session = Depends(get_db)):
    """Progress of one batch run - poll this while it works through the sheet"""
    job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Batch job not found")
    return job


@router.get("/companies/{company_id}/detail")
def get_company_detail(company_id: str, db: Session = Depends(get_db)):
    """Everything the dashboard detail view shows, in one call."""
    company, insight, result, research = _load_company_bundle(company_id, db)
    _, scored_against = get_company_profile(db)
    from app.services.typst_report import _clean_insights, _format_fit
    return {
        "company_id": company.company_id,
        "company_name": company.company_name,
        "industry": company.industry,
        "location": company.location,
        "website": company.website,
        "created_at": company.created_at,
        "fit_score": insight.fit_score if insight and insight.fit_score is not None else None,
        "scored_against": scored_against,
        "research_summary": research.content if research else "",
        "insights": _clean_insights(insight.market_research) if insight and insight.market_research else "",
        "pain_points": insight.pain_points.get("data", "") if insight and insight.pain_points else "",
        "fit": _format_fit(insight.fit_analysis) if insight and insight.fit_analysis else "",
        "email": {"subject": result.email_subject, "body": result.email_body} if result else None,
        "checkpoints": company.checkpoints or [],
        "strategy": company.strategy or {},
    }
