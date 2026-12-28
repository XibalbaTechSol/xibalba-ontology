"""The ontology itself must be well-formed before it can guard anything."""

from __future__ import annotations

from rdflib import RDF, RDFS, URIRef
from rdflib.namespace import OWL

from xibalba_ontology import SHAPE_NAMES, load_graph, load_shapes, ontology_version
from xibalba_ontology.namespaces import ONTOLOGY_VERSION, XB, bind_all

# Predicates that are legitimately used without being declared locally, because
# they come from imported vocabularies.
ALLOWED_EXTERNAL = (
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "http://www.w3.org/2000/01/rdf-schema#",
    "http://www.w3.org/2002/07/owl#",
    "http://www.w3.org/2001/XMLSchema#",
    "http://www.w3.org/ns/prov#",
    "http://xmlns.com/foaf/0.1/",
    "http://www.w3.org/2004/02/skos/core#",
    "http://www.w3.org/ns/odrl/2/",
    "https://schema.org/",
    "http://purl.org/dc/terms/",
    "http://www.w3.org/2003/06/sw-vocab-status/ns#",
    "http://www.w3.org/ns/shacl#",
)

DECLARING_TYPES = (
    OWL.DatatypeProperty,
    OWL.ObjectProperty,
    OWL.FunctionalProperty,
    OWL.AnnotationProperty,
    OWL.InverseFunctionalProperty,
    OWL.TransitiveProperty,
    RDF.Property,
)


def test_ontology_parses_and_is_versioned():
    graph = load_graph()
    assert len(graph) > 200
    assert ontology_version() == ONTOLOGY_VERSION


def test_ontology_declares_itself():
    graph = load_graph()
    subjects = list(graph.subjects(RDF.type, OWL.Ontology))
    assert any("integrity-core" in str(s) for s in subjects)


def test_every_predicate_is_declared_or_imported():
    """No ad-hoc predicates: the vocabulary is complete or explicitly external."""
    graph = load_graph()
    declared = {p for p in graph.subjects(RDF.type, None) if isinstance(p, URIRef)}

    undeclared: list[str] = []
    for _, predicate, _ in graph:
        iri = str(predicate)
        if iri.startswith(ALLOWED_EXTERNAL):
            continue
        if predicate not in declared:
            undeclared.append(iri)

    assert not undeclared, f"undeclared predicates: {sorted(set(undeclared))}"


def test_identity_is_functional_and_only_once():
    """v0.8: xb:did is gone; currentDid/identityDid carry the functional slot."""
    graph = load_graph()
    assert (XB.currentDid, RDF.type, OWL.FunctionalProperty) in graph
    assert (XB.currentDid, RDFS.domain, XB.Agent) in graph
    assert (XB.identityDid, RDF.type, OWL.FunctionalProperty) in graph
    assert (XB.did, RDF.type, OWL.DatatypeProperty) not in graph


def test_software_and_human_agents_are_disjoint():
    graph = load_graph()
    disjoint = (XB.HumanAgent, OWL.disjointWith, XB.SoftwareAgent) in graph
    assert disjoint, "agentic actors must be disjoint from software agents"


def test_all_shapes_parse_and_target_a_known_class():
    ontology = load_graph()
    classes = set(ontology.subjects(RDF.type, OWL.Class))
    shapes = load_shapes()
    assert set(shapes) == set(SHAPE_NAMES)

    for name, shape_graph in shapes.items():
        from xibalba_ontology.namespaces import SH

        targets = list(shape_graph.objects(None, SH.targetClass))
        assert targets, f"{name} declares no sh:targetClass"
        for target in targets:
            assert target in classes, f"{name} targets undeclared class {target}"


def test_shapes_only_use_defined_terms():
    """A shape referencing a term the ontology never defines is a silent no-op."""
    ontology = load_graph()
    from xibalba_ontology.namespaces import SH

    defined = {s for s in ontology.subjects(RDF.type, None)}
    for name, shape_graph in load_shapes().items():
        for path in shape_graph.objects(None, SH.path):
            if isinstance(path, URIRef) and str(path).startswith(str(XB)):
                assert path in defined, f"{name} uses undefined property {path}"
