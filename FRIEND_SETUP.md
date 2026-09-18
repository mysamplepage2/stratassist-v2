# StratAssist V2 - Friend Setup Guide 🚀

> The easiest way to set up an AI-powered sales intelligence pipeline

## ✨ What This Does

StratAssist V2 generates personalized sales emails in seconds:

1. **Upload documents** - Your BGCC materials (PDFs, Word docs, etc)
2. **Analyze companies** - AI researches the web, extracts insights
3. **Generate emails** - Personalized outreach ready to send
4. **Track results** - All data saved locally on your computer

**Time to first email: 2-3 minutes**

---

## 🚀 Quickest Setup (Recommended)

### Requirements
- **Docker Desktop** (free download: https://www.docker.com/products/docker-desktop)
- **OpenAI API Key** (free tier available: https://platform.openai.com/api-keys)

### Step-by-Step

#### 1. Download Docker Desktop
- Go to: https://www.docker.com/products/docker-desktop
- Download for your OS (Windows, Mac, or Linux)
- Install and restart your computer
- Open Docker Desktop (keep it running)

#### 2. Clone/Download StratAssist
```bash
git clone https://github.com/yourusername/stratassist-v2.git
cd stratassist-v2
```

Or download as ZIP and extract.

#### 3. Get Your OpenAI API Key
- Go to: https://platform.openai.com/api-keys
- Click "Create new secret key"
- Copy the key (you won't see it again!)

#### 4. Create .env file
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Edit `.env` and paste your OpenAI key:
```
OPENAI_API_KEY=sk-your-actual-key-here
OPENAI_MODEL_MAIN=gpt-4o
OPENAI_MODEL_FAST=gpt-4o-mini
```

#### 5. Start Everything (One Command!)
```bash
docker-compose up
```

Wait for the message:
```
✅ StratAssist V2 ready!
stratassist-v2 | Uvicorn running on http://0.0.0.0:8000
```

#### 6. Open in Browser
Go to: **http://localhost:8000/docs**

You'll see the interactive API interface!

---

## 📖 How to Use

### Upload Documents (Optional)
```bash
curl -X POST http://localhost:8000/api/v1/upload \
  -F "file=@your_document.pdf"
```

### Analyze a Company
```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "company_name": "Nexaura",
    "industry": "AI/ML",
    "location": "San Francisco"
  }'
```

### View Interactive Docs
Just go to: **http://localhost:8000/docs**

Click "Try it out" on any endpoint!

---

## ⚡ Alternative: Without Docker

If Docker is too heavy, use Python directly:

### Requirements
- Python 3.11+
- pip (comes with Python)

### Setup
```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Setup Playwright
playwright install

# 4. Copy and edit .env
cp .env.example .env
# Edit .env with your OpenAI key

# 5. Create database
python -c "from app.models.database import init_db; from app.config import get_settings; init_db(get_settings().DATABASE_URL)"

# 6. Run
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then go to: **http://localhost:8000/docs**

---

## 🛠️ Troubleshooting

### Docker won't start
```bash
# Check if Docker Desktop is running
docker ps

# If error, restart Docker Desktop and try:
docker-compose up --build
```

### Port 8000 already in use
```bash
# Change port in docker-compose.yml:
ports:
  - "3000:8000"  # Now use http://localhost:3000
```

### OpenAI API errors
- ✅ Check API key is correct (copy-paste carefully)
- ✅ Check you have credits (https://platform.openai.com/account/usage/overview)
- ✅ Try again (sometimes API is slow)

### Can't find documents/outputs
All saved to:
- `./uploads/` - Uploaded documents
- `./outputs/` - Generated emails and graphs
- `./stratassist.db` - Database file

---

## 💰 Cost Breakdown

Using GPT-4o with smart routing:
- Research & analysis: **$0.01-0.05 per company**
- Email generation: **$0.01-0.02 per email**
- **Total: ~$0.03 per complete analysis**

Free tier gives $5 credit = ~150 company analyses!

---

## 🎓 Understanding the Stack

```
Your Browser
     ↓
FastAPI (app.main)
     ↓
    ┌─────────────────────────────┐
    │  LangChain Chains (llm_chains.py)
    │  - GPT-4o (main analysis)
    │  - GPT-4o-mini (fast preprocessing)
    └─────────────────────────────┘
     ↓                      ↓
Playwright              Graphify Parser
(Web Scraping)         (Extract Knowledge)
     ↓                      ↓
   Content ← → SQLite Database
    Generation
```

### Key Components:
- **LangChain**: Chains together AI calls for complex workflows
- **Playwright**: Scrapes web for company research
- **Graphify**: Parses documents → knowledge graphs (graph.json)
- **SQLite**: Stores everything locally (no account needed)

---

## 📊 Output Files

After analysis, check these folders:

### `./outputs/graphs/`
- `{id}.json` - Knowledge graph extracted from documents
- Shows entities, relationships, services

### `./outputs/`
- Generated emails and analysis results
- Ready to download or copy

### `./uploads/`
- Your uploaded BGCC documents
- Stored for future reference

---

## 🔒 Privacy & Security

✅ **Everything runs locally**
- Documents stay on your computer
- Database never leaves your machine
- Only OpenAI calls go to the internet
- All data encrypted in transit

✅ **No account needed**
- Just need OpenAI API key
- No sign-up for the service
- No tracking or logging

---

## 🚀 Advanced Usage

### Bulk Processing
```bash
# Process multiple companies from CSV
python scripts/bulk_analyze.py companies.csv
```

### Custom Models
Edit `.env`:
```
OPENAI_MODEL_MAIN=gpt-4-turbo     # For highest quality
OPENAI_MODEL_FAST=gpt-3.5-turbo   # For lowest cost
```

### Change Database
```
DATABASE_URL=postgresql://user:pass@localhost/stratassist
```

---

## 💡 Tips

1. **Start small** - Test with 1-2 companies before bulk processing
2. **Monitor costs** - Check OpenAI dashboard (https://platform.openai.com/account/billing)
3. **Batch processing** - Process companies in groups of 10-20
4. **Save results** - Download emails and graphs regularly
5. **Iterate** - Refine company research based on results

---

## 📞 Getting Help

1. **Check logs**: `docker-compose logs stratassist`
2. **Test API**: Go to http://localhost:8000/docs
3. **Check database**: `sqlite3 stratassist.db`

---

## ✨ You're Ready!

That's it! You now have an AI-powered sales intelligence tool running on your computer.

Next steps:
- [ ] Upload your BGCC documents
- [ ] Analyze your first target company
- [ ] Download the generated email
- [ ] Send it!

Questions? Check the troubleshooting section or reach out to Raghav.

Happy analyzing! 🎉
