"""
Graphify parser - converts documents to graph.json with entities and relationships
"""
import json
import logging
from typing import Dict, List, Any, Optional
from pathlib import Path
import re

logger = logging.getLogger(__name__)


class GraphifyParser:
    """
    Parse documents and extract entities, relationships, and services
    Output format: graph.json with nodes (entities) and edges (relationships)
    """

    def __init__(self, output_dir: str = "./outputs/graphs"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def parse_document(self, text: str, filename: str = "document") -> Dict[str, Any]:
        """
        Parse document text and extract graph structure

        Returns graph.json with:
        - nodes: entities (companies, services, people, pain points, etc)
        - edges: relationships between entities
        """
        logger.info(f"Parsing document: {filename}")

        graph = {
            "document": filename,
            "nodes": [],
            "edges": [],
            "metadata": {
                "total_entities": 0,
                "total_relationships": 0,
                "entity_types": {}
            }
        }

        # Extract entities
        entities = self._extract_entities(text)
        graph["nodes"] = entities

        # Extract relationships
        relationships = self._extract_relationships(text, entities)
        graph["edges"] = relationships

        # Update metadata
        graph["metadata"]["total_entities"] = len(entities)
        graph["metadata"]["total_relationships"] = len(relationships)

        # Count entity types
        for node in entities:
            entity_type = node.get("type", "unknown")
            if entity_type not in graph["metadata"]["entity_types"]:
                graph["metadata"]["entity_types"][entity_type] = 0
            graph["metadata"]["entity_types"][entity_type] += 1

        logger.info(
            f"Extracted {len(entities)} entities and {len(relationships)} relationships"
        )

        return graph

    def _extract_entities(self, text: str) -> List[Dict[str, Any]]:
        """Extract entities from text"""
        entities = []
        entity_id = 0

        # Service/offering patterns
        service_keywords = [
            "service", "product", "offering", "solution", "platform",
            "consulting", "strategy", "implementation", "support"
        ]

        # Pain point patterns
        pain_keywords = [
            "challenge", "problem", "issue", "difficulty", "struggle",
            "gap", "bottleneck", "constraint", "limitation", "risk"
        ]

        # Capability patterns
        capability_keywords = [
            "expertise", "capability", "skill", "competency", "experience",
            "specialization", "strength", "advantage"
        ]

        # Extract services
        for line in text.split("\n"):
            line_lower = line.lower()

            # Check for services
            if any(keyword in line_lower for keyword in service_keywords):
                if len(line.strip()) > 10:
                    entities.append({
                        "id": f"entity_{entity_id}",
                        "label": line.strip()[:100],
                        "type": "service",
                        "context": line,
                        "confidence": 0.8
                    })
                    entity_id += 1

            # Check for pain points
            if any(keyword in line_lower for keyword in pain_keywords):
                if len(line.strip()) > 10:
                    entities.append({
                        "id": f"entity_{entity_id}",
                        "label": line.strip()[:100],
                        "type": "pain_point",
                        "context": line,
                        "confidence": 0.7
                    })
                    entity_id += 1

            # Check for capabilities
            if any(keyword in line_lower for keyword in capability_keywords):
                if len(line.strip()) > 10:
                    entities.append({
                        "id": f"entity_{entity_id}",
                        "label": line.strip()[:100],
                        "type": "capability",
                        "context": line,
                        "confidence": 0.75
                    })
                    entity_id += 1

        # Extract companies mentioned
        company_pattern = r'\b(?:company|firm|org|organization|enterprise)\s+(\w+(?:\s+\w+)?)\b'
        for match in re.finditer(company_pattern, text, re.IGNORECASE):
            company_name = match.group(1)
            entities.append({
                "id": f"entity_{entity_id}",
                "label": company_name,
                "type": "company",
                "confidence": 0.6
            })
            entity_id += 1

        # Remove duplicates
        seen = set()
        unique_entities = []
        for entity in entities:
            key = (entity["type"], entity["label"])
            if key not in seen:
                seen.add(key)
                unique_entities.append(entity)

        return unique_entities[:100]  # Limit to 100 entities

    def _extract_relationships(
        self, text: str, entities: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Extract relationships between entities"""
        relationships = []
        relation_id = 0

        # Relationship keywords
        relationship_keywords = {
            "helps": "helps_with",
            "solves": "solves",
            "addresses": "addresses",
            "mitigates": "mitigates",
            "enables": "enables",
            "supports": "supports",
            "complements": "complements",
            "integrates": "integrates_with",
            "bridges": "bridges"
        }

        # Find relationships in text
        for line in text.split("\n"):
            line_lower = line.lower()

            for keyword, relationship_type in relationship_keywords.items():
                if keyword in line_lower:
                    # Simple relationship extraction
                    parts = re.split(keyword, line, flags=re.IGNORECASE)
                    if len(parts) == 2:
                        source = parts[0].strip()
                        target = parts[1].strip()

                        if len(source) > 3 and len(target) > 3:
                            relationships.append({
                                "id": f"rel_{relation_id}",
                                "source": source[:50],
                                "target": target[:50],
                                "type": relationship_type,
                                "context": line,
                                "confidence": 0.7
                            })
                            relation_id += 1

        return relationships[:50]  # Limit relationships

    def save_graph(self, graph: Dict[str, Any], filename: str) -> Path:
        """Save graph to JSON file"""
        output_path = self.output_dir / f"{filename}.json"

        with open(output_path, "w") as f:
            json.dump(graph, f, indent=2)

        logger.info(f"Graph saved to {output_path}")
        return output_path

    def load_graph(self, filepath: str) -> Dict[str, Any]:
        """Load graph from JSON file"""
        with open(filepath, "r") as f:
            return json.load(f)


# Singleton instance
_parser = None


def get_graphify_parser(output_dir: str = "./outputs/graphs") -> GraphifyParser:
    """Get or create parser instance"""
    global _parser
    if _parser is None:
        _parser = GraphifyParser(output_dir)
    return _parser
