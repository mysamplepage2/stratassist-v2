"""
SQLAlchemy database models for StratAssist V2
"""
from sqlalchemy import create_engine, Column, String, Integer, DateTime, Text, Float, JSON, ForeignKey, Boolean, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime
import uuid

Base = declarative_base()


class User(Base):
    """User model"""
    __tablename__ = "users"

    user_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    uploads = relationship("DocumentUpload", back_populates="user")
    companies = relationship("Company", back_populates="user")


class DocumentUpload(Base):
    """BGCC document uploads"""
    __tablename__ = "document_uploads"

    upload_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.user_id"), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    status = Column(String(50), default="processing")
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    extracted_text = Column(Text, nullable=True)
    graph_json_path = Column(String(512), nullable=True)  # Path to graph.json
    active = Column(Boolean, default=True)  # included in fit-scoring/email context when True

    user = relationship("User", back_populates="uploads")
    graph_data = relationship("KnowledgeGraph", back_populates="upload")


class KnowledgeGraph(Base):
    """Parsed knowledge graph from documents"""
    __tablename__ = "knowledge_graphs"

    graph_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    upload_id = Column(String(36), ForeignKey("document_uploads.upload_id"), nullable=False)
    graph_json = Column(JSON, nullable=False)  # Full graph.json data
    entities_count = Column(Integer, default=0)
    relationships_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    upload = relationship("DocumentUpload", back_populates="graph_data")


class Company(Base):
    """Target companies for outreach"""
    __tablename__ = "companies"

    company_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.user_id"), nullable=False)
    company_name = Column(String(255), nullable=False)
    website = Column(String(255), nullable=True)
    industry = Column(String(100), nullable=True)
    location = Column(String(255), nullable=True)
    linkedin_url = Column(String(255), nullable=True)
    checkpoints = Column(JSON, nullable=True)  # per-stage pipeline status, so the report can show it later
    strategy = Column(JSON, nullable=True)  # strategy report sections (see services/strategy.py)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="companies")
    research_data = relationship("CompanyResearch", back_populates="company")
    insights = relationship("CompanyInsight", back_populates="company")
    results = relationship("OutreachResult", back_populates="company")


class CompanyResearch(Base):
    """Web research data from Playwright"""
    __tablename__ = "company_research"

    research_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id = Column(String(36), ForeignKey("companies.company_id"), nullable=False)
    research_type = Column(String(50), nullable=False)  # linkedin, website, news, etc
    content = Column(Text, nullable=False)
    source_url = Column(String(512), nullable=True)
    confidence_score = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    company = relationship("Company", back_populates="research_data")


class CompanyInsight(Base):
    """AI-generated insights from research"""
    __tablename__ = "company_insights"

    insight_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id = Column(String(36), ForeignKey("companies.company_id"), nullable=False)
    market_research = Column(Text, nullable=True)
    pain_points = Column(JSON, nullable=True)
    fit_analysis = Column(Text, nullable=True)
    fit_score = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    company = relationship("Company", back_populates="insights")


class OutreachResult(Base):
    """Generated outreach email"""
    __tablename__ = "outreach_results"

    result_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    company_id = Column(String(36), ForeignKey("companies.company_id"), nullable=False)
    email_subject = Column(String(255), nullable=False)
    email_body = Column(Text, nullable=False)
    personalization_score = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    company = relationship("Company", back_populates="results")


class BatchJob(Base):
    """Overnight batch run: an uploaded spreadsheet of companies processed one by one"""
    __tablename__ = "batch_jobs"

    job_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status = Column(String(50), default="running")  # running, completed, failed
    total = Column(Integer, default=0)
    completed = Column(Integer, default=0)
    failed = Column(Integer, default=0)
    current_company = Column(String(255), nullable=True)
    current_step = Column(String(255), nullable=True)
    company_ids = Column(JSON, default=list)  # company_id of each row processed, in order
    row_status = Column(JSON, default=list)  # live per-row status: [{company_name, status, company_id?, error?}]
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)


def init_db(database_url: str):
    """Initialize database"""
    if "sqlite" in database_url:
        engine = create_engine(
            database_url,
            echo=False,
            connect_args={"check_same_thread": False, "timeout": 30}
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()
    else:
        engine = create_engine(database_url, echo=False)

    Base.metadata.create_all(bind=engine)

    # ponytail: ad-hoc migration for columns added after the table already existed on
    # disk - create_all only creates missing tables, not missing columns on old ones.
    if "sqlite" in database_url:
        with engine.connect() as conn:
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(batch_jobs)")}
            if "current_step" not in cols:
                conn.exec_driver_sql("ALTER TABLE batch_jobs ADD COLUMN current_step VARCHAR(255)")
            if "company_ids" not in cols:
                conn.exec_driver_sql("ALTER TABLE batch_jobs ADD COLUMN company_ids JSON DEFAULT '[]'")
            if "row_status" not in cols:
                conn.exec_driver_sql("ALTER TABLE batch_jobs ADD COLUMN row_status JSON DEFAULT '[]'")
            company_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(companies)")}
            if "checkpoints" not in company_cols:
                conn.exec_driver_sql("ALTER TABLE companies ADD COLUMN checkpoints JSON")
            if "strategy" not in company_cols:
                conn.exec_driver_sql("ALTER TABLE companies ADD COLUMN strategy JSON")
            doc_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(document_uploads)")}
            if "active" not in doc_cols:
                conn.exec_driver_sql("ALTER TABLE document_uploads ADD COLUMN active BOOLEAN DEFAULT 1")
            conn.commit()

    return engine


def get_session_factory(engine):
    """Create session factory"""
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)
