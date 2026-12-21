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
    graph.add((AGENT, RDF.type, XB.Agent))
    graph.add((SUBJECT, RDF.type, XB.Subject))
    graph.add((AGENT, XB.hasSubject, SUBJECT))
    graph.add((AGENT, XB.activeIdentity, IDENTITY))
    graph.add((AGENT, XB.currentDid, Literal(SUBJECT_DID)))

    graph.add((IDENTITY, RDF.type, XB.Identity))
    graph.add((IDENTITY, XB.hasSubject, SUBJECT))
    graph.add((IDENTITY, XB.identityDid, Literal(SUBJECT_DID)))
    graph.add((IDENTITY, XB.didClass, XB.SubjectId))

    graph.add((INSTANCE, RDF.type, XB.AgentInstance))
    graph.add((INSTANCE, XB.instanceOf, AGENT))
    graph.add((INSTANCE, XB.runsOn, HOST))
    graph.add((HOST, RDF.type, XB.Host))
    return graph


def messages(result) -> str:
    return " ".join(result.messages()).lower()


def test_conforming_subject_identity_and_instance():
    result = validate(subject_graph(), "subject-identity")
    assert result.conforms, result.messages()


def test_current_did_must_mirror_active_credential():
    graph = subject_graph()
    graph.set((AGENT, XB.currentDid, Literal("did:integrity:" + "b" * 64)))
    result = validate(graph, "subject-identity")
    assert not result.conforms
    assert "currentdid must equal" in messages(result)


def test_revoked_credential_cannot_be_active():
    graph = subject_graph()
    graph.add((IDENTITY, XB.revokedAt, dt()))
    result = validate(graph, "subject-identity")
    assert not result.conforms
    assert "revoked or expired" in messages(result)


def test_key_did_is_never_promoted_to_subject():
    graph = subject_graph()
    key_did = "did:integrity:" + "c" * 64
    graph.set((AGENT, XB.currentDid, Literal(key_did)))
    graph.set((IDENTITY, XB.identityDid, Literal(key_did)))
    graph.set((IDENTITY, XB.didClass, XB.SubjectId))
    result = validate(graph, "subject-identity")
    assert not result.conforms
    assert "did class must match" in messages(result)


def test_instance_requires_host_and_durable_agent():
    graph = subject_graph()
    graph.remove((INSTANCE, XB.runsOn, None))
    result = validate(graph, "subject-identity")
    assert not result.conforms
    assert "runs on exactly one host" in messages(result)


def test_account_represents_one_principal_and_is_not_a_tenant():
    graph = new_graph()
    graph.add((ACCOUNT, RDF.type, XB.Account))
    graph.add((PRINCIPAL, RDF.type, XB.Principal))
    graph.add((ACCOUNT, XB.represents, PRINCIPAL))
    assert validate(graph, "account-principal").conforms

    graph.add((ACCOUNT, XB.represents, XBI["principal/other"]))
    result = validate(graph, "account-principal")
    assert not result.conforms
    assert "represents exactly one principal" in messages(result)

    graph = new_graph()
    graph.add((ACCOUNT, RDF.type, XB.Account))
    graph.add((ACCOUNT, RDF.type, XB.Tenant))
    graph.add((ACCOUNT, XB.represents, PRINCIPAL))
    assert not validate(graph, "account-principal").conforms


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
    assert validate(graph, "account-principal").conforms

    graph.remove((membership, XB.membershipRole, None))
    result = validate(graph, "account-principal")
    assert not result.conforms


def test_v06_queries_are_shipped():
    assert "$principal" in load_query("principal-fleet")
    assert "$account" in load_query("account-memberships")
