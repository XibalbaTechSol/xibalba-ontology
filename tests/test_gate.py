"""The ordered gate: shape, then truth, one decision envelope, fail-closed."""

from __future__ import annotations

import pytest

from xibalba_ontology import GuardrailViolation, guard
from xibalba_ontology.adapters import (
    authority_to_graph,
    membership_to_graph,
    proposal_to_graph,
    proposal_uri,
)
from xibalba_ontology.namespaces import XB

from . import fixtures as fx


def _full_graph(*, granted=XB.Execute, zone=XB.GreenZone):
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, agent_node=agent_node)
    fx.add_authority(graph, agent_node=agent_node, action_class=granted)
    fx.add_control_zone(graph, agent_node=agent_node, zone=zone)
    proposal_graph, proposal = fx.proposal_graph(agent_node=agent_node)
    for triple in proposal_graph:
        graph.add(triple)
    return graph, proposal


def test_guard_allows_when_shape_and_truth_pass():
    graph, proposal = _full_graph()
    decision = guard(
        graph,
        shape="action-proposal",
        preconditions=["agent-registered", "action-authorized", "zone-permits-action"],
        bindings={"proposal": proposal},
        now=fx.NOW,
    )
    assert decision.allowed
    assert decision.stage == "allow"
    assert [c.name for c in decision.checks] == [
        "agent-registered",
        "action-authorized",
        "zone-permits-action",
    ]
    assert decision.to_dict()["allowed"] is True


def test_guard_shape_failure_short_circuits_truth():
    # Proposal with a bad intent hash, but grant + zone present: the gate must
    # stop at shape and never reach the SPARQL endpoint.
    graph, proposal = _full_graph()
    broken, _ = fx.proposal_graph(intent_hash="not-a-hash")
    for triple in broken:
        graph.add(triple)
    decision = guard(
        graph,
        shape="action-proposal",
        preconditions=["action-authorized"],
        bindings={"proposal": proposal},
        now=fx.NOW,
    )
    assert not decision.allowed
    assert decision.stage == "shape"
    assert decision.checks == ()
    assert decision.reasons[0]["shape"] == "action-proposal"


def test_guard_truth_failure_reports_precondition():
    graph, proposal = _full_graph(granted=XB.Draft)
    decision = guard(
        graph,
        shape="action-proposal",
        preconditions=["action-authorized"],
        bindings={"proposal": proposal},
        now=fx.NOW,
    )
    assert not decision.allowed
    assert decision.stage == "truth"
    assert decision.reasons[0]["shape"] == "precondition:action-authorized"
    assert decision.reasons[0]["unavailable"] is False


def test_guard_missing_now_is_unavailable_not_allowed():
    graph, proposal = _full_graph()
    decision = guard(
        graph,
        preconditions=["action-authorized"],
        bindings={"proposal": proposal},
    )
    assert not decision.allowed
    assert decision.stage == "truth"
    assert decision.reasons[0]["unavailable"] is True


def test_guard_unknown_precondition_denies():
    graph, _ = _full_graph()
    decision = guard(graph, preconditions=["agent-authorised-typo"])
    assert not decision.allowed
    assert decision.stage == "truth"
    assert "unknown precondition" in decision.reasons[0]["message"]


def test_guard_raise_on_fail_uses_one_error_type():
    graph, proposal = _full_graph(granted=XB.Draft)
    with pytest.raises(GuardrailViolation) as excinfo:
        guard(
            graph,
            shape="action-proposal",
            preconditions=["action-authorized"],
            bindings={"proposal": proposal},
            now=fx.NOW,
            raise_on_fail=True,
        )
    envelope = excinfo.value.to_dict()
    assert envelope["conforms"] is False
    assert envelope["reasons"][0]["shape"] == "precondition:action-authorized"


def test_guard_end_to_end_from_adapters():
    payload = {
        "proposal_id": "p1",
        "agent_did": fx.DID,
        "tenant_id": fx.TENANT,
        "action_class": "execute",
        "target": "https://ontology.xibalba.solutions/instances#order/42",
        "intent_hash": fx.SHA256,
    }
    graph = proposal_to_graph(payload)
    grant = authority_to_graph(
        {
            "grant_id": "g1",
            "granted_by": "did:integrity:" + "e" * 64,
            "granted_to": fx.DID,
            "grants_action_class": "execute",
            "tenant_id": fx.TENANT,
            "valid_from": fx.GRANT_FROM,
            "valid_until": fx.GRANT_UNTIL,
        }
    )
    for triple in grant:
        graph.add(triple)
    # v0.8 action-authorized requires a registered FleetMembership (tenancy).
    for triple in membership_to_graph(
        [{"did": fx.DID, "display_name": "hermes"}], tenant=fx.TENANT, surface="local"
    ):
        graph.add(triple)
    from rdflib.namespace import RDF

    graph.add((__import__("rdflib").URIRef(fx.DID), XB.hasControlZone, XB.GreenZone))

    decision = guard(
        graph,
        shape="action-proposal",
        preconditions=["action-authorized", "zone-permits-action"],
        bindings={"proposal": proposal_uri(payload)},
        now=fx.NOW,
    )
    assert decision.allowed, decision.to_dict()
