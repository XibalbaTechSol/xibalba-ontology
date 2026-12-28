"""Graph loading: the local TBox modules and the SHACL shapes.

``load_graph`` parses every ``.ttl`` under ``ontology/`` (the xb: modules).
The ``owl:imports`` IRIs in those files are a manifest for OWL tooling and
are NOT fetched at runtime -- see ontology/imports.ttl.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

from rdflib import Graph

from .namespaces import SHAPE_NAMES, XB, bind_all

_PKG = "xibalba_ontology"


def _resource(*parts: str):
    return resources.files(_PKG).joinpath(*parts)


def _parse(path) -> Graph:
    graph = Graph()
    bind_all(graph)
    graph.parse(path, format="turtle")
    return graph


@lru_cache(maxsize=1)
def _ontology_graph_cached() -> Graph:
    graph = Graph()
    bind_all(graph)
    ontology_dir = _resource("ontology")
    for entry in sorted(ontology_dir.iterdir(), key=lambda p: p.name):
        if entry.name.endswith(".ttl"):
            graph.parse(entry, format="turtle")
    return graph


def load_graph() -> Graph:
    """Return a fresh graph holding the local xb: TBox modules.

    External vocabularies named by owl:imports (FOAF, PROV-O, SKOS, ODRL,
    schema.org) are declared, not fetched; load them separately if RDFS
    entailment over their hierarchies is required.
    """
    cached = _ontology_graph_cached()
    graph = Graph()
    for triple in cached:
        graph.add(triple)
    bind_all(graph)
    return graph


def ontology_version() -> str:
    """Version of the loaded ontology, read from the core ontology IRI.

    Every module carries the same ``owl:versionInfo``; reading the core
    ontology subject specifically keeps the answer deterministic instead of
    depending on graph iteration order.
    """
    from rdflib import URIRef
    from rdflib.namespace import OWL

    from .namespaces import ONTOLOGY_IRI

    for _, _, version in load_graph().triples((URIRef(ONTOLOGY_IRI), OWL.versionInfo, None)):
        return str(version)
    return "unknown"


def load_shape(name: str) -> Graph:
    """Load one SHACL shape graph by name (e.g. ``"span"``)."""
    if name not in SHAPE_NAMES:
        raise KeyError(
            f"unknown shape {name!r}; available: {', '.join(SHAPE_NAMES)}"
        )
    return _parse(_resource("shapes", f"{name}.shacl.ttl"))


def load_shapes() -> dict[str, Graph]:
    """Load every shipped shape graph, keyed by name."""
    return {name: load_shape(name) for name in SHAPE_NAMES}


def load_query(name: str) -> str:
    """Return the text of a shipped SPARQL query (``"agent-registered"``)."""
    query = _resource("queries", f"{name}.rq")
    if not query.is_file():
        available = sorted(
            p.name.removesuffix(".rq") for p in _resource("queries").iterdir()
        )
        raise KeyError(f"unknown query {name!r}; available: {', '.join(available)}")
    return query.read_text(encoding="utf-8")


def jsonld_context() -> str:
    """Raw JSON-LD ``@context`` document for ``application/ld+json`` responses."""
    return _resource("context", "integrity.jsonld").read_text(encoding="utf-8")


def jsonld_context_terms() -> set[str]:
    """Term names the shipped JSON-LD @context maps into the xb: namespace.

    Used by the completeness test: every term defined in the TBox must be
    reachable from the context, or JSON-LD projections silently drop it.
    """
    import json as _json

    context = _json.loads(jsonld_context()).get("@context", {})
    terms: set[str] = set()
    for key, value in context.items():
        if key.startswith("@"):
            continue
        target = value if isinstance(value, str) else value.get("@id", "")
        if isinstance(target, str) and target.startswith("xb:"):
            terms.add(target[3:])
    return terms


__all__ = [
    "XB",
    "jsonld_context",
    "jsonld_context_terms",
    "load_graph",
    "load_query",
    "load_shape",
    "load_shapes",
    "ontology_version",
]
