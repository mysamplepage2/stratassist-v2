"""
Builds the per-company report as Typst markup and compiles it to PDF.
Requires the `typst` CLI on PATH (https://typst.app) - not a Python dependency.
"""
import ast
import json
import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Characters that are special in Typst markup - escaped before inserting any
# scraped or LLM-generated text, since that text is arbitrary and would
# otherwise be interpreted as Typst syntax (or break compilation outright).
_TYPST_SPECIAL = re.compile(r'([\\*_`$<>@#\[\]])')


def typst_available() -> bool:
    return shutil.which("typst") is not None


def escape_typst(text: str) -> str:
    return _TYPST_SPECIAL.sub(r"\\\1", text or "")


def _pain_points_to_typst(text: str) -> str:
    """Converts the LLM's Markdown-bullet pain points (see llm_chains.py's prompt)
    into Typst list markup, escaping everything that isn't a bullet/bold marker."""
    if not text:
        return "N/A"

    items = []
    for raw in text.split("\n"):
        if not raw.strip():
            continue
        m = re.match(r"^(\s*)[-*]\s+(.*)$", raw)
        if m:
            items.append(("sub" if m.group(1) else "top", m.group(2)))
        else:
            items.append(("p", raw))

    def render_bullet(s: str) -> str:
        # The prompt asks for **bold** on the top-level pain point only
        bm = re.match(r"^\*\*(.+?)\*\*(.*)$", s)
        if bm:
            return f"*{escape_typst(bm.group(1))}*{escape_typst(bm.group(2))}"
        return escape_typst(s)

    lines = []
    for kind, text_ in items:
        if kind == "top":
            lines.append(f"- {render_bullet(text_)}")
        elif kind == "sub":
            lines.append(f"  - {render_bullet(text_)}")
        else:
            lines.append(escape_typst(text_))
    return "\n".join(lines)


def _checkpoints_to_typst(checkpoints: Optional[list]) -> str:
    if not checkpoints:
        return ""
    lines = []
    for cp in checkpoints:
        mark = "*Done*" if cp["status"] == "ok" else "*Failed*"
        duration = f" ({cp['duration']}s)" if cp.get("duration") is not None else ""
        line = f"- {mark} --- {escape_typst(cp['label'])}{duration}"
        if cp["status"] != "ok":
            line += f" --- {escape_typst(cp.get('error', 'unknown error'))}"
        lines.append(line)
    return "== Pipeline checkpoints\n" + "\n".join(lines) + "\n"


def _clean_insights(raw: str) -> str:
    """The insight row stores the whole research dict as text - pull out just the
    insights prose when that's what it is."""
    try:
        data = ast.literal_eval(raw)
        if isinstance(data, dict) and data.get("insights"):
            return str(data["insights"]).strip()
    except (ValueError, SyntaxError):
        pass
    return raw


