"""The unified memory and telemetry vocabulary: one model, five axes."""

from __future__ import annotations

import json

from rdflib import Graph, Literal
from rdflib.namespace import RDF, RDFS, XSD

from xibalba_ontology import XB, XBI, jsonld_context, load_graph, ontology_version, validate
from xibalba_ontology.namespaces import PROV

MEMORY = XBI["memory/m1"]
NAMESPACE = XBI["namespace/agent-hermes"]
TENANT = XBI["tenant/xibalba"]
SPAN = XBI["span/s1"]


def canonical_memory_graph() -> Graph:
    graph = Graph()
    graph.add((MEMORY, RDF.type, XB.SemanticMemory))
    graph.add((MEMORY, XB.epistemicClass, XB.EpistemicFact))
    graph.add((MEMORY, XB.lifecycleStatus, XB.LifecycleActive))
    graph.add((MEMORY, XB.visibilityScope, XB.VisibilityPrivate))
    graph.add((MEMORY, XB.inNamespace, NAMESPACE))
    graph.add((MEMORY, XB.ownedBy, TENANT))
    graph.add((MEMORY, XB.contentHash, Literal("a" * 64)))
    graph.add((NAMESPACE, RDF.type, XB.MemoryNamespace))
    graph.add((TENANT, RDF.type, XB.Tenant))
    return graph


def canonical_otel_graph() -> Graph:
    graph = Graph()
    graph.add((SPAN, RDF.type, XB.OtelSpan))
    graph.add((SPAN, XB.traceId, Literal("a" * 32)))
    graph.add((SPAN, XB.spanId, Literal("b" * 16)))
    graph.add((SPAN, XB.stepKind, XB.ToolStep))
    graph.add((SPAN, PROV.startedAtTime, Literal("2026-12-20T00:00:00Z", datatype=XSD.dateTime)))
    return graph


def test_version_is_bumped():
    assert ontology_version() == "0.8.0"


def test_four_memory_types_and_thought_are_records():
    graph = load_graph()
    for memory_class in (
        XB.SemanticMemory,
        XB.EpisodicMemory,
        XB.ProceduralMemory,
        XB.TaxonomicMemory,
        XB.Thought,
    ):
        assert (memory_class, RDFS.subClassOf, XB.MemoryRecord) in graph


def test_axes_are_functional():
    from rdflib.namespace import OWL

    graph = load_graph()
    for predicate in (XB.epistemicClass, XB.lifecycleStatus, XB.visibilityScope):
        assert (predicate, RDF.type, OWL.ObjectProperty) in graph
        assert (predicate, RDF.type, OWL.FunctionalProperty) in graph


def test_epistemic_classes_are_the_canonical_eight():
    graph = load_graph()
    found = {
        str(s).rsplit("#", 1)[-1]
        for s in graph.subjects(RDF.type, XB.EpistemicClass)
    }
    assert found == {
        "EpistemicFact",
        "EpistemicInference",
        "EpistemicAssumption",
        "EpistemicBelief",
        "EpistemicGoal",
        "EpistemicObservation",
        "EpistemicRule",
        "EpistemicDecision",
    }


def test_visibility_is_an_ordered_ladder():
    graph = load_graph()
    found = {
        str(s).rsplit("#", 1)[-1]
        for s in graph.subjects(RDF.type, XB.VisibilityScope)
    }
    assert found == {
        "VisibilityPrivate",
        "VisibilityNamespace",
        "VisibilityTenant",
        "VisibilityShared",
        "VisibilityPublic",
    }


def test_otel_span_is_not_an_execution_span():
    graph = load_graph()
    assert (XB.OtelSpan, RDFS.subClassOf, XB.Span) not in graph
    assert (XB.OtelSpan, RDFS.subClassOf, PROV.Activity) in graph


def test_memory_document_was_removed_in_v08():
    """v0.8 removed the deprecated alias class entirely (breaking cleanup)."""
    graph = load_graph()
    from rdflib.namespace import OWL, RDF

    assert (XB.MemoryDocument, RDF.type, OWL.Class) not in graph
    assert (XB.MemorySource, RDF.type, OWL.Class) in graph
    assert (XB.MemoryRecord, RDF.type, OWL.Class) in graph


def test_memory_record_shape_accepts_canonical_record():
    result = validate(canonical_memory_graph(), "memory-record")
    assert result.conforms, result.messages()


def test_memory_record_shape_requires_visibility():
    graph = canonical_memory_graph()
    graph.remove((MEMORY, XB.visibilityScope, None))
    result = validate(graph, "memory-record")
    assert not result.conforms
    assert any("visibility" in message for message in result.messages())


def test_otel_span_shape_accepts_canonical_span():
    result = validate(canonical_otel_graph(), "otel-span")
    assert result.conforms, result.messages()


def test_otel_span_shape_rejects_an_action_proposal():
    graph = canonical_otel_graph()
    graph.add((SPAN, RDF.type, XB.ActionProposal))
    result = validate(graph, "otel-span")
    assert not result.conforms
    assert any("telemetry never authorizes" in message for message in result.messages())


def test_context_exposes_the_unified_terms():
    context = json.loads(jsonld_context())["@context"]
    for term in (
        "epistemicClass",
        "lifecycleStatus",
        "visibilityScope",
        "hasBitemporalInterval",
        "traceId",
        "stepKind",
        "shareExpiresAt",
    ):
        assert term in context
    # v0.8 removed xb:withinTenant (and the tenantId alias with it).
    assert "tenantId" not in context
    assert context["memberOf"] == {"@id": "xb:memberOf", "@type": "@id"}
    assert context["currentDid"] == "xb:currentDid"
