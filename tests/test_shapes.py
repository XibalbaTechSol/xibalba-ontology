"""Each gate must accept the valid case and reject every violation it claims."""

from __future__ import annotations

import pytest

from xibalba_ontology import GuardrailViolation, validate
from xibalba_ontology.namespaces import XB

from . import fixtures as fx


def test_agent_registration_accepts_valid():
    result = validate(fx.agent_graph(), "agent-registration")
    assert result.conforms, result.messages()


def test_agent_registration_rejects_malformed_did():
    graph = fx.new_graph()
    fx.add_agent(graph, did="did:integrity:not-hex")
    result = validate(graph, "agent-registration")
    assert not result.conforms
    assert any("DID" in m for m in result.messages())


def test_agent_registration_rejects_missing_tenant():
    result = validate(fx.agent_graph(with_tenant=False), "agent-registration")
    assert not result.conforms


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
    result = validate(fx.receipt_graph(state=XB.Pending, tx_hash=None), "receipt")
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
    with pytest.raises(GuardrailViolation) as excinfo:
        validate(fx.agent_graph(with_tenant=False), "agent-registration", raise_on_fail=True)
    envelope = excinfo.value.to_dict()
    assert envelope["conforms"] is False
    assert envelope["reasons"][0]["shape"] == "agent-registration"
    assert envelope["reasons"][0]["message"]