def _format_fit(raw: str) -> str:
    """The fit chain returns strict JSON - render it as readable sections."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw
    if not isinstance(data, dict):
        return raw
    lines = []
    if data.get("value_proposition"):
        lines.append(str(data["value_proposition"]))
    for label, key in [("Why it fits", "reasons"), ("Where to engage", "engagement_areas")]:
        items = data.get(key) or []
        if items:
            lines.append(f"{label}:")
            lines.extend(f"- {item}" for item in items)
    return "\n".join(lines) or raw


RESEARCH_EXCERPT_CHARS = 900


def _excerpt(text: str) -> str:
    """Scraped web text is mostly navigation and boilerplate - show a short excerpt,
    not the whole dump, so the report stays readable."""
    text = " ".join((text or "").split())
    if len(text) <= RESEARCH_EXCERPT_CHARS:
        return text
    return text[:RESEARCH_EXCERPT_CHARS].rsplit(" ", 1)[0] + " ..."


def _fit_block(raw: str) -> str:
    formatted = _format_fit(raw)
    lines = [l for l in formatted.split("\n") if l.strip()]
    out = []
    for line in lines:
        if line.startswith("- "):
            out.append("- " + escape_typst(line[2:]))
        else:
            out.append(escape_typst(line) + " \\")
    return "\n".join(out) or "N/A"



def _inline(text: str) -> str:
    """Escape text, turning **bold** into Typst *bold*."""
    parts = re.split(r"\*\*(.+?)\*\*", text or "")
    out = []
    for i, part in enumerate(parts):
        out.append(f"*{escape_typst(part)}*" if i % 2 else escape_typst(part))
    return "".join(out)


def _table(rows: list, cols_hint: Optional[int] = None) -> str:
    """Pipe-table rows (header first) -> styled Typst table. Columns share width."""
    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]
    widths = ", ".join(["1fr"] * ncols)
    accent = "#1d4ed8"
    head = ", ".join(f"[*{_inline(c)}*]" for c in rows[0])
    body = "".join(
        "  " + ", ".join(f"[{_inline(c)}]" for c in row) + ",\n" for row in rows[1:]
    )
    return f"""#block[
#set text(size: 8.5pt)
#table(
  columns: ({widths}),
  stroke: (x, y) => if y == 0 {{ (bottom: 0.8pt + rgb("{accent}")) }} else {{ (bottom: 0.4pt + rgb("#e5e7eb")) }},
  inset: (x: 5pt, y: 5pt),
  table.header({head}),
{body})
]
"""


def _md_to_typst(md: str) -> str:
    """Converts the strategy model's markdown (pipe tables, bullets, bold, headings,
    the SO WHAT line) into Typst. Anything unrecognised renders as plain paragraphs."""
    lines = (md or "").splitlines()
    out, para, i = [], [], 0

    def flush_para():
        if para:
            out.append(_inline(" ".join(para)))
            para.clear()

    while i < len(lines):
        line = lines[i].strip()
        if not line:
            flush_para(); i += 1; continue
        if line.upper().startswith("SO WHAT:"):
            flush_para()
            text = line[len("SO WHAT:"):].strip()
            out.append(
                '#block(fill: rgb("#eff6ff"), inset: 8pt, radius: 4pt, width: 100%)[#text(weight: "bold", fill: rgb("#1d4ed8"))[SO WHAT:] '
                + _inline(text) + "]"
            )
            i += 1; continue
        if line.startswith("|"):
            flush_para()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if len(rows) >= 2:
                out.append(_table(rows))
            elif rows:
                out.append(_inline(" ".join(rows[0])))
            continue
        if re.match(r"^[-*]\s+", line):
            flush_para()
            indent = "  " if lines[i][:1] in " \t" else ""
            out.append(f"{indent}- " + _inline(re.sub(r"^[-*]\s+", "", line)))
            i += 1; continue
        if line.startswith("#"):
            flush_para()
            out.append("=== " + _inline(line.lstrip("#").strip()))
            i += 1; continue
        para.append(line)
        i += 1
    flush_para()
    return "\n\n".join(out)


def _strategy_section(strategy: Optional[dict], key: str) -> str:
    if not strategy:
        return ""
    section = (strategy.get("sections") or {}).get(key)
    if not section:
        return ""
    from app.services.strategy import DISPLAY_TITLES
    title = DISPLAY_TITLES.get(key, section["title"])
    return f"== {_inline(title)}\n" + _md_to_typst(section["text"]) + "\n"


def _market_sizing_table(strategy: Optional[dict]) -> str:
    rows = (strategy or {}).get("market_sizing") or []
    if not rows:
        return ""
    data = [["Market measure", "Value"]] + [[label, value] for label, value in rows]
    return "=== Market sizing (TAM / SAM / SOM)\n" + _table(data) + "\n"


def _back_matter(company_name: str) -> str:
    return """== Methodology, data sources and limitations
