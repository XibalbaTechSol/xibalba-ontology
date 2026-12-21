"""The v0.6 scope/identity vocabulary: five questions, five nodes."""

from __future__ import annotations

import json

from rdflib import Graph, Literal
from rdflib.namespace import RDF, RDFS, XSD

from xibalba_ontology import XB, XBI, jsonld_context, load_graph, ontology_version, validate
from xibalba_ontology.namespaces import PROV

AGENT = XBI["agent/hermes"]
HOST = XBI["host/workstation"]
INSTANCE = XBI["instance/hermes-1"]
NAMESPACE = XBI["namespace/agent-hermes"]
ACCOUNT = XBI["account/jacob"]
PERSON = XBI["principal/jacob"]
TENANT = XBI["tenant/xibalba"]
MEMBERSHIP = XBI["membership/jacob-xibalba"]
MEMORY = XBI["memory/m1"]


def test_version_is_0_6_0():
    assert ontology_version() == "0.6.0"


def test_person_service_account_and_organization_are_principals():
    graph = load_graph()
    for klass in (XB.Person, XB.ServiceAccount, XB.Organization):
        assert (klass, RDFS.subClassOf, XB.Principal) in graph, klass


def test_agent_instance_is_not_an_agent():
    graph = load_graph()
    assert (XB.AgentInstance, RDFS.subClassOf, PROV.Entity) in graph
    assert (XB.AgentInstance, RDFS.subClassOf, XB.Agent) not in graph


def test_control_is_many_and_v0_5_controls_is_preserved():
    from rdflib.namespace import OWL

    graph = load_graph()
    assert (XB.controls, RDF.type, OWL.FunctionalProperty) in graph
    assert (XB.controlledBy, RDF.type, OWL.FunctionalProperty) not in graph
    assert (XB.controlledBy, RDFS.range, XB.Principal) in graph


def test_identity_fields_belong_to_the_credential():
    from rdflib.namespace import OWL

    graph = load_graph()
    assert (XB.identityDid, RDFS.domain, XB.Identity) in graph
    assert (XB.identityDid, RDF.type, OWL.FunctionalProperty) in graph
    assert (XB.activeIdentity, RDFS.domain, XB.Agent) in graph


def test_scope_ranks_order_both_axes():
    graph = load_graph()
    namespace_ranks = [
        int(graph.value(getattr(XB, name), XB.scopeRank))
        for name in (
            "NamespaceAgentPrivate",
            "NamespaceWorkspace",
            "NamespaceTenant",
            "NamespaceSharedExternal",
            "NamespacePublic",
        )
    ]
    visibility_ranks = [
        int(graph.value(getattr(XB, name), XB.scopeRank))
        for name in (
            "VisibilityPrivate",
            "VisibilityNamespace",
            "VisibilityTenant",
            "VisibilityShared",
            "VisibilityPublic",
        )
    ]
    assert namespace_ranks == [0, 1, 2, 3, 4]
    assert visibility_ranks == [0, 1, 2, 3, 4]


def canonical_instance_graph() -> Graph:
    graph = Graph()
    graph.add((INSTANCE, RDF.type, XB.AgentInstance))
    graph.add((INSTANCE, XB.instanceOf, AGENT))
    graph.add((INSTANCE, XB.instanceHost, HOST))
    graph.add((INSTANCE, XB.deploymentScope, XB.DedicatedLocal))
    graph.add((AGENT, RDF.type, XB.Agent))
    graph.add((HOST, RDF.type, XB.Host))
    return graph


def test_instance_shape_accepts_a_complete_instance():
    result = validate(canonical_instance_graph(), "scope-identity")
    assert result.conforms, result.messages()


def test_instance_shape_requires_a_host():
    graph = canonical_instance_graph()
    graph.remove((INSTANCE, XB.instanceHost, None))
    result = validate(graph, "scope-identity")
    assert not result.conforms
    assert any("host" in message for message in result.messages())


def canonical_namespace_graph() -> Graph:
    graph = Graph()
    graph.add((NAMESPACE, RDF.type, XB.MemoryNamespace))
    graph.add((NAMESPACE, XB.namespaceScope, XB.NamespaceAgentPrivate))
    graph.add((NAMESPACE, XB.boundAgent, AGENT))
    graph.add((AGENT, RDF.type, XB.Agent))
    return graph


def test_namespace_shape_accepts_agent_private_with_a_bound_agent():
    result = validate(canonical_namespace_graph(), "scope-identity")
    assert result.conforms, result.messages()


def test_namespace_shape_rejects_agent_private_without_a_bound_agent():
    graph = canonical_namespace_graph()
    graph.remove((NAMESPACE, XB.boundAgent, None))
    result = validate(graph, "scope-identity")
    assert not result.conforms


def canonical_membership_graph() -> Graph:
    graph = Graph()
    graph.add((MEMBERSHIP, RDF.type, XB.AccountMembership))
    graph.add((MEMBERSHIP, XB.membershipAccount, ACCOUNT))
    graph.add((MEMBERSHIP, XB.membershipPrincipal, PERSON))
    graph.add((MEMBERSHIP, XB.membershipTenant, TENANT))
    graph.add((MEMBERSHIP, XB.accountRole, XB.OperatorRole))
    graph.add((MEMBERSHIP, XB.membershipState, Literal("active")))
    graph.add((ACCOUNT, RDF.type, XB.Account))
    graph.add((PERSON, RDF.type, XB.Person))
    graph.add((TENANT, RDF.type, XB.Tenant))
    return graph


def test_membership_shape_accepts_a_complete_membership():
    result = validate(canonical_membership_graph(), "scope-identity")
    assert result.conforms, result.messages()


def test_membership_shape_rejects_an_unknown_state():
    graph = canonical_membership_graph()
    graph.set((MEMBERSHIP, XB.membershipState, Literal("root")))
    result = validate(graph, "scope-identity")
    assert not result.conforms


def test_context_declares_both_versions_terms():
    context = json.loads(jsonld_context())["@context"]
    for term in (
        "didClass",
        "assertedBy",
        "controlledBy",
        "actsFor",
        "identityDid",
        "activeIdentity",
        "namespaceScope",
        "boundAgent",
        "publicationMemory",
        "NamespaceAgentPrivate",
    ):
        assert term in context, term
