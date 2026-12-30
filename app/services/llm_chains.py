"""
LangChain orchestration - chains for research, analysis, and content generation
"""
import logging
import json
from typing import Dict, Any, List, Optional
from langchain_ollama import OllamaLLM, OllamaEmbeddings
from langchain_core.prompts import PromptTemplate

logger = logging.getLogger(__name__)


class StratAssistChains:
    """
    LangChain chains for company analysis pipeline
    - Research Chain: Process web research data
    - Analysis Chain: Identify pain points and fit
    - Content Chain: Generate personalized email
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model_main: str = "qwen3.5:4b",
        model_fast: str = "llama3.2:1b",
        temperature: float = 0.7,
        num_ctx: int = 8192,
        embed_model: str = "nomic-embed-text"
    ):
        self.model_main = model_main
        self.model_fast = model_fast
        self.embed_model = embed_model

        # Initialize LLMs (both point at local Ollama; same model unless overridden).
        # num_ctx matters even for today's short prompts - without it Ollama silently
        # falls back to its own default (2048 tokens) regardless of what the model
        # actually supports, truncating input with no error.
        self.llm_main = OllamaLLM(base_url=base_url, model=model_main, temperature=temperature, num_ctx=num_ctx)
        self.llm_fast = OllamaLLM(base_url=base_url, model=model_fast, temperature=temperature, num_ctx=num_ctx)
        self.embeddings = OllamaEmbeddings(base_url=base_url, model=embed_model)

        # Create prompt templates
        self._create_prompts()

    def embed(self, texts: List[str]) -> List[List[float]]:
        """Embeds a batch of strings for GraphRAG retrieval. Raises if the embedding
        model isn't pulled (`ollama pull nomic-embed-text`) - callers should catch
        and fall back to unranked text."""
        return self.embeddings.embed_documents(texts)

    def _create_prompts(self):
        """Initialize all prompt templates"""

        # Chain 1: Research Processing (fast model)
        research_template = """Based on the following web research data about a company, extract key insights:

Company: {company_name}
Research Data:
{research_data}

Extract:
1. Company overview (2-3 sentences)
2. Industry and market position
3. Key products/services
4. Company size and funding

Write this as a short plain-English paragraph - no JSON, no markdown code fences,
no field-label prefixes. If the research data doesn't mention something, just
omit it rather than writing "Unknown"."""

        self.research_prompt = PromptTemplate(
            input_variables=["company_name", "research_data"],
            template=research_template
        )

        # Chain 2: Pain Points Analysis (main model for quality)
        pain_points_template = """Given the following company information and BGCC's knowledge graph, identify pain points:

Company: {company_name}
Industry: {industry}
Company Info: {company_info}

Knowledge Graph (BGCC's own services/capabilities - may include past client names or case
studies as examples of work BGCC has done; those are illustrations of BGCC's capability,
NOT the company being analyzed here):
{knowledge_graph}

Identify 3-5 specific pain points that BGCC can address for {company_name} specifically.
Do not describe or reference any other company by name, even if one appears in the
Knowledge Graph above - if {company_name} isn't actually described there, infer likely
pain points from the Company Info and Industry instead.

Format as a Markdown bulleted list, one top-level bullet per pain point, each with two
indented sub-bullets. Exactly this shape:

- **<pain point, stated clearly>**
  - Why it matters: <reason>
  - How BGCC can help: <how>"""

        self.pain_points_prompt = PromptTemplate(
            input_variables=["company_name", "industry", "company_info", "knowledge_graph"],
            template=pain_points_template
        )

        # Chain 3: Fit Analysis
        fit_template = """Score how good a fit this target company is for BGCC (or for whatever
company/offering is described below - if none is given, judge against general B2B criteria:
industry relevance, company size/budget signals, and how severe the pain points are).

Company: {company_name}
Pain Points: {pain_points}
What we offer (BGCC capabilities, or general criteria if nothing was uploaded - any client
names in here are just examples of past work, not {company_name} itself): {bgcc_capabilities}

Respond with ONLY strict JSON about {company_name}, no other text, in exactly this shape:
{{"fit_score": <integer 1-10>, "reasons": ["reason 1", "reason 2", "reason 3"], "engagement_areas": ["area 1", "area 2"], "value_proposition": "one sentence"}}"""

        self.fit_prompt = PromptTemplate(
            input_variables=["company_name", "pain_points", "bgcc_capabilities"],
            template=fit_template
        )

        # Chain 4: Email Content Generation
        email_template = """Create a personalized outreach email for a target company:

Recipient Company: {company_name}
Company Summary: {company_summary}
Pain Points: {pain_points}
How We Help (our own capabilities - any client names here are just past-work examples,
not {company_name}): {solution}
Next Steps: {next_steps}

Write a professional, personalized email to {company_name} (never to or about any other
company named in "How We Help") that:
1. Shows understanding of their business
2. Addresses their specific pain points
3. Proposes clear value
4. Calls them to action

Email should be:
- Professional but friendly
- 150-250 words
- Personalized and specific
- Clear call to action

Format exactly like this - a real email has no "BODY:" label, just a subject line
then the message, so don't add one:
SUBJECT: [compelling subject]

