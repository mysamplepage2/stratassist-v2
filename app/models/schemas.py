"""
Pydantic schemas for API validation
"""
from pydantic import BaseModel, EmailStr, HttpUrl, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class DocumentUploadResponse(BaseModel):
    """Document upload response"""
    upload_id: str
    file_name: str
    file_type: str
    status: str
    graph_json_path: Optional[str] = None
    created_at: datetime
    is_active: bool = False  # whether this doc counts toward fit scoring/email context

    class Config:
        from_attributes = True


class DocumentActiveUpdate(BaseModel):
    """Toggle a document's active state"""
    active: bool


class CompanyInput(BaseModel):
    """Company input for analysis"""
    company_name: str = Field(..., min_length=1, max_length=255)
    website: Optional[HttpUrl] = None
    industry: Optional[str] = None
    location: Optional[str] = None
    guidance: Optional[str] = None


class BatchRowsRequest(BaseModel):
    """Companies entered directly in the sheet popup instead of an .xlsx upload"""
    rows: List[Dict[str, Optional[str]]]
    guidance: Optional[str] = None


class CompanyResearchResponse(BaseModel):
    """Company research response"""
    company_id: str
    company_name: str
    website: Optional[str]
    industry: Optional[str]
    location: Optional[str]
    research_summary: str
    sources: List[str]
    created_at: datetime

    class Config:
        from_attributes = True


class PainPointsAnalysisResponse(BaseModel):
    """Pain points analysis response"""
    analysis_id: str
    company_name: str
    pain_points: List[Dict[str, Any]]
    fit_score: float
    key_opportunities: List[str]
    created_at: datetime

    class Config:
        from_attributes = True


class OutreachEmailResponse(BaseModel):
    """Generated outreach email response"""
    result_id: str
    company_name: str
    email_subject: str
    email_body: str
    personalization_score: Optional[float] = None
    created_at: datetime

    class Config:
        from_attributes = True


class FullAnalysisResponse(BaseModel):
    """Complete analysis response"""
    company_id: str
    company_name: str
    research: Dict[str, Any]
    pain_points: List[Dict[str, Any]]
    fit_score: float
    email: Dict[str, str]
    graph_data: Optional[Dict[str, Any]] = None
    scored_against: Optional[str] = None
    processing_time_seconds: float
    status: str = "success"


class BatchJobResponse(BaseModel):
    """Status of an overnight batch run"""
    job_id: str
    status: str  # running, completed
    total: int
    completed: int
    failed: int
    current_company: Optional[str] = None
    current_step: Optional[str] = None
    company_ids: List[str] = []
    row_status: List[Dict[str, Any]] = []
    created_at: datetime
    finished_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class HealthCheckResponse(BaseModel):
    """Health check response"""
    status: str
    service: str
    version: str = "2.0"
    ollama_ready: bool = False
    typst_ready: bool = False
    embeddings_ready: bool = False


class CompanyHistoryItem(BaseModel):
    """One row in the past-analyses list"""
    company_id: str
    company_name: str
    industry: Optional[str] = None
    fit_score: Optional[float] = None
    email_subject: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
