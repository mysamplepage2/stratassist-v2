"""
GraphRAG: builds a small entity-relationship graph from text via LLM-extracted
(subject, relation, object) triples, then retrieves only the facts relevant to
a given query via embedding similarity - replacing the old approach of dumping
the entire source text into every downstream prompt.
"""
import json
import logging
import math
from typing import List, Tuple

import networkx as nx

logger = logging.getLogger(__name__)

MAX_SOURCE_CHARS = 4000  # per source fed to triple extraction, keeps that call cheap


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def _parse_triples(raw: str) -> list[dict]:
    """The model is asked for a bare JSON array but may still wrap it in prose
    or a markdown code fence - pull out the first [...] block and parse that."""
    start, end = raw.find("["), raw.rfind("]")
    if start == -1 or end == -1 or end < start:
        return []
    try:
        data = json.loads(raw[start:end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [t for t in data if isinstance(t, dict) and t.get("subject") and t.get("object")]


def build_graph(chains, company_name: str, sources: List[Tuple[str, str]]) -> nx.DiGraph:
    """sources: (label, text) pairs, e.g. [("homepage", "..."), ("About page", "...")].
    Runs one triple-extraction LLM call per non-empty source and merges the results
    into a single directed graph. A source that fails or yields no triples is
    skipped - callers should treat an empty graph as "fall back to the raw text",
    not as an error."""
    graph = nx.DiGraph()
    for label, text in sources:
        text = (text or "").strip()
        if not text:
            continue

        result = chains.extract_triples(company_name, text[:MAX_SOURCE_CHARS])
        if result.get("status") != "success":
            logger.warning(f"Triple extraction failed for '{label}': {result.get('error')}")
            continue

        triples = _parse_triples(result.get("triples", ""))
        if not triples:
            logger.warning(f"No triples extracted from '{label}' for {company_name}")
        for t in triples:
            subject = str(t["subject"]).strip()[:120]
            obj = str(t["object"]).strip()[:120]
            relation = str(t.get("relation", "related to")).strip()[:60] or "related to"
            if not subject or not obj:
                continue
            graph.add_edge(subject, obj, relation=relation, source=label)

    logger.info(f"Built graph for {company_name}: {graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges")
    return graph


def graph_facts(graph: nx.DiGraph) -> List[str]:
    """Every edge rendered as a short readable sentence, e.g. 'Anthropic offers Claude'."""
    return [f"{u} {data.get('relation', 'related to')} {v}" for u, v, data in graph.edges(data=True)]


def retrieve_relevant_facts(chains, graph: nx.DiGraph, query: str, top_k: int = 10) -> str:
    """Embeds the query and every fact in the graph, returns the top_k most similar
    facts as a bullet-list string (empty string if the graph has nothing). Falls
    back to the first top_k facts in graph order, unranked, if the embedding model
    isn't available - still better than nothing, just not similarity-ranked."""
    facts = graph_facts(graph)
    if not facts:
        return ""

    try:
        query_vec = chains.embed([query])[0]
        fact_vecs = chains.embed(facts)
        ranked = sorted(
            zip(facts, fact_vecs),
            key=lambda pair: _cosine(query_vec, pair[1]),
            reverse=True
        )
        return "\n".join(f"- {fact}" for fact, _ in ranked[:top_k])
    except Exception as e:
        logger.warning(f"Embedding retrieval unavailable ({e}) - using unranked facts")
        return "\n".join(f"- {fact}" for fact in facts[:top_k])
