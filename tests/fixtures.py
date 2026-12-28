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
#: Durable v2 subject form: did:integrity:agent:<26 base32 chars>.
SUBJECT_DID = "did:integrity:agent:g6r7tjfcwabqa4wgt6w5gdgxtu"
TENANT = "jacob-v-universe-org"
NOW = "2026-12-14T04:00:00+00:00"
GRANT_FROM = "2026-01-01T00:00:00+00:00"
GRANT_UNTIL = "2027-01-01T00:00:00+00:00"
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


def did_class_uri(did: str) -> URIRef:
    return XB.DidClassSubject if did.startswith("did:integrity:agent:") else XB.DidClassKey


def add_tenant(graph: Graph) -> URIRef:
    from rdflib.namespace import RDFS

    node = tenant()
    graph.add((node, RDF.type, XB.Tenant))
    graph.add((node, RDFS.label, Literal(TENANT)))
    return node


def add_identity(graph: Graph, agent_node: URIRef, did: str) -> URIRef:
    """Credential node for an agent (agent IS the subject, v0.8)."""
    tail = did.rsplit(":", 1)[-1][:24]
    node = XBI[f"identity/{tail}"]
    graph.add((node, RDF.type, XB.Identity))
    graph.add((node, XB.hasSubject, agent_node))
    graph.add((node, XB.identityDid, Literal(did)))
    graph.add((node, XB.didClass, did_class_uri(did)))
    graph.add((agent_node, XB.hasIdentity, node))
    graph.add((agent_node, XB.activeIdentity, node))
    return node


def add_agent(graph: Graph, *, did: str = DID, name: str = "hermes", with_tenant: bool = True) -> URIRef:
    node = URIRef(did)
    graph.add((node, RDF.type, XB.Agent))
    graph.add((node, RDF.type, XB.Subject))
    graph.add((node, XB.currentDid, Literal(did)))
    graph.add((node, XB.didClass, did_class_uri(did)))
    graph.add((node, XB.displayName, Literal(name)))
    add_identity(graph, node, did)
    if with_tenant:
        # v0.8: tenancy is FleetMembership only; ensure the tenant node exists.
        add_tenant(graph)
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
    state: URIRef = XB.RegistrationStateRegistered,
    with_observed: bool = True,
    asserted_by: str | None = "shield-store",
) -> URIRef:
    node = XBI[f"membership/{key}"]
    graph.add((node, RDF.type, XB.FleetMembership))
    graph.add((node, XB.memberAgent, agent_node))
    graph.add((node, XB.memberOf, add_tenant(graph)))
    graph.add((node, XB.registrationState, state))
    graph.add((node, XB.enrolledAt, dt()))
    if with_observed:
        graph.add((node, XB.observedOn, Literal(surface)))
    if asserted_by is not None:
        graph.add((node, XB.assertedBy, Literal(asserted_by)))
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


def receipt_graph(*, state: URIRef = XB.AnchorStateAnchored, tx_hash: str | None = TX) -> Graph:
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


def add_authority(
    graph: Graph,
    *,
    key: str = "g1",
    agent_node: URIRef,
    grantor_node: URIRef | None = None,
    action_class: URIRef = XB.Execute,
    tenant_node: URIRef | None = None,
    valid_from: str | None = GRANT_FROM,
    valid_until: str | None = GRANT_UNTIL,
    revoked_at: str | None = None,
) -> URIRef:
    node = XBI[f"authority-grant/{key}"]
    graph.add((node, RDF.type, XB.AuthorityGrant))
    grantor = grantor_node or XBI["agent/owner"]
    if grantor_node is None:
        graph.add((grantor, RDF.type, XB.HumanAgent))
    graph.add((node, XB.grantedBy, grantor))
    graph.add((node, XB.grantedTo, agent_node))
    graph.add((node, XB.grantsActionClass, action_class))
    tnode = tenant_node if tenant_node is not None else add_tenant(graph)
    graph.add((node, XB.grantTenant, tnode))
    if valid_from is not None:
        graph.add((node, XB.validFrom, dt(valid_from)))
    if valid_until is not None:
        graph.add((node, XB.validUntil, dt(valid_until)))
    if revoked_at is not None:
        graph.add((node, XB.revokedAt, dt(revoked_at)))
    return node


