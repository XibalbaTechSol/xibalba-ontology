"""Graph loading: the TBox plus its imported vocabularies, and the SHACL shapes."""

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
    """Return a fresh graph holding the TBox and all imported vocabularies."""
    cached = _ontology_graph_cached()
    graph = Graph()
    for triple in cached:
        graph.add(triple)
    bind_all(graph)
    return graph


def ontology_version() -> str:
    """Version of the loaded ontology, read from ``owl:versionInfo``."""
    from rdflib.namespace import OWL

    for _, _, version in load_graph().triples((None, OWL.versionInfo, None)):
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


__all__ = [
    "XB",
    "jsonld_context",
    "load_graph",
    "load_query",
    "load_shape",
    "load_shapes",
    "ontology_version",
]
