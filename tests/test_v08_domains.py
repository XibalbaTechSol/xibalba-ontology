"""v0.8: domain modules, new shapes/adapters/preconditions, JSON-LD completeness."""

from __future__ import annotations

import json

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

from tests.fixtures import DID, dt, new_graph, tenant as tenant_node
from xibalba_ontology import ask, load_graph, ontology_version, validate
from xibalba_ontology.adapters import (
    antibody_to_graph,
    bundle_to_graph,
    compliance_finding_to_graph,
    condition_to_graph,
    control_mapping_to_graph,
    control_to_graph,
    encounter_to_graph,
    erc8004_to_graph,
    evidence_report_to_graph,
    identity_to_graph,
    medication_request_to_graph,
    memory_to_graph,
    observation_to_graph,
    order_to_graph,
    policy_pack_to_graph,
)
from xibalba_ontology import jsonld_context_terms
from xibalba_ontology.namespaces import XB, XBI


def _merged(*graphs: Graph) -> Graph:
    out = Graph()
    for g in graphs:
        for triple in g:
            out.add(triple)
    return out


# ---------------------------------------------------------------------------
# Removed vocabulary stays removed; links that were missing now exist
# ---------------------------------------------------------------------------


def test_deprecated_v07_terms_are_gone():
    graph = load_graph()
    for term in (
        XB.did,
        XB.withinTenant,
        XB.controls,
        XB.accountOf,
        XB.ownedByOperator,
        XB.Operator,
        XB.Registered,
        XB.Anchored,
        XB.SubjectId,
        XB.LegacyKeyId,
        XB.MemoryDocument,
    ):
        typed = [
            t
            for t in graph.triples((term, RDF.type, None))
            if str(t[2]) != str(OWL.deprecated)
        ]
        assert not typed, f"{term} still defined in v0.8"


def test_human_agent_is_a_person_and_disjoints_exist():
    graph = load_graph()
    assert (XB.HumanAgent, RDFS.subClassOf, XB.Person) in graph
    assert (XB.Person, OWL.disjointWith, XB.SoftwareAgent) in graph
    assert (XB.Identity, OWL.disjointWith, XB.Subject) in graph
    assert (XB.Tenant, OWL.disjointWith, XB.Agent) in graph
    assert (XB.Host, OWL.disjointWith, XB.Agent) in graph
    assert (XB.OtelSpan, OWL.disjointWith, XB.Span) in graph


def test_erc8004_composite_key_axiomatized():
    graph = load_graph()
    keys = list(graph.objects(XB.Erc8004Identity, OWL.hasKey, None))
    assert keys, "ERC-8004 composite key must be an owl:hasKey"
    lst = keys[0]
    printable = []
    node = lst
    while node is not None and str(node) != str(RDF.nil):
        first = graph.value(node, RDF.first)
        if first is None:
            break
        printable.append(str(first).split("#")[-1])
        node = graph.value(node, RDF.rest)
    assert printable == ["erc8004Registry", "chainId", "erc8004TokenId"]


def test_version_is_08_everywhere():
    assert ontology_version() == "0.8.0"
    graph = load_graph()
    versions = {str(o) for _, _, o in graph.triples((None, OWL.versionInfo, None))}
    assert versions == {"0.8.0"}


def test_jsonld_context_covers_every_defined_term():
    graph = load_graph()
    ctx_terms = jsonld_context_terms()
    defined = set()
    for cls in (OWL.Class,):
        for s in graph.subjects(RDF.type, cls):
            if str(s).startswith(str(XB)):
                defined.add(str(s).split("#")[-1])
    for s in graph.subjects(RDF.type, OWL.NamedIndividual):
        if str(s).startswith(str(XB)):
            defined.add(str(s).split("#")[-1])
    for s in set(graph.subjects(RDF.type, OWL.ObjectProperty)) | set(
        graph.subjects(RDF.type, OWL.DatatypeProperty)
    ):
        if str(s).startswith(str(XB)):
            defined.add(str(s).split("#")[-1])
    # xb:startedAt/xb:endedAt collide with the context's prov:startedAtTime /
    # prov:endedAtTime aliases under the same JSON-LD keys; the xb: forms stay
    # reachable via the xb: prefix. Every other term needs an explicit entry.
    missing = defined - ctx_terms - {"startedAt", "endedAt"}
    assert not missing, f"terms missing from JSON-LD context: {sorted(missing)}"