- *Sources:* scraped company website (homepage and up to two subpages), company capability documents uploaded to the library, and model synthesis. LinkedIn and news are not scraped in this version.
- *Assumptions:* statements tagged ASSUMPTION or HYPOTHESIS are reasoned, not measured. Ratings in the Five Forces, VRIO and portfolio tables are qualitative judgments.
- *Data gaps:* no market size, financials, customer counts or competitor market share were available. These are marked DATA GAP rather than estimated.
- *Verification:* before acting on any recommendation, validate the market measures and KPI baselines with primary data.

== Appendix: glossary
- *TAM / SAM / SOM:* total addressable, serviceable addressable and serviceable obtainable market.
- *SCQA:* situation, complication, question, answer - the executive storyline.
- *TOWS:* matches internal strengths and weaknesses to external opportunities and threats.
- *VRIO:* valuable, rare, costly to imitate, organized - tests whether an advantage is sustained.
- *BCG / GE matrices:* portfolio tools that rank units by market attractiveness and competitive strength.
- *Ansoff:* four growth options by product and market novelty.
- *Balanced scorecard:* KPIs across customer, process, learning and financial perspectives.
"""

def build_typst_source(
    company_name: str,
    industry: Optional[str],
    location: Optional[str],
    website: Optional[str],
    research_summary: str,
    insights_text: str,
    pain_points_text: str,
    fit_text: str,
    fit_score: float,
    scored_against: str = "",
    checkpoints: Optional[list] = None,
    outreach_subject: str = "",
    outreach_body: str = "",
    generated_on: str = "",
    strategy: Optional[dict] = None
) -> str:
    """Typst source for one company's report: header band, metric cards, styled
    sections, a checkpoint table, and a copy-ready outreach draft."""
    accent = "#1d4ed8"
    muted = "#6b7280"
    scored_line = escape_typst(scored_against) if scored_against else "No company doc"
    subtitle = " · ".join(
        escape_typst(part) for part in [industry or "", location or "", website or ""] if part
    ) or "Company research report"

    checkpoint_rows = ""
    for cp in checkpoints or []:
        ok = cp["status"] == "ok"
        status = '#text(fill: rgb("#15803d"), weight: "bold")[Done]' if ok else '#text(fill: rgb("#b91c1c"), weight: "bold")[Failed]'
        duration = f"{cp['duration']}s" if cp.get("duration") is not None else "-"
        detail = "" if ok else f" --- {escape_typst(cp.get('error', 'unknown error'))}"
        checkpoint_rows += f"  [{escape_typst(cp['label'])}{detail}], [{status}], [{duration}],\n"
    checkpoint_block = ""
    if checkpoint_rows:
        checkpoint_block = f"""== Pipeline checkpoints
#table(
  columns: (1fr, auto, auto),
  stroke: (x, y) => if y == 0 {{ (bottom: 0.8pt + rgb("{accent}")) }} else {{ (bottom: 0.4pt + rgb("#e5e7eb")) }},
  inset: (x: 6pt, y: 6pt),
  table.header([*Stage*], [*Status*], [*Time*]),
{checkpoint_rows})
"""

    outreach_block = ""
    if outreach_body:
        paragraphs = "\n\n".join(
            escape_typst(p.strip()) for p in outreach_body.split("\n") if p.strip()
        )
        outreach_block = f"""== Outreach message draft
#block(fill: rgb("#eff6ff"), inset: 14pt, radius: 6pt, width: 100%, breakable: false, stroke: 0.6pt + rgb("{accent}"))[
  #text(size: 9pt, fill: rgb("{muted}"))[Subject]
  #v(2pt)
  #text(weight: "bold", size: 11pt)[{escape_typst(outreach_subject)}]
  #v(10pt)
  {paragraphs}
]
"""

    return f"""#set document(title: "{escape_typst(company_name)} - research report")