[the email body, starting with the greeting]"""

        self.email_prompt = PromptTemplate(
            input_variables=[
                "company_name", "company_summary", "pain_points", "solution", "next_steps"
            ],
            template=email_template
        )

        # Chain 5: Triple extraction (GraphRAG) - turns free text into (subject,
        # relation, object) facts, which get embedded and ranked for retrieval
        # instead of dumping the whole source text into every downstream prompt.
        triples_template = """Extract factual (subject, relation, object) triples from this text
about {company_name}.

Text:
{text}

Focus on: what the company does, products/services, industry, size, location,
technology, partnerships, customers. Keep subject/object short (a few words each).
Extract up to 15 triples - fewer is fine if the text doesn't support more.

Respond with ONLY a JSON array, no other text, each item exactly:
{{"subject": "...", "relation": "...", "object": "..."}}
If nothing substantive is in the text, respond with []."""

        self.triples_prompt = PromptTemplate(
            input_variables=["company_name", "text"],
            template=triples_template
        )

    def process_research(self, company_name: str, research_data: str) -> Dict[str, Any]:
        """Chain 1: Process research data"""
        logger.info(f"Processing research for {company_name}")

        try:
            # Format prompt
            prompt_text = self.research_prompt.format(
                company_name=company_name,
                research_data=research_data
            )

            # Call LLM
            result = self.llm_fast.invoke(prompt_text)

            return {
                "status": "success",
                "company_name": company_name,
                "insights": result,
                "chain": "research"
            }

        except Exception as e:
            logger.error(f"Research chain error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "chain": "research"
            }

    def analyze_pain_points(
        self,
        company_name: str,
        industry: str,
        company_info: str,
        knowledge_graph: str
    ) -> Dict[str, Any]:
        """Chain 2: Analyze pain points"""
        logger.info(f"Analyzing pain points for {company_name}")

        try:
            # Format prompt
            prompt_text = self.pain_points_prompt.format(
                company_name=company_name,
                industry=industry,
                company_info=company_info,
                knowledge_graph=knowledge_graph
            )

            # Call LLM
            result = self.llm_main.invoke(prompt_text)

            return {
                "status": "success",
                "company_name": company_name,
                "pain_points": result,
                "chain": "pain_points"
            }

        except Exception as e:
            logger.error(f"Pain points chain error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "chain": "pain_points"
            }

    def analyze_fit(
        self, company_name: str, pain_points: str, bgcc_capabilities: str
    ) -> Dict[str, Any]:
        """Chain 3: Analyze fit"""
        logger.info(f"Analyzing fit for {company_name}")

        try:
            # Format prompt
            prompt_text = self.fit_prompt.format(
                company_name=company_name,
                pain_points=pain_points,
                bgcc_capabilities=bgcc_capabilities
            )

            # Call LLM
            result = self.llm_main.invoke(prompt_text)

            return {
                "status": "success",
                "company_name": company_name,
                "fit_analysis": result,
                "chain": "fit"
            }

        except Exception as e:
            logger.error(f"Fit chain error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "chain": "fit"
            }

    def generate_email(
        self,
        company_name: str,
        company_summary: str,
        pain_points: str,
        solution: str,
        next_steps: str
    ) -> Dict[str, Any]:
        """Chain 4: Generate personalized email"""
        logger.info(f"Generating email for {company_name}")

        try:
            # Format prompt
            prompt_text = self.email_prompt.format(
                company_name=company_name,
                company_summary=company_summary,
                pain_points=pain_points,
                solution=solution,
                next_steps=next_steps
            )

            # Call LLM
            result = self.llm_main.invoke(prompt_text)

            return {
                "status": "success",
                "company_name": company_name,
                "email": result,
                "chain": "email"
            }

        except Exception as e:
            logger.error(f"Email chain error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "chain": "email"
            }

    def write_section(self, prompt_text: str) -> Dict[str, Any]:
        """Strategy-report section writer. Output is free-form markdown the report
        renderer converts; a failure is returned as a status, never raised, so one
        bad section doesn't abort the whole analysis."""
        try:
            return {"status": "success", "text": self.llm_main.invoke(prompt_text)}
        except Exception as e:
            logger.error(f"Strategy section failed: {e}")
            return {"status": "error", "error": str(e)}

    def extract_triples(self, company_name: str, text: str) -> Dict[str, Any]:
        """Chain 5: Extract (subject, relation, object) facts for GraphRAG. Uses the
        main model - the 1B fast model degenerates into repeated empty "[]" output
        for this format, which silently left every graph empty."""
        logger.info(f"Extracting triples for {company_name}")

        try:
            prompt_text = self.triples_prompt.format(company_name=company_name, text=text)
            result = self.llm_main.invoke(prompt_text)

            return {
                "status": "success",
                "company_name": company_name,
                "triples": result,
                "chain": "triples"
            }

        except Exception as e:
            logger.error(f"Triples chain error: {e}")
            return {
                "status": "error",
                "error": str(e),
                "chain": "triples"
            }


# Singleton instance
_chains = None


def get_chains(
    base_url: str = "http://localhost:11434",
    model_main: str = "qwen3.5:4b",
    model_fast: str = "llama3.2:1b",
    temperature: float = 0.7,
    num_ctx: int = 8192,
    embed_model: str = "nomic-embed-text"
) -> StratAssistChains:
    """Get or create chains instance"""
    global _chains
    if _chains is None:
        _chains = StratAssistChains(base_url, model_main, model_fast, temperature, num_ctx, embed_model)
    return _chains