# ---------------------------------------------------------------------------
# Identity / tenant / host / policy-pack / control-zone shapes
# ---------------------------------------------------------------------------


def test_identity_shape_and_adapter():
    graph = identity_to_graph(
        {"identity_did": DID, "did_class": "subject"}, subject=XBI["agent/a1"]
    )
    # did_class "subject" is not canonical vocabulary; adapter must map DID form.
    result = validate(graph, "identity")
    assert result.conforms, result.messages()

    bad = identity_to_graph({"identity_did": "did:web:example"}, subject=XBI["agent/a1"])
    assert not validate(bad, "identity").conforms


def test_tenant_and_host_shapes():
    graph = new_graph()
    tnode = tenant_node()
    graph.add((tnode, RDF.type, XB.Tenant))
    assert not validate(graph, "tenant").conforms  # no label yet
    graph.add((tnode, RDFS.label, Literal("Acme")))
    assert validate(graph, "tenant").conforms, validate(graph, "tenant").messages()

    host = XBI["host/h1"]
    graph.add((host, RDF.type, XB.Host))
    assert not validate(graph, "host").conforms
    graph.add((host, XB.hostName, Literal("ws-1")))
    assert validate(graph, "host").conforms, validate(graph, "host").messages()


def test_policy_pack_shape():
    graph = policy_pack_to_graph(
        {"name": "hipaa", "version": "0.1.0", "kernel_range": ">=1.0.0 <2.0.0",
         "decision_contract": "integrity.decision/1", "entrypoint": "data.integrity.pack.decision"}
    )
    assert validate(graph, "policy-pack").conforms, validate(graph, "policy-pack").messages()


def test_control_zone_named_ceilings():
    graph = new_graph()
    graph.add((XB.GreenZone, XB.zoneCeiling, XB.Execute))
    assert validate(graph, "control-zone").conforms
    graph.remove((XB.GreenZone, XB.zoneCeiling, XB.Execute))
    graph.add((XB.GreenZone, XB.zoneCeiling, XB.Read))
    assert not validate(graph, "control-zone").conforms


# ---------------------------------------------------------------------------
# ERC-8004 duplicate rejection
# ---------------------------------------------------------------------------


def test_erc8004_duplicate_binding_rejected():
    one = erc8004_to_graph(
        {
            "erc8004_registry": "0x" + "1" * 40,
            "chain_id": 84532,
            "erc8004_token_id": 7,
            "binding_state": "verified",
            "verified_at": "2026-01-01T00:00:00+00:00",
        },
        subject_did=DID,
    )
    assert validate(one, "erc8004-binding").conforms, validate(one, "erc8004-binding").messages()
    two = erc8004_to_graph(
        {
            "uri": "https://ontology.xibalba.solutions/instances#erc8004/other",
            "erc8004_registry": "0x" + "1" * 40,
            "chain_id": 84532,
            "erc8004_token_id": 7,
            "binding_state": "verified",
            "verified_at": "2026-01-01T00:00:00+00:00",
        },
        subject_did=DID,
    )
    both = _merged(one, two)
    assert not validate(both, "erc8004-binding").conforms


# ---------------------------------------------------------------------------
# Clinical
# ---------------------------------------------------------------------------


