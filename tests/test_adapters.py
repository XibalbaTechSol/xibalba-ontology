"""Adapters must produce graphs that pass the shape they target."""

from __future__ import annotations

from xibalba_ontology import load_graph, validate
from xibalba_ontology.adapters import (
    agent_to_graph,
    contact_to_graph,
    membership_to_graph,
    parse_jsonld,
    receipt_to_graph,
    span_to_graph,
    to_jsonld,
)

DID = "did:integrity:" + "a" * 64
OTHER = "did:integrity:" + "b" * 64
TENANT = "jacob-v-universe-org"


def test_agent_to_graph_conforms():
    graph = agent_to_graph(
        {"did": DID, "display_name": "hermes", "tenant_id": TENANT}
    )
    result = validate(graph, "agent-registration")
    assert result.conforms, result.messages()


def test_agent_to_graph_accepts_camel_case_payload():
    graph = agent_to_graph({"did": DID, "displayName": "hermes", "tenantId": TENANT})
    assert validate(graph, "agent-registration").conforms


def test_membership_projection_parity_across_surfaces():
    agents = [
        {"did": DID, "display_name": "hermes"},
        {"did": OTHER, "display_name": "agy"},
    ]
    graphs = [
        membership_to_graph(agents, tenant=TENANT, surface=surface)
        for surface in ("shield", "cortex", "console", "oracle")
    ]

    combined = load_graph()
    combined.remove((None, None, None))
    for graph in graphs:
        for triple in graph:
            combined.add(triple)

    from xibalba_ontology import load_query

    assert list(combined.query(load_query("fleet-parity"))) == []
    assert validate(graphs[0], "fleet-projection").conforms


def test_span_adapter_conforms():
    graph = span_to_graph(
        {
            "span_id": "s1",
            "did": DID,
            "signature": "c2lnbmF0dXJl" * 4,
            "intent_hash": "c" * 64,
            "started_at": "2026-12-14T04:00:00Z",
            "policy_pack": "bcc",
        }
    )
    result = validate(graph, "span")
    assert result.conforms, result.messages()


def test_receipt_adapter_conforms_when_anchored():
    graph = receipt_to_graph(
        {
            "receipt_id": "r1",
            "span_id": "s1",
            "signature": "c2lnbmF0dXJl" * 4,
            "merkle_leaf_index": 3,
            "anchor_state": "anchored",
            "anchor_tx_hash": "0x" + "d" * 64,
        }
    )
    assert validate(graph, "receipt").conforms


def test_contact_adapter_conforms():
    graph = contact_to_graph(
        {
            "name": "Jacob Vickers",
            "email": "jacob.v.universe@gmail.com",
            "organization": "Xibalba Solutions",
            "message": "Pilot request.",
        }
    )
    result = validate(graph, "contact-submission")
    assert result.conforms, result.messages()


def test_jsonld_round_trip_preserves_fleet():
    source = membership_to_graph(
        [{"did": DID, "display_name": "hermes"}], tenant=TENANT, surface="shield"
    )
    document = to_jsonld(source)
    assert "FleetMembership" in document or "fleet" in document.lower()

    reloaded = parse_jsonld(document)
    assert len(reloaded) > 0
    assert validate(reloaded, "fleet-projection").conforms
