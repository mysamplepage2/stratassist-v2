# StratAssist V2 🚀

**AI-Powered B2B Sales Intelligence Pipeline**

Generate personalized sales emails in minutes using document knowledge graphs, web research, and LangChain orchestration.

## Features

✨ **What It Does**
- 📄 Parse BGCC documents → Graphify knowledge graphs
- 🌐 Scrape web data (LinkedIn, websites, news) with Playwright
- 🧠 Intelligent company analysis with OpenAI (smart routing)
- 📧 Generate personalized sales emails
- 📊 Track all analysis in SQLite database
- 🐳 Deploy with Docker (one command)

## Tech Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | FastAPI + Uvicorn |
| **LLM Orchestration** | LangChain |
| **AI Models** | OpenAI (GPT-4o + GPT-4o-mini) |
| **Web Scraping** | Playwright |
| **Document Parsing** | Graphify → graph.json |
| **Database** | SQLite (local, no setup) |
| **Packaging** | Docker + Docker Compose |

## Quick Start

### 1. Prerequisites
- Docker Desktop (https://docker.com/products/docker-desktop)
- OpenAI API Key (https://platform.openai.com/api-keys)

### 2. Setup (3 steps)

```bash
# Clone repo
git clone https://github.com/raghavkariaya/stratassist-v2.git
cd stratassist-v2

# Copy and edit .env
cp .env.example .env
# Edit .env and add your OpenAI API key

# Run (that's it!)
docker-compose up
```

### 3. Use It
Go to: **http://localhost:8000/docs**

## API Endpoints

### Health Check
```bash
GET /api/v1/health
```

### Upload Document
```bash
POST /api/v1/upload
- file: PDF/DOCX/XLSX
```
Extracts knowledge graph → `graph.json`

### Analyze Company
```bash
POST /api/v1/analyze
{
  "company_name": "Nexaura",
  "industry": "AI/ML",
  "location": "San Francisco"
}
```
Returns: Market research + pain points + fit score + email

## Pipeline Flow

```
Document Upload
    ↓
Graphify Parser → graph.json (entities + relationships)
    ↓
Company Input
    ↓
Playwright Research (web scraping)
    ↓
LangChain Chains (orchestration)
    ├─ Research Chain (GPT-4o-mini)
    ├─ Pain Points Chain (GPT-4o)
    ├─ Fit Analysis Chain (GPT-4o)
    └─ Email Generation Chain (GPT-4o)
    ↓
SQLite Database (storage)
    ↓
Output: Email + Analysis
```

## Configuration

Edit `.env`:

```env
# OpenAI API
OPENAI_API_KEY=sk-your-key
OPENAI_MODEL_MAIN=gpt-4o
OPENAI_MODEL_FAST=gpt-4o-mini

# Database
DATABASE_URL=sqlite:///stratassist.db

# Server
API_PORT=8000
DEBUG=false
```

## Output Examples

### graph.json (Knowledge Graph)
```json
{
  "nodes": [
    {"id": "entity_0", "type": "service", "label": "Strategic consulting"},
    {"id": "entity_1", "type": "pain_point", "label": "Go-to-market challenges"}
  ],
  "edges": [
    {"source": "service", "target": "pain_point", "type": "addresses"}
  ],
  "metadata": {
    "total_entities": 12,
    "total_relationships": 8
  }
}
```

### Analysis Response
```json
{
  "company_name": "Nexaura",
  "research": {...},
  "pain_points": [...],
  "fit_score": 8.2,
  "email": {
    "subject": "Accelerating Nexaura's Enterprise Growth",
    "body": "Hi Team...[personalized message]..."
  },
  "processing_time_seconds": 45.3
}
```

## Project Structure

```
stratassist-v2/
├── app/
│   ├── main.py              # FastAPI app
│   ├── config.py            # Settings
│   ├── services/
│   │   ├── llm_chains.py   # LangChain orchestration
│   │   ├── graphify_parser.py  # Document parsing
│   │   ├── playwright_research.py  # Web scraping
│   │   └── content_gen.py   # Email generation
│   ├── models/
│   │   ├── database.py      # SQLAlchemy models
│   │   └── schemas.py       # Pydantic schemas
│   └── api/
│       └── routes.py        # API endpoints
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── FRIEND_SETUP.md          # Setup guide for friends
└── README.md                # This file
```

## Development

### Without Docker

```bash
# Setup
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install

# Config
cp .env.example .env
# Edit .env

# Run
python -m uvicorn app.main:app --reload
```

### Testing

```bash
# Test health
curl http://localhost:8000/api/v1/health

# Test company analysis
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "company_name": "Nexaura",
    "industry": "AI/ML",
    "location": "San Francisco"
  }'
```

## Cost Estimation

Using OpenAI with smart routing:

| Task | Cost |
|------|------|
| Company research + analysis | $0.02-0.05 |
| Email generation | $0.01-0.02 |
| **Total per company** | **~$0.03-0.07** |

Free tier: $5 = ~75-150 analyses

## Deployment

### Local Docker
```bash
docker-compose up
```

### Production (Cloud)
```bash
# Build image
docker build -t stratassist:latest .

# Push to registry
docker tag stratassist:latest your-registry/stratassist:latest
docker push your-registry/stratassist:latest

# Deploy to cloud (Vercel, Railway, Heroku, etc)
```

## Smart Routing

StratAssist V2 uses intelligent model selection:

- **Research**: GPT-4o-mini (fast, cost-effective)
- **Analysis**: GPT-4o (better quality)
- **Email**: GPT-4o (highest quality)

Saves ~60% on API costs vs using GPT-4o everywhere.

## Privacy & Security

✅ **Local First**
- All data stored locally (SQLite)
- Documents never leave your computer
- Only API calls go to OpenAI

✅ **No Account Required**
- Just need OpenAI API key
- No service accounts or signups
- No tracking or analytics

## Troubleshooting

### Docker won't start
```bash
docker-compose up --build
```

### Port 8000 in use
Edit `docker-compose.yml`:
```yaml
ports:
  - "3000:8000"  # Use port 3000
```

### API key errors
- Verify API key is correct
- Check OpenAI account has credits
- Generate new key if needed

## Next Steps

1. **Read FRIEND_SETUP.md** for detailed setup instructions
2. **Go to /docs** to see interactive API documentation
3. **Upload documents** to build knowledge graphs
4. **Analyze companies** and generate emails
5. **Monitor costs** on OpenAI dashboard

## Contributing

This is a personal project built for friends. Feel free to customize and improve it!

## License

Open source - use and modify freely!

---

**Made with ❤️ by Raghav**

Questions? Reach out or check FRIEND_SETUP.md for troubleshooting.