def test_clinical_record_adapters_validate():
    patient = XBI["patient/p1"]
    encounter = encounter_to_graph(
        {
            "id": "e1",
            "patient_id": "p1",
            "started_at": "2026-01-01T10:00:00+00:00",
            "policy_pack": "hipaa",
        },
        patient=patient,
        consent=XBI["consent/c1"],
    )
    result = validate(encounter, "clinical-encounter")
    assert result.conforms, result.messages()

    condition = condition_to_graph(
        {"icd10_code": "I10", "description": "Hypertension", "severity": "primary"},
        patient=patient,
    )
    result = validate(condition, "clinical-record")
    assert result.conforms, result.messages()

    medication = medication_request_to_graph(
        {"medication_name": "Metformin", "dosage": "500 mg", "route": "oral",
         "is_high_risk": True, "start_date": "2026-01-01"},
        patient=patient,
    )
    result = validate(medication, "clinical-record")
    assert result.conforms, result.messages()

    bad_med = medication_request_to_graph(
        {"medication_name": "X", "route": "intravenous"}, patient=patient
    )
    assert not validate(bad_med, "clinical-record").conforms

    wound = observation_to_graph(
        {"observation_code": "wound", "staging": "stage_2", "length_cm": 2.5},
        patient=patient,
    )
    result = validate(wound, "clinical-record")
    assert result.conforms, result.messages()


def test_consent_active_precondition():
    graph = encounter_to_graph(
        {"id": "e1", "started_at": "2026-01-01T10:00:00+00:00"},
        patient=XBI["patient/p1"],
        consent=XBI["consent/c1"],
    )
    enc = XBI["encounter/e1"]
    graph.add((XBI["consent/c1"], XB.consentStatus, XB.ConsentStatusGranted))
    assert ask(graph, "consent-active", now="2026-06-01T00:00:00+00:00", encounter=enc)
    graph.set((XBI["consent/c1"], XB.consentStatus, XB.ConsentStatusRevoked))
    assert not ask(graph, "consent-active", now="2026-06-01T00:00:00+00:00", encounter=enc)


# ---------------------------------------------------------------------------
# Immunity
# ---------------------------------------------------------------------------

_ANTIBODY = {
    "descriptor": {
        "behavior_class": "credential_access",
        "capabilities": ["read_sensitive"],
        "target_classes": ["credential_store"],
        "privacy": {"salt_id": "tenant-1", "k_min": 5},
    },
    "label": "malicious",
    "evidence_sources": ["tier3"],
    "decision": {"action": "contain", "rule_id": "mesh-r-1", "tier": "tier3"},
    "reporter_id": "rep-1",
    "tenant_ref": "acme",
    "consent_scope": "tenant_shared",
    "created_at": "2026-01-01T00:00:00+00:00",
    "nonce": "n-1",
    "signature": "c2lnbmF0dXJl" * 4,
}


def test_antibody_adapter_validates_and_closed_descriptor():
    graph = antibody_to_graph(_ANTIBODY)
    result = validate(graph, "immunity")
    assert result.conforms, result.messages()

    # Raw content cannot leak: an argv predicate on the descriptor breaks the closed shape.
    desc = next(graph.subjects(RDF.type, XB.BehaviorDescriptor))
    graph.add((desc, URIRef("https://example.invalid/argv"), Literal("rm -rf")))
    assert not validate(graph, "immunity").conforms


def test_antibody_tenant_shared_requires_kmin():
    payload = json.loads(json.dumps(_ANTIBODY))
    payload["descriptor"]["privacy"]["k_min"] = 2
    graph = antibody_to_graph(payload)
    result = validate(graph, "immunity")
    assert not result.conforms
    assert any("k-anonymity" in m for m in result.messages())


def test_bundle_adapter_and_active_precondition():
    bundle = {
        "bundle_id": "bnd-1",
        "version": 3,
        "created_at": "2026-01-01T00:00:00+00:00",
        "expires_at": "2027-01-01T00:00:00+00:00",
        "signature": {"alg": "ed25519", "key_id": "k1", "sig": "c2lnbmF0dXJl" * 4},
        "rules": [
            {
                "rule_id": "mesh-r-1",
                "match": {"behavior_class": "credential_access"},
                "action": "contain",
                "severity": "high",
                "confidence": 0.9,
                "provenance": {
                    "antibody_ids": ["a1"],
                    "reporter_count": 7,
                    "tenants": 2,
                    "sources": ["tier3"],
                    "privacy_mechanism": "laplace",
                    "cluster_mode": "exact",
                },
            }
        ],
    }
    graph = bundle_to_graph(bundle)
    result = validate(graph, "immunity")
    assert result.conforms, result.messages()
    node = XBI["immunity-bundle/bnd-1"]
    assert ask(graph, "bundle-active", now="2026-06-01T00:00:00+00:00", bundle=node)
    assert not ask(graph, "bundle-active", now="2028-01-01T00:00:00+00:00", bundle=node)


