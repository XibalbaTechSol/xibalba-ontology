"""Each gate must accept the valid case and reject every violation it claims."""

from __future__ import annotations

import pytest

from xibalba_ontology import GuardrailViolation, validate
from xibalba_ontology.namespaces import XB

from . import fixtures as fx


def test_agent_registration_accepts_valid():
    result = validate(fx.agent_graph(), "agent-registration")
    assert result.conforms, result.messages()


def test_agent_registration_accepts_v2_subject_did():
    """The durable subject form is the current identity, not an exception."""
    result = validate(fx.agent_graph(did=fx.SUBJECT_DID), "agent-registration")
    assert result.conforms, result.messages()


def test_agent_registration_rejects_malformed_did():
    graph = fx.new_graph()
    fx.add_agent(graph, did="did:integrity:not-hex")
    result = validate(graph, "agent-registration")
    assert not result.conforms
    assert any("DID" in m for m in result.messages())


def test_agent_registration_does_not_require_tenant_edge():
    """v0.8: tenancy is FleetMembership, not an agent property; registration
    validates the agent alone (agent-registered precondition checks membership)."""
    result = validate(fx.agent_graph(with_tenant=False), "agent-registration")
    assert result.conforms, result.messages()


def test_span_accepts_valid():
    result = validate(fx.span_graph(), "span")
    assert result.conforms, result.messages()


def test_span_rejects_missing_intent_hash():
    result = validate(fx.span_graph(intent_hash=None), "span")
    assert not result.conforms


def test_span_rejects_unknown_predicate():
    """Closed shape: an undeclared predicate cannot leak between services."""
    result = validate(fx.span_graph(extra_predicate=True), "span")
    assert not result.conforms
    assert any("Closed" in m or "closed" in m for m in result.messages())


def test_receipt_accepts_anchored_with_tx_hash():
    result = validate(fx.receipt_graph(), "receipt")
    assert result.conforms, result.messages()


def test_receipt_rejects_anchored_without_tx_hash():
    result = validate(fx.receipt_graph(tx_hash=None), "receipt")
    assert not result.conforms
    assert any("transaction hash" in m for m in result.messages())


def test_receipt_accepts_pending_without_tx_hash():
    result = validate(fx.receipt_graph(state=XB.AnchorStatePending, tx_hash=None), "receipt")
    assert result.conforms, result.messages()


def test_ais_accepts_valid_score():
    result = validate(fx.ais_graph(), "ais")
    assert result.conforms, result.messages()


def test_ais_enforces_zero_collapse():
    result = validate(fx.ais_graph(grounding="0.0", total="812.0"), "ais")
    assert not result.conforms
    assert any("Zero-collapse" in m for m in result.messages())


def test_ais_rejects_out_of_range_dimension():
    result = validate(fx.ais_graph(grounding="1.4"), "ais")
    assert not result.conforms


def test_fleet_projection_accepts_single_membership():
    result = validate(fx.fleet_graph(), "fleet-projection")
    assert result.conforms, result.messages()


def test_fleet_projection_rejects_duplicate_membership():
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, key="m1", agent_node=agent_node, surface="shield")
    fx.add_membership(graph, key="m2", agent_node=agent_node, surface="console")
    result = validate(graph, "fleet-projection")
    assert not result.conforms
    assert any("Duplicate fleet membership" in m for m in result.messages())


def test_fleet_projection_rejects_unknown_surface():
    result = validate(fx.fleet_graph(surfaces=("mystery-ui",)), "fleet-projection")
    assert not result.conforms


def test_fleet_projection_requires_evidence_source():
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, key="m1", agent_node=agent_node, asserted_by=None)
    result = validate(graph, "fleet-projection")
    assert not result.conforms
    assert any("evidence source" in m for m in result.messages())


def test_fleet_projection_rejects_unknown_evidence_source():
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, key="m1", agent_node=agent_node, asserted_by="vibes")
    result = validate(graph, "fleet-projection")
    assert not result.conforms


def test_fleet_projection_rejects_synthetic_agent_from_oracle():
    from rdflib import Literal
    from rdflib.namespace import XSD

    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    graph.add((agent_node, XB.synthetic, Literal(True, datatype=XSD.boolean)))
    fx.add_membership(graph, key="m1", agent_node=agent_node, asserted_by="oracle-directory")
    result = validate(graph, "fleet-projection")
    assert not result.conforms
    assert any("Synthetic agent" in m for m in result.messages())


def test_contact_accepts_valid_submission():
    result = validate(fx.contact_graph(), "contact-submission")
    assert result.conforms, result.messages()


