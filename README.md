# StratAssist

**A private sales research assistant that runs on your own computer.**

Give it the name of a company. It reads the company's website, compares what it finds against your own company documents, and writes:

- a **score** showing how well your services fit that company (1 to 10),
- a list of **likely problems** the company has that you could help with,
- a **ready-to-send outreach message** to that company,
- a **full strategy report** as a designed PDF.

Everything runs on your computer. Your documents and results never leave it, and there's no monthly fee or API key.

---

## Before you start

You need:

- A **Windows** or **Mac** computer with **at least 16 GB of memory (RAM)**.
- About **6 GB of free disk space** (the AI models are about 5 GB).
- An **internet connection** for the one-time setup.
- **About 30 minutes** for the first setup, mostly waiting for downloads.
- **About 20 minutes per company** for a full report. A quick research-only run takes about 4 minutes.

You do not need to know how to code. Every step below says exactly what to type.

**Words used in this guide:**

- **Terminal**: a text window where you type commands. On Windows it's called PowerShell. On Mac it's called Terminal.
- **Ollama**: a free program that runs the AI model on your computer.
- **Model**: the AI "brain" that writes the text. Models are large downloads.
- **Dashboard**: the web page you use to run the app, at `http://localhost:8000/ui`.

---

## Part 1: Install (one time only)

### Step 1: Install four free programs

Install each one with its default settings, in this order.

