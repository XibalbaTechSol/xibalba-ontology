"""Shared ontology and SHACL guardrail shapes for Integrity Protocol surfaces.

Probabilistic reasoning on the inside, formal constraints on the outside.

    from xibalba_ontology import guard
    from xibalba_ontology.adapters import proposal_to_graph, proposal_uri

    payload = {
        "proposal_id": "p1",
        "agent_did": "did:integrity:...",
        "tenant_id": "jacob-v-universe-org",
        "action_class": "execute",
        "target": "https://ontology.xibalba.solutions/instances#order/42",
        "intent_hash": "c" * 64,
    }
    graph = proposal_to_graph(payload)

    decision = guard(
        graph,
        shape="action-proposal",
        preconditions=["action-authorized", "zone-permits-action"],
        bindings={"proposal": proposal_uri(payload)},
        now="2026-12-14T04:00:00Z",
    )
    if not decision.allowed:
        return JSONResponse(decision.to_dict(), status_code=422)
"""

from .gate import Decision, guard
from .graph import (
    jsonld_context,
    jsonld_context_terms,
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
from .preconditions import (
    PRECONDITIONS,
    TIME_SENSITIVE,
    Precondition,
    PreconditionUnavailable,
    UnknownPrecondition,
    ask,
    check,
    require,
)
from .shapes import GuardrailViolation, ValidationResult, Violation, validate

__version__ = ONTOLOGY_VERSION

__all__ = [
    "DID_PATTERN",
    "Decision",
    "GuardrailViolation",
    "ONTOLOGY_IRI",
    "ONTOLOGY_VERSION",
    "PREFIXES",
    "PRECONDITIONS",
    "Precondition",
    "PreconditionUnavailable",
    "SHAPE_NAMES",
    "TIME_SENSITIVE",
    "UnknownPrecondition",
    "ValidationResult",
    "Violation",
    "XB",
    "XBI",
    "__version__",
    "ask",
    "check",
    "guard",
    "jsonld_context",
    "jsonld_context_terms",
    "load_graph",
    "load_query",
    "load_shape",
    "load_shapes",
    "ontology_version",
    "require",
    "validate",
]
