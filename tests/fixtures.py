"""Graph builders for shape fixtures.

Fixtures are built programmatically so each violation is expressed in one line
and cannot drift from the shape it targets.
"""

from __future__ import annotations

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, XSD

from xibalba_ontology.namespaces import PROV, XB, XBI, bind_all

DID = "did:integrity:" + "a" * 64
OTHER_DID = "did:integrity:" + "b" * 64
TENANT = "jacob-v-universe-org"
NOW = "2026-12-14T04:00:00+00:00"
SHA256 = "c" * 64
TX = "0x" + "d" * 64


def new_graph() -> Graph:
    graph = Graph()
    bind_all(graph)
    return graph


def dt(value: str = NOW) -> Literal:
    return Literal(value, datatype=XSD.dateTime)


def dec(value: str) -> Literal:
    return Literal(value, datatype=XSD.decimal)


def tenant(node: URIRef | None = None) -> URIRef:
    node = node or XBI[f"tenant/{TENANT}"]
    return node


def add_agent(graph: Graph, *, did: str = DID, name: str = "hermes", with_tenant: bool = True) -> URIRef:
    node = URIRef(did)
    graph.add((node, RDF.type, XB.Agent))
    graph.add((node, XB.did, Literal(did)))
    graph.add((node, XB.displayName, Literal(name)))
    if with_tenant:
        tnode = tenant()
        graph.add((tnode, RDF.type, XB.Tenant))
        graph.add((node, XB.withinTenant, tnode))
    return node


def agent_graph(**kwargs) -> Graph:
    graph = new_graph()
    add_agent(graph, **kwargs)
    return graph


def add_membership(
    graph: Graph,
    *,
    key: str = "m1",
    agent_node: URIRef,
    surface: str = "shield",
    state: URIRef = XB.Registered,
    with_observed: bool = True,
) -> URIRef:
    node = XBI[f"membership/{key}"]
    graph.add((node, RDF.type, XB.FleetMembership))
    graph.add((node, XB.memberAgent, agent_node))
    graph.add((node, XB.memberOf, tenant()))
    graph.add((node, XB.registrationState, state))
    graph.add((node, XB.enrolledAt, dt()))
    if with_observed:
        graph.add((node, XB.observedOn, Literal(surface)))
    return node


def fleet_graph(*, surfaces: tuple[str, ...] = ("shield",)) -> Graph:
    graph = new_graph()
    agent_node = add_agent(graph)
    for index, surface in enumerate(surfaces):
        add_membership(graph, key=f"{index}-{surface}", agent_node=agent_node, surface=surface)
    return graph


def span_graph(
    *,
    intent_hash: str | None = SHA256,
    signature: str | None = "c2lnbmF0dXJl" * 4,
    extra_predicate: bool = False,
) -> Graph:
    graph = new_graph()
    agent_node = add_agent(graph)
    node = XBI["span/s1"]
    graph.add((node, RDF.type, XB.Span))
    graph.add((node, PROV.wasAssociatedWith, agent_node))
    if signature is not None:
        graph.add((node, XB.signature, Literal(signature)))
    if intent_hash is not None:
        graph.add((node, XB.intentHash, Literal(intent_hash)))
    graph.add((node, PROV.startedAtTime, dt()))
    if extra_predicate:
        graph.add((node, XB.merkleLeafIndex, Literal(0, datatype=XSD.nonNegativeInteger)))
    return graph


def receipt_graph(*, state: URIRef = XB.Anchored, tx_hash: str | None = TX) -> Graph:
    graph = new_graph()
    span = XBI["span/s1"]
    graph.add((span, RDF.type, XB.Span))
    node = XBI["receipt/r1"]
    graph.add((node, RDF.type, XB.Receipt))
    graph.add((node, PROV.wasGeneratedBy, span))
    graph.add((node, XB.signature, Literal("c2lnbmF0dXJl" * 4)))
    graph.add((node, XB.merkleLeafIndex, Literal(7, datatype=XSD.nonNegativeInteger)))
    graph.add((node, XB.anchorState, state))
    if tx_hash is not None:
        graph.add((node, XB.anchorTxHash, Literal(tx_hash)))
    return graph


def ais_graph(
    *,
    grounding: str = "0.97",
    compliance: str = "0.99",
    sacrifice: str = "1.0",
    entropy: str = "0.95",
    total: str = "975.5",
) -> Graph:
    graph = new_graph()
    agent_node = add_agent(graph)
    node = XBI["score/s1"]
    graph.add((node, RDF.type, XB.AisScore))
    graph.add((node, XB.groundingScore, dec(grounding)))
    graph.add((node, XB.complianceScore, dec(compliance)))
    graph.add((node, XB.sacrificeScore, dec(sacrifice)))
    graph.add((node, XB.entropyScore, dec(entropy)))
    graph.add((node, XB.ais, dec(total)))
    graph.add((node, XB.scoresAgent, agent_node))
    return graph


def contact_graph(
    *,
    name: str = "Jacob Vickers",
    email: str = "jacob.v.universe@gmail.com",
    message: str = "Interested in a pilot.",
) -> Graph:
    graph = new_graph()
    node = XBI["contact/c1"]
    graph.add((node, RDF.type, XB.ContactSubmission))
    graph.add((node, XB.senderName, Literal(name)))
    graph.add((node, XB.senderEmail, Literal(email)))
    graph.add((node, XB.messageBody, Literal(message)))
    graph.add((node, XB.receivedAt, dt()))
    return graph


def clinical_graph(*, with_consent: bool = True, with_pack: bool = True) -> Graph:
    graph = new_graph()
    patient = XBI["patient/p1"]
    graph.add((patient, RDF.type, XB.Patient))
    node = XBI["encounter/e1"]
    graph.add((node, RDF.type, XB.Encounter))
    graph.add((node, XB.encounterPatient, patient))
    graph.add((node, PROV.startedAtTime, dt()))
    if with_consent:
        consent = XBI["consent/c1"]
        graph.add((consent, RDF.type, XB.Consent))
        graph.add((node, XB.consentBasis, consent))
    if with_pack:
        pack = XBI["pack/hipaa"]
        graph.add((pack, RDF.type, XB.PolicyPack))
        graph.add((node, XB.governedBy, pack))
    return graph