def authority_graph(**kwargs) -> Graph:
    graph = new_graph()
    agent_node = add_agent(graph)
    add_authority(graph, agent_node=agent_node, **kwargs)
    return graph


def add_control_zone(graph: Graph, *, agent_node: URIRef, zone: URIRef = XB.GreenZone) -> URIRef:
    graph.add((agent_node, XB.hasControlZone, zone))
    return agent_node


def add_erc8004(
    graph: Graph,
    *,
    agent_node: URIRef,
    key: str = "passport-1",
    registry: str = "0x72e21e44AdD6d6e7CAa02eaedF078630afC40819",
    chain_id: int = 84532,
    token_id: int = 10774,
    state: URIRef = XB.BindingVerified,
    verified_at: str | None = NOW,
    with_token: bool = True,
    extra_predicate: bool = False,
) -> URIRef:
    """Attach one ERC-8004 passport credential to a subject."""
    from rdflib.namespace import XSD

    node = XBI[f"erc8004/{key}"]
    graph.add((node, RDF.type, XB.Erc8004Identity))
    graph.add((node, XB.hasSubject, agent_node))
    graph.add((node, XB.erc8004Registry, Literal(registry)))
    graph.add((node, XB.chainId, Literal(chain_id, datatype=XSD.nonNegativeInteger)))
    if with_token:
        graph.add((node, XB.erc8004TokenId, Literal(token_id, datatype=XSD.nonNegativeInteger)))
    graph.add((node, XB.bindingState, state))
    if verified_at is not None:
        graph.add((node, XB.verifiedAt, dt(verified_at)))
    graph.add((node, XB.nftOwner, Literal("0x67bA5D723E1F5517afF7eb980E2f73a9e17aD556")))
    graph.add((node, XB.registrationSha256, Literal("e" * 64)))
    if extra_predicate:
        graph.add((node, XB.merkleLeafIndex, Literal(0, datatype=XSD.nonNegativeInteger)))
    return node


def proposal_graph(
    *,
    action_class: URIRef = XB.Execute,
    agent_node: URIRef | None = None,
    target: URIRef | None = None,
    intent_hash: str | None = SHA256,
    signature: str | None = "c2lnbmF0dXJl" * 4,
    requires_human_approval: bool | None = None,
    extra_predicate: bool = False,
    extra_target: bool = False,
) -> tuple[Graph, URIRef]:
    graph = new_graph()
    proposer = agent_node if agent_node is not None else add_agent(graph)
    node = XBI["proposal/p1"]
    graph.add((node, RDF.type, XB.ActionProposal))
    graph.add((node, XB.proposedBy, proposer))
    graph.add((node, XB.proposalActionClass, action_class))
    graph.add((node, XB.targetEntity, target or XBI["order/42"]))
    if extra_target:
        graph.add((node, XB.targetEntity, XBI["order/43"]))
    if intent_hash is not None:
        graph.add((node, XB.intentHash, Literal(intent_hash)))
    if signature is not None:
        graph.add((node, XB.signature, Literal(signature)))
    graph.add((node, PROV.generatedAtTime, dt()))
    if requires_human_approval is None:
        requires_human_approval = True if action_class == XB.Escalate else None
    if requires_human_approval is not None:
        graph.add(
            (node, XB.requiresHumanApproval, Literal(requires_human_approval, datatype=XSD.boolean))
        )
    if extra_predicate:
        graph.add((node, XB.merkleLeafIndex, Literal(0, datatype=XSD.nonNegativeInteger)))
    return graph, node

