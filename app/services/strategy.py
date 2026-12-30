"""
Strategy report content: seven LLM-written section groups plus deterministic
rows that must never be model-generated (market sizing figures).
"""
import logging
from typing import Callable, Dict, Optional

logger = logging.getLogger(__name__)

RULES = """Rules you must follow:
- Use ONLY the FACTS below. Tag every claim: [VERIFIED] if it comes directly from FACTS,
  [ASSUMPTION] or [HYPOTHESIS] if you are reasoning beyond them.
- Never invent market sizes, percentages, prices, headcounts, or named competitors not in FACTS.
  Write [DATA GAP] where such a figure would be needed.
- Start your answer with one line: SO WHAT: <one-sentence executive takeaway>.
- Then write the requested tables in pipe format with a header row, then at most 150 words of prose.
- Be sharp and specific. No generic filler."""

# Display headings name the frameworks explicitly - applied at render time, so stored
# content keeps working without regeneration.
DISPLAY_TITLES = {
    "exec": "Executive summary (SCQA) and issue tree",
    "market": "Market scope and macro environment (PESTEL)",
    "industry": "Industry attractiveness (Porter's Five Forces) and competitive landscape (3Cs)",
    "company": "Business model canvas and value chain",
    "capability": "Competitive advantage (VRIO) and organization (McKinsey 7S)",
    "options": "Strategic options: SWOT and TOWS, portfolio (BCG / GE), growth vectors (Ansoff)",
    "plan": "Recommendations, roadmap, risk matrix and governance (balanced scorecard)",
}

FACT_LIMIT = 1200


def _clip(text: str, limit: int = FACT_LIMIT) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def facts_block(facts: Dict[str, str]) -> str:
    return "\n".join(f"{label}: {value or 'not available'}" for label, value in [
        ("Company", facts.get("company")),
        ("Industry", facts.get("industry")),
        ("Geography", facts.get("location") or "not specified"),
        ("Website", facts.get("website")),
        ("Mandate", "Growth - identify where outreach and advisory create value for this company"),
        ("Time horizon", "3 years"),
        ("Scraped website excerpt", _clip(facts.get("research"), 900)),
        ("Research insights", _clip(facts.get("insights"))),
        ("Pain points identified", _clip(facts.get("pain_points"))),
        ("Fit analysis", _clip(facts.get("fit"), 600)),
        ("Our capabilities (uploaded docs)", _clip(facts.get("capabilities"))),
    ])


SECTION_GROUPS = [
    ("exec", "Executive summary and issue tree", """Write:
1) SCQA: Situation, Complication, Question, Answer - four labelled short paragraphs. Lead the Answer with the primary recommendation.
2) Issue tree as a table: | Sub-question | Driver | Testable hypothesis | Status |  (4-6 rows, MECE)."""),
    ("market", "Market scope and external environment", """Write:
1) One paragraph defining the market boundary for this company's industry (qualitative only).
2) PESTEL table: | Factor | Force | Impact on company | Tag |  (P, E, S, T, E, L).
3) Top 3-5 structural shifts as a bullet list."""),
    ("industry", "Industry attractiveness and competition", """Write:
1) Porter's Five Forces table: | Force | Rating (1-5) | Analysis | Tag |  (new entrants, buyer power, supplier power, substitutes, rivalry).
2) Customer needs table: | Customer segment | Need or pain | Evidence | Tag |  (2-4 rows).
3) Competitor strategic groups table: | Group | Positioning | Named examples | Tag |  - name examples only if FACTS mention them, else [DATA GAP]."""),
    ("company", "Business model and value chain", """Write:
1) Business Model Canvas table: | Block | Content | Tag |  with the nine blocks: key partners, key activities, key resources, value propositions, customer relationships, channels, customer segments, cost structure, revenue streams.
2) Value chain table: | Activity | Strength or bottleneck | Tag |  covering inbound, operations, outbound, marketing and sales, service, plus support activities (technology, people, procurement, infrastructure)."""),
    ("capability", "Competitive advantage and organization", """Write:
1) VRIO table: | Capability | Valuable | Rare | Costly to imitate | Organized | Verdict |  (Yes/No per column, verdict: sustained, temporary, or parity). 3-5 capabilities.
2) McKinsey 7S table: | Element | Current state | Gap or friction | Tag |  (strategy, structure, systems, shared values, style, staff, skills)."""),
    ("options", "Strategic options and portfolio", """Write:
1) SWOT table: | Quadrant | Points |  rows Strengths, Weaknesses, Opportunities, Threats (2-3 points each, separated by semicolons).
2) TOWS table: | Strategy type | Strategy | Rationale |  rows SO, WO, ST, WT (one strategy each).
3) Portfolio table: | Business unit or offer | Market attractiveness | Competitive strength | BCG/GE category | Invest, hold or divest |.
4) Ansoff table: | Growth option | Risk | Reward | Verdict |  (market penetration, market development, product development, diversification)."""),
    ("plan", "Recommendations, roadmap and governance", """Write:
1) Recommendations table: | # | Initiative | Why it beats the alternatives | Priority |  (3-5 rows).
2) Roadmap table: | Horizon | Milestones | Owner | Dependencies | Resources |  rows Now (0-90 days), Next (3-12 months), Later (1-3 years).
3) Risk matrix table: | Risk | Type | Likelihood | Impact | Mitigation |  (operational, market, regulatory, execution - 4-6 rows).
4) Balanced scorecard table: | Perspective | KPI | Target | Go/no-go gate |  with perspectives customer, internal process, learning and growth, strategic outcome. Targets must read TBD (baseline first) unless FACTS give one."""),
]

# Deterministic rows: a model must never fabricate these figures.
MARKET_SIZING_ROWS = [
    ("TAM - total addressable market", "[DATA GAP] - no market size data in this run"),
    ("SAM - serviceable addressable market", "[DATA GAP] - no market size data in this run"),
    ("SOM - serviceable obtainable market", "[DATA GAP] - no market size data in this run"),
    ("Industry lifecycle stage", "[ASSUMPTION] - to be confirmed from market data"),
]


def build_strategy(chains, facts: Dict[str, str], on_step: Optional[Callable[[str], None]] = None) -> Dict:
    """Runs one model call per section group. Returns {"sections": {key: {title, text}},
    "market_sizing": rows, "failed": [titles]}. A failed group is recorded, not raised."""
    block = facts_block(facts)
    sections, failed = {}, []
    for key, title, instructions in SECTION_GROUPS:
        if on_step:
            on_step(f"Writing strategy: {title.lower()}...")
        prompt = f"You are a senior management consultant writing one section of a board-ready strategy report.\n\nFACTS:\n{block}\n\n{RULES}\n\nSection: {title}\n{instructions}\n"
        result = chains.write_section(prompt)
        if result.get("status") == "success":
            sections[key] = {"title": title, "text": str(result.get("text", "")).strip()}
        else:
            failed.append(title)
            sections[key] = {"title": title, "text": f"[section unavailable: {result.get('error', 'unknown error')}]"}
            logger.warning(f"Strategy section '{title}' failed: {result.get('error')}")
    return {"sections": sections, "market_sizing": MARKET_SIZING_ROWS, "failed": failed}
