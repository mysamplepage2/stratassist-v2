# StratAssist V2 🚀

**AI-Powered B2B Sales Intelligence Pipeline**

Generate personalized sales emails using document knowledge graphs, web research, and LangChain orchestration — runs entirely on your computer with a local Llama model via Ollama. No API key, no cost per run.

## Features

✨ **What It Does**
- 📄 Parse BGCC documents → Graphify knowledge graphs
- 🌐 Scrape web data (LinkedIn, websites, news) with Playwright
- 🧠 Company analysis with a local LLM (Ollama + Llama)
- 🕸️ GraphRAG retrieval: builds a small knowledge graph from scraped pages and your company docs, retrieves only the relevant facts per prompt instead of dumping everything
- 📧 Generate personalized sales emails
- 📄 Designed PDF reports (Typst): SCQA executive summary, PESTEL, Five Forces, 3Cs, business model canvas, value chain, VRIO, 7S, SWOT/TOWS, BCG/GE, Ansoff, roadmap, risk matrix, balanced scorecard, and a copy-ready outreach draft - with per-stage pipeline checkpoints
- 📊 Track all analysis in SQLite database
- 🖥️ Web dashboard at `/ui` — no API calls needed to use it, with a company detail view
- 🐳 Deploy with Docker (one command)

## Tech Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | FastAPI + Uvicorn |
| **LLM Orchestration** | LangChain |
| **GraphRAG** | networkx (graph) + Ollama embeddings (`nomic-embed-text`) |
| **AI Models** | Ollama (`qwen3.5:4b` quality, `llama3.2:1b` fast preprocessing) |
| **Web Scraping** | Playwright |
| **Document Parsing** | Graphify → graph.json |
| **Reports** | Typst (compiled to PDF on demand) |
| **Database** | SQLite (local, no setup) |
| **Packaging** | Docker + Docker Compose |

## Quick Start (no Docker)

Never used a terminal before? Follow every step in order — each one has a checkpoint telling you what success looks like before you move to the next.

### 1. Install four programs

- **Git** — [git-scm.com/downloads](https://git-scm.com/downloads). Click through the installer with default options.
- **Python 3.11+** — [python.org/downloads](https://python.org/downloads). On the first install screen, **check the box "Add Python to PATH"** before clicking Install — this is the single most common thing beginners miss.
- **Ollama** — [ollama.com/download](https://ollama.com/download). Click through the installer. It starts running in the background automatically; you don't need to open it again.
- **Typst** — [typst.app/docs](https://typst.app/docs) (used to generate PDF reports). After installing, make sure `typst` is on your PATH — **close and reopen your terminal** afterward, since PATH changes don't apply to windows already open.

### 2. Open a terminal

- **Windows:** press the Start key, type `PowerShell`, press Enter.
- **Mac:** press `Cmd+Space`, type `Terminal`, press Enter.

Every command below gets typed into this window, one line at a time, pressing Enter after each.

### 3. Check the installs worked

```bash
git --version
python --version
```
(Mac: if `python --version` says "command not found", use `python3` instead for every `python` command below.)

**Checkpoint:** both commands should print a version number. If `git` or `python` says "not recognized" / "command not found", the install in step 1 didn't finish — reinstall and make sure to check "Add to PATH" for Python.

### 4. Download the code

```bash
git clone https://github.com/mysamplepage2/stratassist-v2.git
cd stratassist-v2
```
**Checkpoint:** your terminal prompt now ends with `stratassist-v2`.

### 5. Install the app's dependencies

**Windows (PowerShell):**
```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
playwright install
```

**Mac/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install
```

**Checkpoint:** your prompt now starts with `(venv)`. If `pip install` or `playwright install` shows a wall of red text, scroll up and read the first error line — it's almost always one missing system package named in the message.

### 6. Pull the AI models (one-time, ~4.5GB download)

```bash
ollama pull qwen3.5:4b
ollama pull llama3.2:1b
ollama pull nomic-embed-text
```
`qwen3.5:4b` (~3.3GB) is the main quality model - it runs comfortably on 16GB RAM. `llama3.2:1b`
(~1.3GB) handles quick preprocessing. `nomic-embed-text` (~274MB) powers GraphRAG retrieval - without
it, research still works but falls back to unranked facts instead of similarity-ranked ones.

For a bigger quality model on a machine with more RAM, pull `qwen3.5:9b` and set `OLLAMA_MODEL_MAIN=qwen3.5:9b` in `.env`.

**Checkpoint:** wait for all three to say `success`. Size and your internet speed decide how long this takes — it can be a while.

### 7. Set up configuration

```bash
cp .env.example .env
```
(Windows PowerShell: use `copy .env.example .env` instead.)

Nothing to edit — the defaults already point at your local Ollama.

### 8. Run it

```bash
python -m uvicorn app.main:app --reload
```
**Checkpoint:** the last line should say `Uvicorn running on http://0.0.0.0:8000`. Leave this terminal window open — closing it stops the app.

### 9. Open the dashboard

Go to **http://localhost:8000/ui** in your browser.

**Checkpoint:** top-right corner shows a green dot and "Ready" (give it a few seconds). If it says "AI engine offline" instead, see Troubleshooting below.

## Quick Start (Docker)

Ollama still needs to run on your **host** machine (not inside the container) — install it from [ollama.com](https://ollama.com/download) and run `ollama pull qwen3.5:4b && ollama pull llama3.2:1b` first.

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
- file: any document (.pdf and .docx are parsed properly; everything else is read as plain text)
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
Runs in the background (same as a batch run of one) and returns immediately with a `job_id` -
poll `GET /api/v1/batch-jobs/{job_id}` for live progress, then `GET /api/v1/companies/{company_id}`
(from `company_ids` once completed) for the result.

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
OLLAMA_MODEL_MAIN=qwen3.5:4b
OLLAMA_MODEL_FAST=llama3.2:1b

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

# Start a company analysis - returns a job_id immediately, runs in the background
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "company_name": "Nexaura",
    "industry": "AI/ML",
    "location": "San Francisco"
  }'

# Poll progress with the job_id from above
curl http://localhost:8000/api/v1/batch-jobs/<job_id>
```

Analysis takes a while on CPU — it's running a real LLM locally, not calling a fast hosted API. Expect roughly 3-4 minutes for the core research and about 15-20 more minutes for the strategy sections, since every run writes the full strategy report. Strategy market sizes are marked DATA GAP rather than estimated.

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

### "'python' is not recognized" / "git: command not found"
Python or Git isn't installed, or wasn't added to PATH. Reinstall from the links in step 1 of Quick Start — for Python, make sure "Add Python to PATH" is checked during install. Close and reopen your terminal afterward (PATH changes don't apply to windows already open).

### "AI engine offline" / `ollama_ready: false`
Ollama isn't running or the model isn't pulled. Check:
```bash
ollama list                 # is qwen3.5:4b there?
ollama pull qwen3.5:4b     # if not
```
Ollama runs as a background service once installed — if `ollama list` fails entirely, reinstall from [ollama.com](https://ollama.com/download).

### Pain points/email feel generic or unfocused
Run `ollama pull nomic-embed-text` and check `embeddings_ready` at `/api/v1/health` - without it, GraphRAG retrieval falls back to unranked facts (still works, just less precisely targeted).

### "Typst CLI not found" when downloading a report
Typst isn't installed, or your terminal was opened before you installed it. Install from [typst.app/docs](https://typst.app/docs), then **fully close and restart the server** (and your terminal, if `typst --version` fails there too) — PATH changes don't apply to processes already running.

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
