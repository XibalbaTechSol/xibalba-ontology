"""v0.6: subject, credential, principal and instance are separate questions."""

from __future__ import annotations

from rdflib import Literal
from rdflib.namespace import RDF

from tests.fixtures import SUBJECT_DID, dt, new_graph
from xibalba_ontology import load_query, validate
from xibalba_ontology.namespaces import XB, XBI

AGENT = XBI["agent/a1"]
SUBJECT = XBI["subject/s1"]
IDENTITY = XBI["identity/i1"]
HOST = XBI["host/h1"]
INSTANCE = XBI["instance/run1"]
TENANT = XBI["tenant/t1"]
ACCOUNT = XBI["account/u1"]
PRINCIPAL = XBI["principal/p1"]
ROLE = XBI["role/owner"]


def subject_graph():
    graph = new_graph()
    # v0.8: an Agent IS its Subject; the credential proves the agent node.
    graph.add((AGENT, RDF.type, XB.Agent))
    graph.add((AGENT, RDF.type, XB.Subject))
    graph.add((AGENT, XB.activeIdentity, IDENTITY))
    graph.add((AGENT, XB.currentDid, Literal(SUBJECT_DID)))

    graph.add((IDENTITY, RDF.type, XB.Identity))
    graph.add((IDENTITY, XB.hasSubject, AGENT))
    graph.add((IDENTITY, XB.identityDid, Literal(SUBJECT_DID)))
    graph.add((IDENTITY, XB.didClass, XB.DidClassSubject))

    graph.add((INSTANCE, RDF.type, XB.AgentInstance))
    graph.add((INSTANCE, XB.instanceOf, AGENT))
    graph.add((INSTANCE, XB.runsOn, HOST))
    graph.add((HOST, RDF.type, XB.Host))
    return graph


def messages(result) -> str:
    return " ".join(result.messages()).lower()


def test_conforming_subject_identity_and_instance():
    result = validate(subject_graph(), "scope-identity")
    assert result.conforms, result.messages()


def test_current_did_must_mirror_active_credential():
    graph = subject_graph()
    graph.set((AGENT, XB.currentDid, Literal("did:integrity:" + "b" * 64)))
    result = validate(graph, "scope-identity")
    assert not result.conforms
    assert "currentdid must equal" in messages(result)


def test_revoked_credential_cannot_be_active():
    graph = subject_graph()
    graph.add((IDENTITY, XB.revokedAt, dt()))
    result = validate(graph, "scope-identity")
    assert not result.conforms
    assert "revoked or expired" in messages(result)


def test_key_did_is_never_promoted_to_subject():
    graph = subject_graph()
    key_did = "did:integrity:" + "c" * 64
    graph.set((AGENT, XB.currentDid, Literal(key_did)))
    graph.set((IDENTITY, XB.identityDid, Literal(key_did)))
    graph.set((IDENTITY, XB.didClass, XB.DidClassSubject))
    result = validate(graph, "scope-identity")
    assert not result.conforms
    assert "did class must match" in messages(result)


def test_instance_requires_host_and_durable_agent():
    graph = subject_graph()
    graph.remove((INSTANCE, XB.runsOn, None))
    result = validate(graph, "scope-identity")
    assert not result.conforms
    assert "runs on exactly one host" in messages(result)


def test_account_represents_one_principal_and_is_not_a_tenant():
    graph = new_graph()
    graph.add((ACCOUNT, RDF.type, XB.Account))
    graph.add((PRINCIPAL, RDF.type, XB.Principal))
    graph.add((ACCOUNT, XB.represents, PRINCIPAL))
    assert validate(graph, "scope-identity").conforms

    graph.add((ACCOUNT, XB.represents, XBI["principal/other"]))
    result = validate(graph, "scope-identity")
    assert not result.conforms
    assert "represents exactly one principal" in messages(result)

    graph = new_graph()
    graph.add((ACCOUNT, RDF.type, XB.Account))
    graph.add((ACCOUNT, RDF.type, XB.Tenant))
    graph.add((ACCOUNT, XB.represents, PRINCIPAL))
    assert not validate(graph, "scope-identity").conforms


def test_account_membership_is_tenant_scoped():
    graph = new_graph()
    membership = XBI["membership/m1"]
    graph.add((membership, RDF.type, XB.AccountMembership))
    graph.add((ACCOUNT, RDF.type, XB.Account))
    graph.add((ACCOUNT, XB.represents, PRINCIPAL))
    graph.add((PRINCIPAL, RDF.type, XB.Principal))
    graph.add((TENANT, RDF.type, XB.Tenant))
    graph.add((ROLE, RDF.type, XB.OperatorRole))
    graph.add((membership, XB.membershipAccount, ACCOUNT))
    graph.add((membership, XB.membershipTenant, TENANT))
    graph.add((membership, XB.membershipRole, ROLE))
    assert validate(graph, "scope-identity").conforms

    graph.remove((membership, XB.membershipRole, None))
    result = validate(graph, "scope-identity")
    assert not result.conforms


def test_v06_queries_are_shipped():
    assert "$principal" in load_query("operator-fleet")
    assert "$agent" in load_query("agent-namespaces")
    assert "$agent" in load_query("memory-readable-by")


MEMORY = XBI["memory/m1"]
NAMESPACE = XBI["namespace/n1"]
OWNER = XBI["tenant/t1"]
OTHER_TENANT = XBI["tenant/t2"]


def namespace_graph(scope=XB.NamespaceAgentPrivate):
    graph = new_graph()
    graph.add((NAMESPACE, RDF.type, XB.MemoryNamespace))
    graph.add((NAMESPACE, XB.ownedBy, OWNER))
    graph.add((NAMESPACE, XB.namespaceScope, scope))
    graph.add((MEMORY, RDF.type, XB.MemoryRecord))
    graph.add((MEMORY, XB.inNamespace, NAMESPACE))
    graph.add((MEMORY, XB.ownedBy, OWNER))
    return graph


def test_record_tenant_is_derived_from_its_namespace():
    graph = namespace_graph()
    assert validate(graph, "namespace-scope").conforms

    graph.set((MEMORY, XB.ownedBy, OTHER_TENANT))
    result = validate(graph, "namespace-scope")
    assert not result.conforms
    assert "derived" in messages(result)


def test_shared_external_namespace_requires_an_unexpired_share():
    from rdflib import Literal
    from rdflib.namespace import XSD

    graph = namespace_graph(XB.NamespaceSharedExternal)
    assert not validate(graph, "namespace-scope").conforms

    share = XBI["share/s1"]
    graph.add((share, RDF.type, XB.MemoryShare))
    graph.add((share, XB.sharedMemory, MEMORY))
    graph.add((share, XB.shareExpiresAt, Literal("2030-01-01T00:00:00+00:00", datatype=XSD.dateTime)))
    assert validate(graph, "namespace-scope").conforms


def test_public_namespace_requires_publication_evidence():
    graph = namespace_graph(XB.NamespacePublic)
    assert not validate(graph, "namespace-scope").conforms

    graph.add((NAMESPACE, XB.namespacePublication, XBI["publication/p1"]))
    assert validate(graph, "namespace-scope").conforms