# ---------------------------------------------------------------------------
# Trading
# ---------------------------------------------------------------------------


def test_order_adapter_derives_risk_and_validates():
    payload = {
        "order_id": "o1",
        "agent_did": DID,
        "symbol": "BTC/USD",
        "side": "buy",
        "quantity": 1,
        "price": 100,
        "equity": 10000,
        "stop_loss_pct": 3,
    }
    graph = order_to_graph(payload)
    result = validate(graph, "trade-order")
    assert result.conforms, result.messages()
    assert validate(graph, "action-proposal").conforms, validate(graph, "action-proposal").messages()
    risk = list(graph.objects(XBI["order/o1"], XB.riskFraction))
    assert risk and float(risk[0].toPython()) == 0.01
    assert ask(graph, "order-risk-within-limit", order=XBI["order/o1"])


def test_order_over_risk_boundary_rejected():
    payload = {
        "order_id": "o2",
        "agent_did": DID,
        "symbol": "BTC/USD",
        "side": "buy",
        "quantity": 10,
        "price": 100,
        "equity": 10000,
    }
    graph = order_to_graph(payload)
    assert not validate(graph, "trade-order").conforms
    assert not ask(graph, "order-risk-within-limit", order=XBI["order/o2"])


# ---------------------------------------------------------------------------
# Compliance
# ---------------------------------------------------------------------------


def test_compliance_mapping_finding_report():
    control = control_to_graph(
        {"control_id": "HIPAA-164.312(a)(1)", "title": "Access control"},
        framework="hipaa",
        pack="hipaa",
    )
    assert validate(control, "compliance").conforms, validate(control, "compliance").messages()

    mapping = control_mapping_to_graph(
        {"reason_code": "access_control", "mapping_version": "1"},
        control={"control_id": "HIPAA-164.312(a)(1)", "framework": "hipaa"},
        pack="hipaa",
    )
    assert validate(mapping, "compliance").conforms, validate(mapping, "compliance").messages()

    finding = compliance_finding_to_graph(
        {"status": "compliant", "reason_code": "access_control"},
        control=XBI["control/hipaa-164-312-a-1"],
        subject=XBI["agent/a1"],
    )
    # control node needs framework for control-mapped ASK
    finding.add((XBI["control/hipaa-164-312-a-1"], XB.controlFramework, XB.FrameworkHIPAA))
    finding.add((XBI["control/hipaa-164-312-a-1"], XB.controlId, Literal("HIPAA-164.312(a)(1)")))
    fnode = next(finding.subjects(RDF.type, XB.ComplianceFinding))
    assert ask(finding, "control-mapped", finding=fnode)

    report = evidence_report_to_graph(
        {"generated_at": "2026-01-01T00:00:00+00:00"},
        agent=DID,
        framework="hipaa",
    )
    assert validate(report, "compliance").conforms, validate(report, "compliance").messages()


# ---------------------------------------------------------------------------
# Memory adapter + activity shapes
# ---------------------------------------------------------------------------


def test_memory_adapter_validates_record_shape():
    graph = memory_to_graph(
        {
            "id": "m1",
            "memory_type": "semantic",
            "content": "The workstation host is xibalba-workstation.",
            "epistemic_class": "fact",
            "lifecycle_status": "active",
            "visibility_scope": "tenant",
            "bitemporal": {"valid_from": "2026-01-01T00:00:00+00:00"},
        },
        tenant="acme",
        namespace="xibalba.fleet",
    )
    result = validate(graph, "memory-record")
    assert result.conforms, result.messages()
