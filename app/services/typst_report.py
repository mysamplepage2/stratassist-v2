"""
Builds the per-company report as Typst markup and compiles it to PDF.
Requires the `typst` CLI on PATH (https://typst.app) - not a Python dependency.
"""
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
    checkpoints: Optional[list] = None
) -> str:
    """Typst source for one company's report - mirrors the old Markdown report's
    sections, but as compilable Typst markup."""
    scored_suffix = f" (scored against {escape_typst(scored_against)})" if scored_against else ""
    checkpoints_section = _checkpoints_to_typst(checkpoints)

    return f"""#set page(margin: 2cm)
#set text(size: 11pt)

= {escape_typst(company_name)}

*Industry:* {escape_typst(industry or "Unknown")} \\
*Location:* {escape_typst(location or "Unknown")} \\
*Website:* {escape_typst(website or "Unknown")} \\
*Fit score:* {fit_score}/10{scored_suffix}

{checkpoints_section}
== Research summary
{escape_typst(research_summary) or "No research data available."}

== Key insights
{escape_typst(insights_text) or "N/A"}

== Pain points identified
{_pain_points_to_typst(pain_points_text)}

== Fit analysis
{escape_typst(fit_text) or "N/A"}
"""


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
