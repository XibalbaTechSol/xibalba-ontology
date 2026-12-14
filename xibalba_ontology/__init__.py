"""Shared ontology and SHACL guardrail shapes for Integrity Protocol surfaces.

Probabilistic reasoning on the inside, formal constraints on the outside.

    from xibalba_ontology import load_graph, load_shape, validate
    from xibalba_ontology.adapters import agent_to_graph

    data = agent_to_graph({"did": "...", "display_name": "hermes",
                           "tenant_id": "jacob-v-universe-org"})
    validate(data, "agent-registration", raise_on_fail=True)
"""

from .graph import (
    jsonld_context,
    load_graph,
    load_query,
    load_shape,
    load_shapes,
    ontology_version,
)
from .namespaces import (
    DID_PATTERN,
    ONTOLOGY_IRI,
    ONTOLOGY_VERSION,
    PREFIXES,
    SHAPE_NAMES,
    XB,
    XBI,
)
from .shapes import GuardrailViolation, ValidationResult, Violation, validate

__version__ = ONTOLOGY_VERSION

__all__ = [
    "DID_PATTERN",
    "GuardrailViolation",
    "ONTOLOGY_IRI",
    "ONTOLOGY_VERSION",
    "PREFIXES",
    "SHAPE_NAMES",
    "ValidationResult",
    "Violation",
    "XB",
    "XBI",
    "__version__",
    "jsonld_context",
    "load_graph",
    "load_query",
    "load_shape",
    "load_shapes",
    "ontology_version",
    "validate",
]