1. **Git** (downloads the app): [git-scm.com/downloads](https://git-scm.com/downloads)
2. **Python 3.11 or newer** (runs the app): [python.org/downloads](https://python.org/downloads)
   - **Windows users: on the first install screen, tick "Add Python to PATH" before clicking Install.** This is the most common mistake. If you miss it, reinstall Python and tick it.
3. **Ollama** (runs the AI model): [ollama.com/download](https://ollama.com/download)
   - It starts in the background after installing. Look for its llama icon in the system tray (near the clock).
4. **Typst** (creates the PDF reports): [typst.app/docs](https://typst.app/docs). Download the Windows or Mac installer from there.

> **Checkpoint:** After all four are installed, **close every terminal window and restart your computer.** Windows only recognises new programs after a restart.

### Step 2: Open a terminal

- **Windows:** press the **Windows key**, type `PowerShell`, and press **Enter**.
- **Mac:** press **Command + Space**, type `Terminal`, and press **Enter**.

Each command below is typed into this window. Type one line, then press **Enter**. Wait for it to finish before typing the next line.

### Step 3: Check the installs worked

Type these two lines, pressing Enter after each:

```
git --version
python --version
```

On a Mac, use `python3 --version` instead of `python --version`, and use `python3` in every later step that says `python`.

> **Checkpoint:** each line prints a version number, such as `git version 2.x` and `Python 3.13.x`.
> If you see "not recognized" or "command not found", reinstall that program and restart your computer.

Also check Ollama and Typst. Type `ollama --version` and `typst --version`. Each should print a version number. If one doesn't, restart your computer.

### Step 4: Download the app

**Option A (easiest, no Git needed):** open [github.com/mysamplepage2/stratassist-v2](https://github.com/mysamplepage2/stratassist-v2), click the green **Code** button, then **Download ZIP**. Right-click the downloaded file and choose **Extract All**. Move the extracted folder somewhere easy to find, such as your Documents folder.

**Option B (with Git):** in your terminal, type these two lines:

```
git clone https://github.com/mysamplepage2/stratassist-v2.git
cd stratassist-v2
```

> **Checkpoint:** the terminal should now show the folder name `stratassist-v2` at the end of its line. Every remaining step is run from inside this folder.

### Step 5: Install the app's parts

Type these lines one at a time. The first two set up a private workspace for the app. The rest download what it needs.

**Windows (PowerShell):**

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

**Mac:**

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

> **Checkpoint:** the start of your terminal line now shows `(venv)`. The `pip install` step takes several minutes and prints a lot of text. That's normal. It has finished when you see your cursor again.

> **Windows only:** if you see "running scripts is disabled on this system", type this and press Enter, then type `Y` and press Enter. It only affects your own account:
> ```
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
> Then run the `venv\Scripts\activate` line again.

### Step 6: Download the AI models

Make sure the Ollama icon is running in your system tray. Then type these three lines, one at a time:

```
ollama pull qwen3.5:4b
ollama pull llama3.2:1b
ollama pull nomic-embed-text
```

| Model | Size | What it does |
|---|---|---|
| `qwen3.5:4b` | about 3.3 GB | Writes the main analysis, emails, and reports |
| `llama3.2:1b` | about 1.3 GB | Does quick background tasks |
| `nomic-embed-text` | about 274 MB | Picks the most relevant facts for each question |

> **Checkpoint:** each line ends with the word `success`. This can take 10 to 30 minutes depending on your internet speed. Don't close the terminal while it runs.

### Step 7: Create your settings file

Type the line that matches your computer:

- **Windows:** `copy .env.example .env`
- **Mac:** `cp .env.example .env`

> You don't need to change anything in this file. The defaults already work. If you want to change the settings later, open the file named `.env` in any text editor, such as Notepad.

---

## Part 2: Start the app

You do this **every time** you want to use the app.

1. Open a terminal.
2. Go to the app folder. Type `cd` followed by a space, then drag the `stratassist-v2` folder into the terminal window and press Enter.
3. Start the app's workspace:
   - **Windows:** `venv\Scripts\activate`
   - **Mac:** `source venv/bin/activate`
4. Start the app:
   ```
   python -m uvicorn app.main:app --reload
   ```

> **Checkpoint:** the terminal shows a line saying `Uvicorn running on http://127.0.0.1:8000`. **Leave this window open the whole time you use the app.** Closing it stops the app.

5. Open your web browser and go to **http://localhost:8000/ui**.

> **Checkpoint:** the top-right corner says **Ready** with a green dot. If it says "AI engine offline", Ollama isn't running. Open Ollama from your system tray and wait ten seconds, then refresh the page.

To stop the app, go back to its terminal window and press **Ctrl + C**.

---

## Part 3: Use the dashboard

The dashboard has four sections, from top to bottom.

### Section 1: Teach it about your company (optional, but recommended)

This is where you tell the app what **your** company offers. Without it, the scores are generic.

1. Click **Choose Files** and select one or more documents. Good choices:
   - a brochure or services overview,
   - a capabilities document,
   - a case study describing work you have done.
2. Click **Upload**.
3. Each document appears in a list below, with a checkbox. **A ticked document is used for scoring and emails.** Untick a document to stop using it without deleting it. Click **remove** to delete it.

**Accepted formats:** PDF, Word (.docx), and plain text (.txt or .md) work best. Other file types are read as plain text and may come out garbled.

> **Be careful:** upload documents that describe *your* services, not one client's project. A document about one client's project can make the app describe that client's problems instead of the new company's.

### Section 2: Pick a company to research

1. Type the **company name**. This is the only required field.
2. Optionally add the company's **website**, **industry**, and **location**. More detail gives better results.
3. Optionally, in **Additional guidance**, tell the app what to focus on, for example: *"focus on hiring problems"* or *"they just opened a new office in India"*.
4. Click **Research & write email**.

A progress panel appears. It shows each stage as it happens, such as "Scraping website" and "Writing outreach email". Your browser can be closed and reopened at any time. The work keeps going in the app's terminal window.

### Section 3: Run a whole list overnight (optional)

Use this when you have many companies.

**Option A: upload a spreadsheet.**

1. Make an Excel file (`.xlsx`). The **first row** must contain column headings. One column must be called exactly `company_name`. The other columns are optional: `website`, `industry`, `location`.

   | company_name | website | industry | location |
   |---|---|---|---|
   | Acme Corp | https://acme.com | Manufacturing | Austin, TX |
   | Globex | https://globex.com | Technology | Boston, MA |

2. Click **Choose File**, select the spreadsheet, then click **Upload & start**.

**Option B: type or paste the list.**

1. Click **Open company sheet instead**.
2. Type each company into the grid. To paste from Excel or Google Sheets, copy the cells and click the top-left cell of the grid before pasting.
3. Click **Start batch run**.

The companies are processed one after another. Leave the app running. The progress panel shows each company's status: **pending**, **running**, **completed**, or **failed**. A failed company shows the reason.

### Section 4: Past companies

Every analysis you run is listed here, newest first, with its fit score.

- **Click a company name** to open its full details: the outreach message, research, problems, strategy sections, and checkpoints.
- Click **PDF** to download its report.
- Use the search box to filter the list by name or industry.

---

## Part 4: Understanding the results

### The fit score (1 to 10)

The app rates how well your services match this company. Higher means a better match. Under **Scored against**, you'll see which of your documents were used. If it says *general B2B criteria*, you haven't uploaded any documents, so the score is generic. Upload documents for a score that means something.

### The outreach message

Found in the **Outreach draft** box, and at the end of the PDF. It has a subject line and a body.

- Click **Copy to clipboard** to copy it.
- **Before you send it:**
  - Replace `[My Name]` with your name.
  - Check any facts about the company. The app reads public websites, so it can be wrong or out of date.
  - The app never sends anything for you. You send it yourself.

### The strategy report

The PDF has several sections: an executive summary, a market and competitor review, a look at the company's business and strengths, strategic options, a recommended plan, risks, and a scorecard of what to track.

Each statement is labelled so you know how much to trust it:

- **[VERIFIED]**: taken directly from the website or your documents.
- **[ASSUMPTION]** or **[HYPOTHESIS]**: the AI's reasoning, not confirmed. Check these before acting.
- **[DATA GAP]**: information the app could not find. For example, the market size reads **DATA GAP**. The app does **not** guess numbers, so you'll need to look them up yourself.

### Pipeline checkpoints

Near the end of the report, each step of the analysis is listed as **Done** or **Failed**, with how long it took. If a step failed, the reason is shown there.

---

## Part 5: Troubleshooting

**"AI engine offline" appears on the dashboard**
Ollama isn't running. Open Ollama from the system tray. If it isn't there, restart your computer and open it again. Then refresh the dashboard.

**"'python' is not recognized" or "command not found"**
Python wasn't added to PATH during installation. Reinstall Python and tick **Add Python to PATH**. Then restart your computer.

**"ModuleNotFoundError" when starting the app**
Part of the install didn't finish. Activate the workspace (Part 2, step 3), then type `pip install -r requirements.txt` and wait for it to finish.

**"Backend unreachable" on the dashboard**
The app isn't running. Go to its terminal window. If the window is closed, start the app again using Part 2.

**The terminal says "address already in use" or port 8000 is in use**
Another program is using port 8000. Stop the app with Ctrl + C, then start it on a different port:
```
python -m uvicorn app.main:app --reload --port 8001
```
Then open **http://localhost:8001/ui** instead.

**"Typst CLI not found" when downloading a PDF**
Typst isn't installed, or you didn't restart after installing it. Install it from [typst.app/docs](https://typst.app/docs), restart your computer, then restart the app.

**The analysis is very slow, or the computer is very slow**
The AI runs on your computer, so it depends on your hardware. Close other large programs, such as browsers with many tabs. Running on a computer with more memory helps.

**The emails or pain points feel vague**
Upload your own services documents (Section 1). Also check that `nomic-embed-text` is installed: type `ollama pull nomic-embed-text` again.

**A company shows "failed" in a batch run**
Open the company in Past companies or check the progress panel for the reason. Common causes are a mistyped company name or a website that won't load. Fix the entry and run it again.

**I closed the terminal and the app stopped**
That's expected. Start it again using Part 2. Your past results are saved and still appear in Past companies.

---

## Part 6: Privacy and limits

- **Your data stays on your computer.** Documents, results, and the database are stored in the app folder.
- **The only internet use** is reading public company websites during research. The AI itself runs locally and sends nothing to an outside AI service.
- **What the app reads from a company:** its homepage and up to two pages such as About or Services. It does not yet read LinkedIn profiles or news articles, so those facts will be missing.
- **Results need checking.** The app is a research assistant, not an authority. Verify facts and numbers before you rely on them.

---

## For developers (optional)

<details>
<summary>Technical details: API, settings, project layout, Docker</summary>

### Settings

Settings are in the `.env` file. Useful options:

| Setting | Default | Meaning |
|---|---|---|
| `OLLAMA_MODEL_MAIN` | `qwen3.5:4b` | Model for analysis, emails, and strategy sections |
| `OLLAMA_MODEL_FAST` | `llama3.2:1b` | Model for quick research and fact extraction |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Model used to rank facts by relevance |
| `OLLAMA_NUM_CTX` | `8192` | How much text the model reads at once |
| `RESEARCH_MAX_DEPTH` | `3` | Maximum pages read per company website |
| `API_PORT` | `8000` | Port the app runs on (only used by `python -m app.main`) |

For a larger, higher-quality model on a machine with more memory, run `ollama pull qwen3.5:9b` and set `OLLAMA_MODEL_MAIN=qwen3.5:9b`.

### API

Interactive documentation is at **http://localhost:8000/docs** while the app runs.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Shows whether Ollama, Typst, and the embedding model are ready |
| POST | `/api/v1/upload` | Upload one or more documents (multipart form, field `files`) |
| GET | `/api/v1/documents` | List library documents |
| PATCH | `/api/v1/documents/{id}` | Turn a document on or off (`{"active": true}`) |
| DELETE | `/api/v1/documents/{id}` | Remove a document |
| POST | `/api/v1/analyze` | Analyze one company (returns a job ID) |
| POST | `/api/v1/batch-analyze` | Analyze companies from an uploaded `.xlsx` |
| POST | `/api/v1/batch-analyze-rows` | Analyze companies from a list sent as JSON |
| GET | `/api/v1/batch-jobs/{job_id}` | Live progress for a job |
| GET | `/api/v1/companies` | List past analyses |
| GET | `/api/v1/companies/{id}` | Full results for one company |
| GET | `/api/v1/companies/{id}/detail` | Everything the detail view shows |
| GET | `/api/v1/companies/{id}/report` | Download the PDF report |

### Project layout

```
app/
  main.py                 starts the app and serves the dashboard
  config.py               settings (read from .env)
  api/routes.py           all web endpoints
  models/                 database tables and request/response shapes
  services/
    pipeline.py           the steps for one company, in order
    playwright_research.py  reads company websites
    llm_chains.py          the prompts sent to the AI model
    graph_rag.py           builds fact graphs and picks relevant facts
    strategy.py            writes the strategy report sections
    typst_report.py        builds and compiles the PDF
    graphify_parser.py     parses uploaded documents for the older graph view
  static/index.html       the dashboard
```

### Docker (optional)

Ollama must still run on your own computer, not inside Docker. Pull the three models first (Part 1, step 6), then run:

```
docker-compose up
```

The app is then at **http://localhost:8000/ui**.

### Running the tests of the core logic

There is no automated test suite yet. Checks used during development were run by hand against the live app.

</details>

---

## Contributing and license

This is a personal project. Feel free to customize it.

Open source. Use and modify freely.

*Made by Raghav.*
