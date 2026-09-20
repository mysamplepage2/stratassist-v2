"""
API routes for StratAssist V2
"""
import logging
import requests
import openpyxl
import io
from datetime import datetime
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import desc
import uuid

from app.config import get_settings
from app.models import schemas, database
from app.services.graphify_parser import get_graphify_parser
from app.services.pipeline import run_company_pipeline, build_report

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
    """Health check endpoint - also reports whether the local Ollama server is reachable"""
    ollama_ready = False
    try:
        r = requests.get(f"{settings.OLLAMA_BASE_URL}/api/tags", timeout=2)
        ollama_ready = r.status_code == 200
    except requests.RequestException:
        pass

    return {
        "status": "healthy",
        "service": "StratAssist V2",
        "version": "2.0",
        "ollama_ready": ollama_ready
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


@router.get("/companies/{company_id}", response_model=schemas.FullAnalysisResponse)
def get_company(company_id: str, db: Session = Depends(get_db)):
    """Full stored analysis for one past company"""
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

    pain_points_text = str(insight.pain_points.get("data", "")) if insight and insight.pain_points else ""
    fit_score = insight.fit_score if insight and insight.fit_score is not None else 0.0

    report = build_report(
        company.company_name, company.industry, company.location, company.website,
        research.content if research else "",
        insight.market_research if insight else "",
        pain_points_text,
        insight.fit_analysis if insight else "",
        fit_score
    )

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
        report=report,
        processing_time_seconds=0.0,
        status="success"
    )


@router.post("/upload", response_model=schemas.DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Upload BGCC document and extract knowledge graph"""
    try:
        logger.info(f"Uploading document: {file.filename}")

        upload_id = str(uuid.uuid4())

        # Read file content
        content = await file.read()

        # Save file
        file_path = f"{settings.UPLOAD_DIR}/{upload_id}_{file.filename}"
        with open(file_path, "wb") as f:
            f.write(content)

        # Extract text (simple implementation)
        text_content = content.decode("utf-8", errors="ignore")

        # Parse with Graphify
        parser = get_graphify_parser(settings.GRAPH_OUTPUT_DIR)
        graph = parser.parse_document(text_content, file.filename)
        graph_path = parser.save_graph(graph, upload_id)

        # Store in database
        db_upload = database.DocumentUpload(
            upload_id=upload_id,
            user_id="default_user",
            file_name=file.filename,
            file_type=file.filename.split(".")[-1],
            file_path=file_path,
            file_size_bytes=len(content),
            status="completed",
            extracted_text=text_content[:5000],
            graph_json_path=str(graph_path)
        )
        db.add(db_upload)

        # Store graph data
        db_graph = database.KnowledgeGraph(
            upload_id=upload_id,
            graph_json=graph,
            entities_count=len(graph.get("nodes", [])),
            relationships_count=len(graph.get("edges", []))
        )
        db.add(db_graph)
        db.commit()

        logger.info(f"Document uploaded: {upload_id}")

        return schemas.DocumentUploadResponse(
            upload_id=upload_id,
            file_name=file.filename,
            file_type=db_upload.file_type,
            status="completed",
            graph_json_path=str(graph_path),
            created_at=db_upload.created_at
        )

    except Exception as e:
        logger.error(f"Upload error: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/analyze", response_model=schemas.FullAnalysisResponse)
def analyze_company(
    request: schemas.CompanyInput,
    db: Session = Depends(get_db)
):
    """Analyze company and generate personalized email"""
    try:
        result = run_company_pipeline(
            request.company_name,
            str(request.website) if request.website else None,
            request.industry,
            request.location,
            db
        )
        return schemas.FullAnalysisResponse(**result)
    except Exception as e:
        logger.error(f"Analysis error: {e}")
        raise HTTPException(status_code=400, detail=str(e))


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


def _run_batch_job(job_id: str, rows: list[dict]):
    """Runs in the background: works through every row sequentially, updating
    the BatchJob row after each one so progress is visible while it runs."""
    engine = database.init_db(settings.DATABASE_URL)
    SessionLocal = database.get_session_factory(engine)
    db = SessionLocal()
    try:
        for row in rows:
            job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
            job.current_company = row["company_name"]
            db.commit()

            try:
                run_company_pipeline(row["company_name"], row["website"], row["industry"], row["location"], db)
                job.completed += 1
            except Exception as e:
                logger.error(f"Batch row failed for {row['company_name']}: {e}")
                db.rollback()
                job.failed += 1

            db.commit()

        job = db.query(database.BatchJob).filter(database.BatchJob.job_id == job_id).first()
        job.status = "completed"
        job.current_company = None
        job.finished_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


@router.post("/batch-analyze", response_model=schemas.BatchJobResponse)
async def batch_analyze(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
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

    job = database.BatchJob(total=len(rows), status="running")
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(_run_batch_job, job.job_id, rows)

    return schemas.BatchJobResponse(
        job_id=job.job_id,
        status=job.status,
        total=job.total,
        completed=job.completed,
        failed=job.failed,
        current_company=job.current_company,
        created_at=job.created_at,
        finished_at=job.finished_at
    )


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