def test_contact_rejects_malformed_email():
    result = validate(fx.contact_graph(email="not-an-email"), "contact-submission")
    assert not result.conforms


def test_contact_rejects_oversized_name():
    result = validate(fx.contact_graph(name="x" * 121), "contact-submission")
    assert not result.conforms


def test_clinical_accepts_encounter_with_consent():
    result = validate(fx.clinical_graph(), "clinical-encounter")
    assert result.conforms, result.messages()


def test_clinical_rejects_encounter_without_consent():
    result = validate(fx.clinical_graph(with_consent=False), "clinical-encounter")
    assert not result.conforms
    assert any("consent basis" in m for m in result.messages())


def test_clinical_rejects_encounter_without_policy_pack():
    result = validate(fx.clinical_graph(with_pack=False), "clinical-encounter")
    assert not result.conforms


def test_raise_on_fail_gives_machine_readable_reasons():
    graph = fx.new_graph()
    fx.add_agent(graph, did="did:integrity:not-hex")
    with pytest.raises(GuardrailViolation) as excinfo:
        validate(graph, "agent-registration", raise_on_fail=True)
    envelope = excinfo.value.to_dict()
    assert envelope["conforms"] is False
    assert envelope["reasons"][0]["shape"] == "agent-registration"
    assert envelope["reasons"][0]["message"]


def test_action_proposal_accepts_valid():
    graph, _ = fx.proposal_graph()
    result = validate(graph, "action-proposal")
    assert result.conforms, result.messages()


def test_action_proposal_rejects_missing_intent_hash():
    graph, _ = fx.proposal_graph(intent_hash=None)
    result = validate(graph, "action-proposal")
    assert not result.conforms


def test_action_proposal_rejects_multiple_targets():
    graph, _ = fx.proposal_graph(extra_target=True)
    result = validate(graph, "action-proposal")
    assert not result.conforms
    assert any("exactly one entity" in m for m in result.messages())


def test_action_proposal_rejects_unknown_predicate():
    graph, _ = fx.proposal_graph(extra_predicate=True)
    result = validate(graph, "action-proposal")
    assert not result.conforms
    assert any("Closed" in m or "closed" in m for m in result.messages())


def test_action_proposal_escalate_requires_human_approval():
    graph, _ = fx.proposal_graph(action_class=XB.Escalate, requires_human_approval=False)
    result = validate(graph, "action-proposal")
    assert not result.conforms
    assert any("requiresHumanApproval" in m for m in result.messages())


def test_action_proposal_escalate_accepts_human_approval():
    graph, _ = fx.proposal_graph(action_class=XB.Escalate, requires_human_approval=True)
    result = validate(graph, "action-proposal")
    assert result.conforms, result.messages()


def test_authority_grant_accepts_valid():
    result = validate(fx.authority_graph(), "authority-grant")
    assert result.conforms, result.messages()


def test_authority_grant_rejects_expiry_before_start():
    graph = fx.authority_graph(valid_from=fx.GRANT_UNTIL, valid_until=fx.GRANT_FROM)
    result = validate(graph, "authority-grant")
    assert not result.conforms
    assert any("expire before it begins" in m for m in result.messages())


def test_authority_grant_rejects_missing_expiry():
    result = validate(fx.authority_graph(valid_until=None), "authority-grant")
    assert not result.conforms
    assert any("expiry" in m for m in result.messages())


def _passport_graph(**kwargs):
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_erc8004(graph, agent_node=agent_node, **kwargs)
    return graph


def test_erc8004_binding_accepts_valid_passport():
    result = validate(_passport_graph(), "erc8004-binding")
    assert result.conforms, result.messages()


def test_erc8004_binding_rejects_missing_token():
    result = validate(_passport_graph(with_token=False), "erc8004-binding")
    assert not result.conforms
    assert any("token id" in m for m in result.messages())


def test_erc8004_binding_rejects_malformed_registry():
    result = validate(_passport_graph(registry="not-an-address"), "erc8004-binding")
    assert not result.conforms


def test_erc8004_binding_requires_verification_time_when_verified():
    result = validate(_passport_graph(verified_at=None), "erc8004-binding")
    assert not result.conforms
    assert any("verifiedAt" in m or "verified" in m for m in result.messages())


def test_erc8004_binding_rejects_unknown_predicate():
    result = validate(_passport_graph(extra_predicate=True), "erc8004-binding")
    assert not result.conforms
    assert any("Closed" in m or "closed" in m for m in result.messages())
