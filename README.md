# StratAssist V2 🚀

**AI-Powered B2B Sales Intelligence Pipeline**

Generate personalized sales emails using document knowledge graphs, web research, and LangChain orchestration — runs entirely on your computer with a local Llama model via Ollama. No API key, no cost per run.

## Features

✨ **What It Does**
- 📄 Parse BGCC documents → Graphify knowledge graphs
- 🌐 Scrape web data (LinkedIn, websites, news) with Playwright
- 🧠 Company analysis with a local LLM (Ollama + Llama)
- 📧 Generate personalized sales emails
- 📊 Track all analysis in SQLite database
- 🖥️ Web dashboard at `/ui` — no API calls needed to use it
- 🐳 Deploy with Docker (one command)

## Tech Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | FastAPI + Uvicorn |
| **LLM Orchestration** | LangChain |
| **AI Models** | Ollama (local Llama, e.g. `llama3.1`) |
| **Web Scraping** | Playwright |
| **Document Parsing** | Graphify → graph.json |
| **Database** | SQLite (local, no setup) |
| **Packaging** | Docker + Docker Compose |

## Quick Start (no Docker)

### 1. Prerequisites
- Python 3.11+
- [Ollama](https://ollama.com/download) — the local LLM runtime

### 2. Setup

```bash
# Clone repo
git clone https://github.com/mysamplepage2/stratassist-v2.git
cd stratassist-v2

# Install Python deps
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install

# Pull the local model (one-time, ~5GB)
ollama pull llama3.1

# Config (defaults already point at Ollama, no key needed)
cp .env.example .env

# Run
python -m uvicorn app.main:app --reload
```

### 3. Use It
- Dashboard: **http://localhost:8000/ui**
- API docs: **http://localhost:8000/docs**

Ollama runs as a background service after install/pull — no need to start it manually. The dashboard shows a green "Ready" light once it's reachable.

## Quick Start (Docker)

Ollama still needs to run on your **host** machine (not inside the container) — install it from [ollama.com](https://ollama.com/download) and run `ollama pull llama3.1` first.

```bash
docker-compose up
```

The container talks to Ollama on your host via `host.docker.internal`. Then open **http://localhost:8000/ui**.

## API Endpoints

### Health Check
```bash
GET /api/v1/health
```
Also reports whether the local Ollama server is reachable (`ollama_ready`).

### Upload Document
```bash
POST /api/v1/upload
- file: text document (.txt/.md)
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

### Past Analyses
```bash
GET /api/v1/companies
GET /api/v1/companies/{company_id}
```
Browse or re-view previously generated results without re-running the pipeline.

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
LangChain Chains (orchestration, local Llama via Ollama)
    ├─ Research Chain
    ├─ Pain Points Chain
    ├─ Fit Analysis Chain
    └─ Email Generation Chain
    ↓
SQLite Database (storage)
    ↓
Output: Email + Analysis
```

## Configuration

Edit `.env`:

```env
# Local LLM (Ollama) - no API key needed
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL_MAIN=llama3.1
OLLAMA_MODEL_FAST=llama3.1

# Database
DATABASE_URL=sqlite:///stratassist.db

# Server
API_PORT=8000
DEBUG=false
```

Swap in a smaller/faster model for `OLLAMA_MODEL_FAST` (e.g. `llama3.2:1b`) if you want quicker research passes and only need full quality for the final email.

## Project Structure

```
stratassist-v2/
├── app/
│   ├── main.py                      # FastAPI app, mounts /ui
│   ├── config.py                    # Settings
│   ├── static/
│   │   └── index.html               # Web dashboard
│   ├── services/
│   │   ├── llm_chains.py            # LangChain orchestration (Ollama)
│   │   ├── graphify_parser.py       # Document parsing
│   │   └── playwright_research.py   # Web scraping
│   ├── models/
│   │   ├── database.py              # SQLAlchemy models
│   │   └── schemas.py               # Pydantic schemas
│   └── api/
│       └── routes.py                # API endpoints
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md                        # This file
```

## Testing

```bash
# Test health (also confirms Ollama is reachable)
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

Analysis takes a few minutes on CPU — it's running a real LLM locally, not calling a fast hosted API.

## Privacy & Security

✅ **Fully Local**
- All data stored locally (SQLite)
- Documents never leave your computer
- The LLM itself runs on your machine (Ollama) — no text is sent to any AI provider
- Only outbound network calls are the web research step (Playwright fetching public company pages)

✅ **No Account, No Cost**
- No API key, no signup, no per-run cost
- No tracking or analytics

## Troubleshooting

### "AI engine offline" / `ollama_ready: false`
Ollama isn't running or the model isn't pulled. Check:
```bash
ollama list          # is llama3.1 there?
ollama pull llama3.1 # if not
```
Ollama runs as a background service once installed — if `ollama list` fails entirely, reinstall from [ollama.com](https://ollama.com/download).

### Docker container can't reach Ollama
Ollama must run on your **host**, not in a container. Confirm `docker-compose.yml` has the `host.docker.internal` extra_hosts entry (already included) and that `ollama serve` is reachable on the host at port 11434.

### Port 8000 in use
```bash
python -m uvicorn app.main:app --reload --port 8001
```
Or for Docker, edit `docker-compose.yml`:
```yaml
ports:
  - "3000:8000"
```

### Analysis is slow
Expected on CPU — local inference is much slower than a hosted API. Use a smaller model (e.g. `llama3.2:1b`) for `OLLAMA_MODEL_FAST`, or run on a machine with a GPU Ollama can use.

## Next Steps

1. **Go to `/ui`** for the dashboard, or `/docs` for the interactive API
2. **Upload documents** to build knowledge graphs
3. **Analyze companies** and generate emails
4. **Browse history** via the dashboard or `GET /api/v1/companies`

## Contributing

This is a personal project. Feel free to customize and improve it!

## License

Open source - use and modify freely!

---

**Made with ❤️ by Raghav**