#set page(
  paper: "a4",
  margin: (x: 2cm, y: 2cm),
  footer: context [
    #set text(size: 8pt, fill: rgb("{muted}"))
    #grid(columns: (1fr, auto), [StratAssist research report], [Page #counter(page).display() of #counter(page).final().first()])
  ],
)
#set text(size: 10pt, fill: rgb("#111827"))
#set par(leading: 0.65em, spacing: 0.9em)
#show heading.where(level: 2): it => block(above: 1.2em, below: 0.6em)[
  #text(size: 13pt, weight: "bold", fill: rgb("{accent}"))[#it.body]
  #v(2pt)
  #line(length: 100%, stroke: 0.6pt + rgb("{accent}"))
]

#block(fill: rgb("{accent}"), inset: 18pt, radius: 8pt, width: 100%)[
  #text(fill: white, size: 22pt, weight: "bold")[{escape_typst(company_name)}]
  #v(4pt)
  #text(fill: white, size: 10pt)[{subtitle}]
]

#v(12pt)
#grid(
  columns: (1fr, 1.6fr, 1fr),
  column-gutter: 10pt,
  block(fill: rgb("#f3f4f6"), inset: 12pt, radius: 6pt, width: 100%)[
    #text(size: 8pt, fill: rgb("{muted}"))[FIT SCORE]
    #v(2pt)
    #text(size: 20pt, weight: "bold", fill: rgb("{accent}"))[{fit_score}]#text(size: 11pt, fill: rgb("{muted}"))[ \\/ 10]
  ],
  block(fill: rgb("#f3f4f6"), inset: 12pt, radius: 6pt, width: 100%)[
    #text(size: 8pt, fill: rgb("{muted}"))[SCORED AGAINST]
    #v(2pt)
    #text(size: 9pt)[{scored_line}]
  ],
  block(fill: rgb("#f3f4f6"), inset: 12pt, radius: 6pt, width: 100%)[
    #text(size: 8pt, fill: rgb("{muted}"))[GENERATED]
    #v(2pt)
    #text(size: 9pt)[{escape_typst(generated_on)}]
  ],
)

#text(size: 9pt, fill: rgb("{muted}"))[Strategy and industry research report - prepared by StratAssist - {escape_typst(generated_on)}]

{_strategy_section(strategy, "exec")}
== Research summary
#block(fill: rgb("#f9fafb"), inset: 12pt, radius: 6pt, width: 100%)[{escape_typst(_excerpt(research_summary)) or "No research data available."}]

== Key insights
{escape_typst(_clean_insights(insights_text)) or "N/A"}

== Pain points identified
{_pain_points_to_typst(pain_points_text)}

== Fit analysis
{_fit_block(fit_text)}

{_strategy_section(strategy, "market")}
{_market_sizing_table(strategy)}
{_strategy_section(strategy, "industry")}
{_strategy_section(strategy, "company")}
{_strategy_section(strategy, "capability")}
{_strategy_section(strategy, "options")}
{_strategy_section(strategy, "plan")}
{checkpoint_block}
{outreach_block}
{_back_matter(company_name)}"""


def compile_typst_to_pdf(source: str) -> bytes:
    """Compiles Typst markup to PDF bytes via the `typst` CLI. Raises RuntimeError
    with a clear message if the CLI is missing or the markup fails to compile."""
    if not typst_available():
        raise RuntimeError(
            "Typst CLI not found. Install it from https://typst.app/docs and make sure "
            "'typst' is on your PATH, then try again."
        )

    with tempfile.TemporaryDirectory() as tmp:
        src_path = Path(tmp) / "report.typ"
        pdf_path = Path(tmp) / "report.pdf"
        src_path.write_text(source, encoding="utf-8")

        result = subprocess.run(
            ["typst", "compile", str(src_path), str(pdf_path)],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            logger.error(f"Typst compile failed: {result.stderr}")
            raise RuntimeError(f"Typst compile failed: {result.stderr.strip()[:500]}")

        return pdf_path.read_bytes()
