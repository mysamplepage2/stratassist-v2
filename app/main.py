"""
StratAssist V2 - FastAPI main application
"""
import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from pathlib import Path

from datetime import datetime

from app.config import get_settings, validate_settings
from app.models.database import init_db, get_session_factory, BatchJob
from app.api import routes

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# Lifespan context manager
@asynccontextmanager
async def lifespan(app: FastAPI):
    """App startup and shutdown"""
    logger.info("Starting StratAssist V2...")

    # Startup
    settings = get_settings()

    # Validate configuration
    try:
        validate_settings()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        raise

    # Initialize database
    logger.info(f"Initializing database: {settings.DATABASE_URL}")
    engine = init_db(settings.DATABASE_URL)
    session_factory = get_session_factory(engine)

    # Store in app state
    app.state.db_engine = engine
    app.state.session_factory = session_factory

    # Any batch job still "running" belonged to a previous process that died -
    # its background task is gone, so it will never progress or complete.
    db = session_factory()
    try:
        orphaned = db.query(BatchJob).filter(BatchJob.status == "running").all()
        for job in orphaned:
            job.status = "failed"
            job.finished_at = datetime.utcnow()
        if orphaned:
            db.commit()
            logger.info(f"Marked {len(orphaned)} orphaned batch job(s) as failed")
    finally:
        db.close()

    logger.info("✅ StratAssist V2 ready!")

    yield

    # Shutdown
    logger.info("Shutting down StratAssist V2...")
    if hasattr(app.state, 'db_engine'):
        app.state.db_engine.dispose()
    logger.info("Goodbye!")


# Create FastAPI app
app = FastAPI(
    title="StratAssist V2",
    description="B2B Sales Intelligence Pipeline with GraphQL Knowledge Graphs",
    version="2.0.0",
    lifespan=lifespan
)

# Get settings
settings = get_settings()

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(routes.router)

# Web UI (static, vanilla JS against /api/v1)
app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": "StratAssist V2",
        "version": "2.0.0",
        "status": "running",
        "docs": "/docs",
        "ui": "/ui"
    }


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower()
    )
