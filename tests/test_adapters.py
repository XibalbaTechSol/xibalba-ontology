"""Adapters must produce graphs that pass the shape they target."""

from __future__ import annotations

from xibalba_ontology import load_graph, load_query, validate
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


def test_proposal_adapter_conforms():
    from xibalba_ontology.adapters import proposal_to_graph

    graph = proposal_to_graph(
        {
            "proposal_id": "p1",
            "agent_did": DID,
            "tenant_id": TENANT,
            "action_class": "execute",
            "target": "https://ontology.xibalba.solutions/instances#order/42",
            "intent_hash": "c" * 64,
        }
    )
    result = validate(graph, "action-proposal")
    assert result.conforms, result.messages()


def test_proposal_adapter_escalate_sets_human_approval():
    from xibalba_ontology.adapters import proposal_to_graph

    graph = proposal_to_graph(
        {
            "proposal_id": "p2",
            "agent_did": DID,
            "tenant_id": TENANT,
            "action_class": "escalate",
            "target": "order/42",
            "intent_hash": "c" * 64,
        }
    )
    assert validate(graph, "action-proposal").conforms


def test_proposal_uri_is_deterministic():
    from xibalba_ontology.adapters import proposal_uri

    assert proposal_uri({"proposal_id": "p9"}) == proposal_uri({"id": "p9"})


def test_authority_adapter_conforms():
    from xibalba_ontology.adapters import authority_to_graph

    graph = authority_to_graph(
        {
            "grant_id": "g1",
            "granted_by": OTHER,
            "granted_to": DID,
            "grants_action_class": ["read", "execute"],
            "tenant_id": TENANT,
            "valid_from": "2026-01-01T00:00:00Z",
            "valid_until": "2027-01-01T00:00:00Z",
        }
    )
    result = validate(graph, "authority-grant")
    assert result.conforms, result.messages()


def test_membership_emits_instance_placement():
    from rdflib import URIRef

    from xibalba_ontology.namespaces import XB

    graph = membership_to_graph(
        [
            {
                "did": DID,
                "display_name": "shield.local.pc",
                "runs_on": "xibalba-workstation",
                "deployment_scope": "dedicated_local",
            }
        ],
        tenant=TENANT,
        surface="shield",
    )
    agent = URIRef(DID)
    # v0.8: placement lives on the AgentInstance, not the durable agent.
    instances = list(graph.subjects(XB.instanceOf, agent))
    assert len(instances) == 1
    hosts = list(graph.objects(instances[0], XB.runsOn))
    assert len(hosts) == 1
    assert (hosts[0], XB.hostName, None) in graph
    assert list(graph.objects(instances[0], XB.deploymentScope)) == [XB.DedicatedLocal]
    assert validate(graph, "fleet-projection").conforms


def test_unknown_deployment_scope_raises_instead_of_defaulting():
    import pytest

    with pytest.raises(ValueError, match="unknown deployment scope"):
        membership_to_graph(
            [{"did": DID, "deployment_scope": "everywhere-ish"}],
            tenant=TENANT,
            surface="shield",
        )


def test_account_fleet_query_scopes_agents_to_one_tenant():
    from rdflib import Variable

    from xibalba_ontology.adapters import tenant_uri
    from xibalba_ontology.namespaces import XB

    shared = {"did": DID, "display_name": "shield.cloud", "deployment_scope": "shared_cloud"}
    local_pc = {
        "did": OTHER,
        "display_name": "shield.local.pc",
        "runs_on": "xibalba-workstation",
        "deployment_scope": "dedicated_local",
    }
    combined = load_graph()
    for triple in membership_to_graph(
        [shared, local_pc], tenant=TENANT, surface="shield"
    ):
        combined.add(triple)
    # The same shared cloud agent, enrolled under a second tenant (the
    # endpoint on another device): one DID, one membership per tenant.
    for triple in membership_to_graph([shared], tenant="rachel-clinic", surface="shield"):
        combined.add(triple)

    def fleet(tenant: str):
        return {
            str(row.did): row
            for row in combined.query(
                load_query("account-fleet"),
                initBindings={Variable("tenant"): tenant_uri(tenant)},
            )
        }

    mine = fleet(TENANT)
    assert set(mine) == {DID, OTHER}
    assert str(mine[OTHER].scope).endswith("#DedicatedLocal")
    assert str(mine[OTHER].hostName) == "xibalba-workstation"
    assert str(mine[DID].scope).endswith("#SharedCloud")
    assert str(mine[DID].state).endswith("#RegistrationStateRegistered")

    hers = fleet("rachel-clinic")
    # Shared cloud serves her endpoint too; this PC's dedicated local does not.
    assert set(hers) == {DID}


def test_unknown_action_class_raises_instead_of_defaulting():
    import pytest

    from xibalba_ontology.adapters import proposal_to_graph

    with pytest.raises(ValueError, match="unknown action class"):
        proposal_to_graph(
            {
                "proposal_id": "p3",
                "agent_did": DID,
                "action_class": "yolo",
                "target": "order/1",
                "intent_hash": "c" * 64,
            }
        )
