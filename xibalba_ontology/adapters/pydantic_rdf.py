"""Adapters that project existing payloads onto the shared vocabulary.

Consumers keep their pydantic models. These adapters translate a plain dict, a
pydantic model, or any object with matching attributes into ``xb:`` triples, so
adoption costs a response hook rather than a rewrite.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, XSD

from ..namespaces import PROV, XBI, XB, bind_all

_MISSING = object()


def _unwrap(payload: Any) -> Any:
    """Accept pydantic models, dataclasses, or plain mappings."""
    if payload is None:
        return None
    if isinstance(payload, Mapping):
        return payload
    dumper = getattr(payload, "model_dump", None)  # pydantic v2
    if callable(dumper):
        return dumper()
    dict_method = getattr(payload, "dict", None)  # pydantic v1
    if callable(dict_method):
        try:
            return dict_method()
        except TypeError:
            pass
    return payload


def _get(payload: Any, *names: str, default: Any = None) -> Any:
    """First present alias wins. Handles dicts and attribute objects."""
    payload = _unwrap(payload)
    for name in names:
        if isinstance(payload, Mapping) and name in payload:
            value = payload[name]
        else:
            value = getattr(payload, name, _MISSING)
        if value is not _MISSING and value is not None:
            return value
    return default


def _dt(value: Any) -> Literal | None:
    """Coerce an ISO string / datetime into an xsd:dateTime literal."""
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return Literal(parsed.isoformat(), datatype=XSD.dateTime)


def agent_uri(agent: Any) -> URIRef:
    """Stable IRI for an agent: its DID, or a name-derived fallback."""
    did = _get(agent, "did", "agent_did")
    if did:
        return URIRef(str(did))
    name = _get(agent, "display_name", "displayName", "name", "id", default="unknown")
    return XBI[f"agent/{str(name).strip().replace(' ', '-').lower()}"]


def tenant_uri(tenant: Any) -> URIRef:
    if isinstance(tenant, URIRef):
        return tenant
    text = str(tenant).strip()
    if text.startswith("http"):
        return URIRef(text)
    return XBI[f"tenant/{text}"]


def _add_agent(graph: Graph, agent: Any, tenant: Any = None) -> URIRef:
    node = agent_uri(agent)
    graph.add((node, RDF.type, XB.Agent))

    did = _get(agent, "did", "agent_did")
    if did:
        graph.add((node, XB.did, Literal(str(did), datatype=XSD.string)))

    name = _get(agent, "display_name", "displayName", "name")
    if name:
        graph.add((node, XB.displayName, Literal(str(name))))

    tenant_ref = tenant or _get(agent, "tenant_id", "tenantId", "tenant")
    if tenant_ref:
        graph.add((node, XB.withinTenant, tenant_uri(tenant_ref)))

    return node


def agent_to_graph(agent: Any, *, tenant: Any = None) -> Graph:
    """Project one agent (registration payload) into a data graph."""
    graph = Graph()
    bind_all(graph)
    _add_agent(graph, agent, tenant)
    return graph


def membership_to_graph(
    agents: Sequence[Any] | Iterable[Any],
    *,
    tenant: Any,
    surface: str,
    state: Any = None,
) -> Graph:
    """Project a fleet listing from one surface into ``xb:FleetMembership`` nodes.

    Run this per surface, then load all surfaces into one graph: duplicates and
    missing agents become visible as SHACL violations instead of UI disagreement.
    """
    graph = Graph()
    bind_all(graph)
    tenant_node = tenant_uri(tenant)

    for index, agent in enumerate(agents):
        agent_node = _add_agent(graph, agent, tenant)
        tail = str(agent_node).rsplit("/", 1)[-1].rsplit(":", 1)[-1][:24]
        membership = XBI[f"membership/{surface}/{index}-{tail}"]
        graph.add((membership, RDF.type, XB.FleetMembership))
        graph.add((membership, XB.memberAgent, agent_node))
        graph.add((membership, XB.memberOf, tenant_node))
        graph.add((membership, XB.observedOn, Literal(surface)))

        raw_state = _get(agent, "registration_state", "registrationState", "state", default=state)
        state_node = {
            "registered": XB.Registered,
            "pending": XB.PendingVerification,
            "pending_verification": XB.PendingVerification,
            "expired": XB.Expired,
        }.get(str(raw_state or "registered").lower().replace(" ", "_"), XB.Registered)
        graph.add((membership, XB.registrationState, state_node))

        enrolled = _dt(_get(agent, "enrolled_at", "enrolledAt", "created_at", "createdAt"))
        if enrolled is not None:
            graph.add((membership, XB.enrolledAt, enrolled))

        seen = _dt(_get(agent, "last_seen_at", "lastSeenAt", "updated_at", "updatedAt"))
        if seen is not None:
            graph.add((membership, XB.lastSeenAt, seen))

    return graph


def span_to_graph(span: Any) -> Graph:
    """Project an execution span (pre- or post-execution) into a data graph."""
    graph = Graph()
    bind_all(graph)

    agent_node = agent_uri(span)
    graph.add((agent_node, RDF.type, XB.Agent))

    span_id = _get(span, "span_id", "spanId", "id")
    node = URIRef(str(span_id)) if span_id and str(span_id).startswith("http") else XBI[f"span/{span_id or id(span)}"]
    graph.add((node, RDF.type, XB.Span))
    graph.add((node, PROV.wasAssociatedWith, agent_node))

    signature = _get(span, "signature", "span_signature")
    if signature:
        graph.add((node, XB.signature, Literal(str(signature))))

    intent_hash = _get(span, "intent_hash", "intentHash")
    if intent_hash:
        graph.add((node, XB.intentHash, Literal(str(intent_hash))))

    started = _dt(_get(span, "started_at", "startedAt", "issued_at", "issuedAt"))
    if started is not None:
        graph.add((node, PROV.startedAtTime, started))

    ended = _dt(_get(span, "ended_at", "endedAt", "finished_at"))
    if ended is not None:
        graph.add((node, PROV.endedAtTime, ended))

    pack = _get(span, "policy_pack", "policyPack", "pack")
    if pack:
        pack_node = URIRef(str(pack)) if str(pack).startswith("http") else XBI[f"pack/{pack}"]
        graph.add((pack_node, RDF.type, XB.PolicyPack))
        graph.add((node, XB.governedBy, pack_node))

    return graph


def receipt_to_graph(receipt: Any) -> Graph:
    """Project a bilateral receipt into a data graph."""
    graph = Graph()
    bind_all(graph)

    node = XBI[f"receipt/{_get(receipt, 'receipt_id', 'receiptId', 'id', default=id(receipt))}"]
    graph.add((node, RDF.type, XB.Receipt))

    span_ref = _get(receipt, "span_id", "spanId", "span")
    if span_ref:
        span_node = URIRef(str(span_ref)) if str(span_ref).startswith("http") else XBI[f"span/{span_ref}"]
        graph.add((span_node, RDF.type, XB.Span))
        graph.add((node, PROV.wasGeneratedBy, span_node))

    signature = _get(receipt, "signature", "receipt_signature")
    if signature:
        graph.add((node, XB.signature, Literal(str(signature))))

    index = _get(receipt, "merkle_leaf_index", "merkleLeafIndex", "leaf_index")
    if index is not None:
        graph.add((node, XB.merkleLeafIndex, Literal(int(index), datatype=XSD.nonNegativeInteger)))

    state = str(_get(receipt, "anchor_state", "anchorState", default="pending")).lower()
    state_node = {"anchored": XB.Anchored, "pending": XB.Pending, "failed": XB.Failed}.get(
        state, XB.Pending
    )
    graph.add((node, XB.anchorState, state_node))

    tx = _get(receipt, "anchor_tx_hash", "anchorTxHash", "tx_hash")
    if tx:
        graph.add((node, XB.anchorTxHash, Literal(str(tx))))

    return graph


def contact_to_graph(payload: Any, *, received_at: Any = None) -> Graph:
    """Project a landing-page contact submission into a data graph."""
    graph = Graph()
    bind_all(graph)

    node = XBI[f"contact/{_get(payload, 'id', default=datetime.now(timezone.utc).timestamp())}"]
    graph.add((node, RDF.type, XB.ContactSubmission))

    name = _get(payload, "name", "sender_name", "senderName")
    if name:
        graph.add((node, XB.senderName, Literal(str(name))))

    email = _get(payload, "email", "sender_email", "senderEmail")
    if email:
        graph.add((node, XB.senderEmail, Literal(str(email))))

    organization = _get(payload, "organization", "sender_organization", "senderOrganization")
    if organization:
        graph.add((node, XB.senderOrganization, Literal(str(organization))))

    message = _get(payload, "message", "message_body", "messageBody")
    if message:
        graph.add((node, XB.messageBody, Literal(str(message))))

    stamp = _dt(received_at or _get(payload, "received_at", "receivedAt") or datetime.now(timezone.utc))
    if stamp is not None:
        graph.add((node, XB.receivedAt, stamp))

    return graph


def parse_jsonld(document: str, **kwargs) -> Graph:
    """Parse a JSON-LD payload (e.g. an ``application/ld+json`` response)."""
    graph = Graph()
    bind_all(graph)
    graph.parse(data=document, format="json-ld", **kwargs)
    return graph


def to_jsonld(graph: Graph, *, indent: int | None = 2) -> str:
    """Serialize a data graph as JSON-LD for ``application/ld+json`` responses."""
    return graph.serialize(format="json-ld", indent=indent)


__all__ = [
    "agent_to_graph",
    "agent_uri",
    "contact_to_graph",
    "membership_to_graph",
    "parse_jsonld",
    "receipt_to_graph",
    "span_to_graph",
    "tenant_uri",
    "to_jsonld",
]
