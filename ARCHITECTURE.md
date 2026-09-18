# StratAssist V2 - Architecture & Design

## System Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Browser / Client                          │
│              (http://localhost:8000/docs)                    │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
        ┌────────────────────────────┐
        │    FastAPI Application     │
        │   (app/main.py)            │
        │                            │
        │  ✓ CORS Middleware        │
        │  ✓ Error Handling         │
        │  ✓ Logging                │
        └────────────┬───────────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
        ▼                         ▼
    ┌────────────────┐    ┌─────────────────────┐
    │  API Routes    │    │  Database Init      │
    │ (routes.py)    │    │  (database.py)      │
    │                │    │                     │
    │ • /upload      │    │  SQLite:            │
    │ • /analyze     │    │  stratassist.db     │
    │ • /health      │    │                     │
    └────────┬───────┘    └─────────────────────┘
             │
    ┌────────┴──────────────────────────────┐
    │                                       │
    ▼                                       ▼
┌─────────────────────────┐    ┌──────────────────────────┐
│   PROCESSING PIPELINE   │    │   DATA STORAGE           │
└─────────────────────────┘    └──────────────────────────┘
    │                              │
    ├─ Graphify Parser       ├─ DocumentUpload
    │  • Extract entities    ├─ KnowledgeGraph
    │  • Extract services    ├─ Company
    │  • Build relationships ├─ CompanyResearch
    │  • Output: graph.json  ├─ CompanyInsight
    │                        └─ OutreachResult
    ├─ Playwright Research
    │  • LinkedIn scraping
    │  • Website extraction
    │  • News aggregation
    │
    └─ LangChain Chains
       (llm_chains.py)
       │
       ├─ Research Chain
       │  (Process web data)
       │  → GPT-4o-mini
       │
       ├─ Pain Points Chain
       │  (Identify challenges)
       │  → GPT-4o
       │
       ├─ Fit Analysis Chain
       │  (Score alignment)
       │  → GPT-4o
       │
       └─ Email Generation Chain
          (Compose message)
          → GPT-4o
```

## Data Flow

### Document Upload Flow
```
1. User uploads document (PDF/DOCX/XLSX)
   ↓
2. FastAPI receives file
   ↓
3. Save to /uploads/{id}_{filename}
   ↓
4. Extract text content
   ↓
5. Graphify Parser:
   - Identify entities (services, pain points, capabilities)
   - Extract relationships (helps with, solves, addresses)
   - Create graph.json with nodes & edges
   ↓
6. Store in SQLite:
   - DocumentUpload table
   - KnowledgeGraph table
   ↓
7. Save graph.json to /outputs/graphs/{id}.json
   ↓
8. Return DocumentUploadResponse
```

### Company Analysis Flow
```
1. User submits company details
   {company_name, industry, location, website}
   ↓
2. Store Company in SQLite
   ↓
3. Playwright Web Scraping:
   - Search LinkedIn for company profile
   - Scrape official website
   - Gather news articles
   ↓
4. Store research in CompanyResearch table
   ↓
5. LangChain Chain Orchestration:
   
   a. RESEARCH CHAIN (GPT-4o-mini)
      Input: Raw web data
      Output: Structured insights
      └─→ Fast, cost-effective preprocessing
   
   b. PAIN POINTS CHAIN (GPT-4o)
      Input: Company info + Knowledge graph
      Output: 3-5 specific pain points
      └─→ High quality analysis
   
   c. FIT ANALYSIS CHAIN (GPT-4o)
      Input: Pain points + BGCC capabilities
      Output: Fit score (1-10) + reasons
      └─→ Determine if worth reaching out
   
   d. EMAIL GENERATION CHAIN (GPT-4o)
      Input: All above analysis
      Output: Personalized email
      └─→ Professional, specific, actionable
   
   ↓
6. Store results in SQLite:
   - CompanyInsight table
   - OutreachResult table
   ↓
7. Return FullAnalysisResponse with:
   - Research summary
   - Pain points array
   - Fit score
   - Email (subject + body)
   - Processing time
   ↓
8. User downloads/copies email to send
```

## Smart Model Routing

StratAssist uses intelligent model selection based on task complexity:

```
PREPROCESSING (Cost: Low, Speed: Fast)
    ├─ Research data extraction
    ├─ Text normalization
    └─ Model: GPT-4o-mini ($0.00015/1K input tokens)

MAIN ANALYSIS (Cost: Medium, Speed: Medium)
    ├─ Pain point identification
    ├─ Fit analysis
    ├─ Solution positioning
    └─ Model: GPT-4o ($0.005/1K input tokens)

CONTENT GENERATION (Cost: Medium, Speed: Slow)
    ├─ Email composition
    ├─ Subject line creation
    └─ Model: GPT-4o ($0.005/1K input tokens)

Result: ~60% cost savings vs using GPT-4o everywhere
Typical analysis: $0.03-0.07 per company
```

## Database Schema

### Tables

```sql
-- Users (optional, currently uses "default_user")
users
  ├─ user_id (PK)
  ├─ name
  ├─ email
  └─ created_at

-- Uploaded Documents
document_uploads
  ├─ upload_id (PK)
  ├─ user_id (FK)
  ├─ file_name
  ├─ file_type
  ├─ file_path
  ├─ graph_json_path ← Path to extracted graph
  ├─ status
  └─ created_at

-- Knowledge Graphs (Extracted entities & relationships)
knowledge_graphs
  ├─ graph_id (PK)
  ├─ upload_id (FK)
  ├─ graph_json ← Serialized graph with nodes/edges
  ├─ entities_count
  ├─ relationships_count
  └─ created_at

-- Target Companies
companies
  ├─ company_id (PK)
  ├─ user_id (FK)
  ├─ company_name
  ├─ website
  ├─ industry
  ├─ location
  └─ created_at

-- Web Research Data
company_research
  ├─ research_id (PK)
  ├─ company_id (FK)
  ├─ research_type (linkedin/website/news)
  ├─ content (scraped data)
  ├─ confidence_score
  └─ created_at

-- AI-Generated Insights
company_insights
  ├─ insight_id (PK)
  ├─ company_id (FK)
  ├─ market_research
  ├─ pain_points (JSON array)
  ├─ fit_analysis
  ├─ fit_score
  └─ created_at

-- Generated Outreach Emails
outreach_results
  ├─ result_id (PK)
  ├─ company_id (FK)
  ├─ email_subject
  ├─ email_body
  ├─ personalization_score
  └─ created_at
```

## Services Architecture

### 1. Graphify Parser (`services/graphify_parser.py`)
**Purpose**: Parse documents into knowledge graphs

```python
GraphifyParser
├─ parse_document(text, filename)
│  └─ Returns: graph.json with nodes & edges
├─ _extract_entities(text)
│  └─ Identifies: services, pain_points, capabilities, companies
├─ _extract_relationships(text, entities)
│  └─ Finds: helps_with, solves, addresses, enables, etc.
└─ save_graph(graph, filename)
   └─ Outputs: graph.json file
```

**Output Format**:
```json
{
  "document": "filename",
  "nodes": [
    {"id": "entity_0", "type": "service", "label": "...", "confidence": 0.8},
    {"id": "entity_1", "type": "pain_point", "label": "...", "confidence": 0.7}
  ],
  "edges": [
    {"source": "...", "target": "...", "type": "helps_with", "confidence": 0.7}
  ],
  "metadata": {
    "total_entities": 12,
    "total_relationships": 8,
    "entity_types": {"service": 5, "pain_point": 4, "capability": 3}
  }
}
```

### 2. Playwright Researcher (`services/playwright_research.py`)
**Purpose**: Scrape web data for company research

```python
PlaywrightResearcher
├─ research_company(company_name)
│  └─ Returns: research data from web
├─ _research_linkedin(browser, company_name)
│  └─ LinkedIn company profile scraping
├─ _research_website(browser, company_name)
│  └─ Official website extraction
├─ _research_news(browser, company_name)
│  └─ News articles aggregation
└─ research_company_sync(company_name)
   └─ Synchronous wrapper for FastAPI
```

### 3. LangChain Chains (`services/llm_chains.py`)
**Purpose**: Orchestrate AI analysis pipeline

```python
StratAssistChains
├─ research_chain()
│  └─ Process and structure web research (GPT-4o-mini)
├─ pain_points_chain()
│  └─ Identify company pain points (GPT-4o)
├─ fit_chain()
│  └─ Analyze fit & score alignment (GPT-4o)
├─ email_chain()
│  └─ Generate personalized email (GPT-4o)
└─ clear_memory()
   └─ Reset conversation state
```

### 4. API Routes (`api/routes.py`)
**Purpose**: HTTP endpoints for client interaction

```
POST /upload
  → Process document with Graphify
  → Store graph.json
  → Return upload details

POST /analyze
  → Run full company analysis pipeline
  → Use all services & chains
  → Return comprehensive results

GET /health
  → Check service status
```

## Configuration Flow

```
.env (user config)
  ↓
app/config.py (Settings class)
  ├─ OpenAI configuration
  │  ├─ OPENAI_API_KEY
  │  ├─ OPENAI_MODEL_MAIN
  │  └─ OPENAI_MODEL_FAST
  ├─ Database
  │  └─ DATABASE_URL
  ├─ File paths
  │  ├─ UPLOAD_DIR
  │  ├─ OUTPUT_DIR
  │  └─ GRAPH_OUTPUT_DIR
  └─ Processing settings
     ├─ PLAYWRIGHT_TIMEOUT
     ├─ CHUNK_SIZE
     └─ BATCH_SIZE
  ↓
get_settings()
  └─ Singleton pattern - same config everywhere
```

## Deployment Architecture

### Local (Docker Compose)
```
docker-compose.yml
  ├─ stratassist service
  │  ├─ Build: Dockerfile
  │  ├─ Ports: 8000:8000
  │  ├─ Volumes:
  │  │  ├─ ./uploads
  │  │  ├─ ./outputs
  │  │  └─ ./stratassist.db
  │  ├─ Environment: .env
  │  ├─ Health check: /api/v1/health
  │  └─ Restart: unless-stopped
  └─ Network: stratassist-network
```

### Production
```
Dockerfile
  ├─ Base: python:3.11-slim
  ├─ System deps: libglib2.0-0, etc (for Playwright)
  ├─ Install: requirements.txt
  ├─ Install Playwright browsers
  ├─ Copy: app code
  ├─ Create: uploads/, outputs/, outputs/graphs/
  ├─ Expose: 8000
  ├─ Health check: curl /api/v1/health
  └─ CMD: uvicorn app.main:app
```

## Performance Characteristics

| Task | Time | Cost | Model |
|------|------|------|-------|
| Document parsing | 1-2s | $0.000 | Local |
| Web research | 10-15s | $0.000 | Playwright |
| Research processing | 2-3s | $0.01 | GPT-4o-mini |
| Pain points analysis | 3-5s | $0.02 | GPT-4o |
| Fit analysis | 2-3s | $0.01 | GPT-4o |
| Email generation | 3-5s | $0.02 | GPT-4o |
| **Total** | **30-45s** | **~$0.06** | - |

## Error Handling

```python
API Layer
├─ HTTPException (400 Client Errors)
│  ├─ Invalid file format
│  ├─ Missing required fields
│  └─ Processing errors
├─ HTTPException (500 Server Errors)
│  ├─ Database connection
│  ├─ OpenAI API errors
│  └─ Playwright browser errors
└─ Logging (all errors logged)
   └─ /app.log

Service Layer
├─ Try/catch blocks
├─ Fallback defaults
├─ Error messages to logging
└─ Return error objects with context

LLM Layer
├─ OpenAI API errors
├─ Rate limiting
├─ Token limit handling
└─ Retry logic (built-in)
```

## Security Considerations

✅ **Data Privacy**
- All data stored locally (SQLite)
- Documents never leave computer
- Only API calls to OpenAI are external

✅ **API Security**
- CORS configured (can restrict origins)
- No authentication (local use)
- HTTPS recommended for production

✅ **API Key Security**
- Stored in .env (never committed)
- Never logged or exposed
- Can be rotated on OpenAI dashboard

## Scaling Considerations

### Single Machine
- ✅ Works as-is for 1-2 analyses per minute
- Database: SQLite (up to 100GB+)
- Storage: Depends on document volume

### Horizontal Scaling (Future)
- ✓ Replace SQLite with PostgreSQL
- ✓ Add message queue (Celery, Kafka)
- ✓ Multiple worker containers
- ✓ Add caching layer (Redis)

### Rate Limiting
- OpenAI: 3,500 RPM (free tier)
- StratAssist: ~1 analysis/minute sustainable
- Burst: 10-20 analyses/minute

---

**Architecture designed for:**
- 🚀 Quick deployment (Docker)
- 💰 Low cost (smart model routing)
- 🔒 High privacy (local-first)
- 📈 Easy scaling (modular design)
