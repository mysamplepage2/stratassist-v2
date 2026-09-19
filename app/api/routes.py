"""
API routes for StratAssist V2
"""
import logging
import time
import requests
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc
import uuid

from app.config import get_settings
from app.models import schemas, database
from app.services.graphify_parser import get_graphify_parser
from app.services.playwright_research import research_company_sync
from app.services.llm_chains import get_chains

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

    return schemas.FullAnalysisResponse(
        company_id=company.company_id,
        company_name=company.company_name,
        research={"summary": research.content if research else ""},
        pain_points=[insight.pain_points] if insight and insight.pain_points else [],
        fit_score=insight.fit_score if insight and insight.fit_score is not None else 0.0,
        email={
            "subject": result.email_subject if result else "",
            "body": result.email_body if result else ""
        },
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
    start_time = time.time()

    try:
        logger.info(f"Analyzing company: {request.company_name}")

        company_id = str(uuid.uuid4())

        # Store company
        db_company = database.Company(
            company_id=company_id,
            user_id="default_user",
            company_name=request.company_name,
            website=str(request.website) if request.website else None,
            industry=request.industry,
            location=request.location
        )
        db.add(db_company)
        db.flush()

        # Research company (synchronous wrapper)
        logger.info(f"Researching {request.company_name}...")
        research_data = research_company_sync(request.company_name)

        # Store research
        db_research = database.CompanyResearch(
            company_id=company_id,
            research_type="web_scrape",
            content=str(research_data),
            confidence_score=0.7
        )
        db.add(db_research)

        # Get LLM chains
        chains = get_chains(
            settings.OLLAMA_BASE_URL,
            settings.OLLAMA_MODEL_MAIN,
            settings.OLLAMA_MODEL_FAST,
            settings.OLLAMA_TEMPERATURE
        )

        # Process research
        logger.info("Processing research...")
        research_result = chains.process_research(
            request.company_name,
            str(research_data.get("summary", ""))
        )

        # Analyze pain points
        logger.info("Analyzing pain points...")
        pain_points_result = chains.analyze_pain_points(
            request.company_name,
            request.industry or "Technology",
            str(research_result),
            "{}"  # Knowledge graph would go here
        )

        # Analyze fit
        logger.info("Analyzing fit...")
        fit_result = chains.analyze_fit(
            request.company_name,
            str(pain_points_result),
            "{}"  # BGCC capabilities
        )

        # Generate email
        logger.info("Generating email...")
        email_result = chains.generate_email(
            request.company_name,
            "Company being analyzed",
            str(pain_points_result),
            "BGCC can help with strategy",
            "Schedule a discovery call"
        )

        # Store insights
        db_insight = database.CompanyInsight(
            company_id=company_id,
            market_research=str(research_result),
            pain_points={"data": str(pain_points_result)},
            fit_analysis=str(fit_result),
            fit_score=7.5  # Default score
        )
        db.add(db_insight)

        # Parse email
        email_body = email_result.get("email", "")
        email_subject = "Business Growth Opportunity"
        if "SUBJECT:" in email_body:
            parts = email_body.split("BODY:")
            if len(parts) > 1:
                email_subject = parts[0].replace("SUBJECT:", "").strip()
                email_body = parts[1].strip()

        # Store result
        db_result = database.OutreachResult(
            company_id=company_id,
            email_subject=email_subject,
            email_body=email_body,
            personalization_score=0.85
        )
        db.add(db_result)
        db.commit()

        processing_time = time.time() - start_time
        logger.info(f"Analysis complete: {request.company_name} ({processing_time:.2f}s)")

        return schemas.FullAnalysisResponse(
            company_id=company_id,
            company_name=request.company_name,
            research=research_data,
            pain_points=[{"data": str(pain_points_result)}],
            fit_score=7.5,
            email={
                "subject": email_subject,
                "body": email_body
            },
            processing_time_seconds=processing_time,
            status="success"
        )

    except Exception as e:
        logger.error(f"Analysis error: {e}")
        raise HTTPException(status_code=400, detail=str(e))
