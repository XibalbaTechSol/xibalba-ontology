"""SPARQL preconditions and fleet parity must behave on real graph shapes."""

from __future__ import annotations

from rdflib import Variable

from xibalba_ontology import load_graph, load_query
from xibalba_ontology.namespaces import XB

from . import fixtures as fx


def _ask(graph, query_name: str, **bindings) -> bool:
    query = load_query(query_name)
    result = graph.query(
        query, initBindings={Variable(k): v for k, v in bindings.items()}
    )
    return bool(result.askAnswer)


def test_agent_registered_true_for_registered_member():
    graph = fx.fleet_graph()
    assert _ask(graph, "agent-registered", agent=__import__("rdflib").URIRef(fx.DID))


def test_agent_registered_false_for_pending_claim():
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, agent_node=agent_node, state=XB.PendingVerification)
    from rdflib import URIRef

    assert not _ask(graph, "agent-registered", agent=URIRef(fx.DID))


def test_agent_owns_namespace_within_tenant():
    from rdflib import Literal, URIRef
    from rdflib.namespace import RDF

    from xibalba_ontology.namespaces import XBI

    graph = fx.fleet_graph()
    namespace = XBI["ns/agent-hermes"]
    graph.add((namespace, RDF.type, XB.MemoryNamespace))
    graph.add((namespace, XB.ownedBy, fx.tenant()))

    assert _ask(graph, "agent-owns-namespace", agent=URIRef(fx.DID), namespace=namespace)

    foreign = XBI["ns/someone-elses"]
    graph.add((foreign, XB.ownedBy, XBI["tenant/other-org"]))
    assert not _ask(graph, "agent-owns-namespace", agent=URIRef(fx.DID), namespace=foreign)


def test_receipt_anchored_requires_real_tx_hash():
    from rdflib import URIRef

    anchored = fx.receipt_graph()
    assert _ask(anchored, "receipt-anchored", receipt=URIRef(str(fx.XBI["receipt/r1"])))

    pending = fx.receipt_graph(state=XB.AnchorStatePending, tx_hash=None)
    assert not _ask(pending, "receipt-anchored", receipt=URIRef(str(fx.XBI["receipt/r1"])))


def test_fleet_parity_empty_when_all_surfaces_agree():
    graph = fx.fleet_graph(surfaces=("shield", "cortex", "console", "oracle"))
    rows = list(graph.query(load_query("fleet-parity")))
    assert rows == []


def test_fleet_parity_reports_divergent_agent():
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, key="1", agent_node=agent_node, surface="shield")
    fx.add_membership(graph, key="2", agent_node=agent_node, surface="cortex")
    fx.add_membership(graph, key="3", agent_node=agent_node, surface="console")

    other = fx.add_agent(graph, did=fx.OTHER_DID, name="agy")
    fx.add_membership(graph, key="4", agent_node=other, surface="shield")
    fx.add_membership(graph, key="5", agent_node=other, surface="cortex")
    fx.add_membership(graph, key="6", agent_node=other, surface="console")
    fx.add_membership(graph, key="7", agent_node=other, surface="oracle")

    rows = list(graph.query(load_query("fleet-parity")))
    assert len(rows) == 1
    row = rows[0]
    assert str(row.did) == fx.DID
    assert int(row.surfaces) == 3
    assert int(row.total) == 4


def test_every_shipped_query_parses():
    from rdflib.plugins.sparql import prepareQuery

    for name in (
        "agent-registered",
        "agent-owns-namespace",
        "action-authorized",
        "zone-permits-action",
        "receipt-anchored",
        "fleet-parity",
        "account-fleet",
        "operator-fleet",
        "agent-erc8004",
    ):
        prepareQuery(load_query(name))


def test_account_fleet_returns_evidence_and_identity_columns():
    graph = fx.fleet_graph()
    rows = list(graph.query(load_query("account-fleet"), initBindings={Variable("tenant"): fx.tenant()}))
    assert len(rows) == 1
    row = rows[0]
    assert str(row.did) == fx.DID
    assert str(row.assertedBy) == "shield-store"
    assert str(row.state).endswith("Registered")


def test_account_fleet_excludes_agent_without_membership_in_tenant():
    graph = fx.new_graph()
    member = fx.add_agent(graph, name="member")
    fx.add_membership(graph, key="m1", agent_node=member)
    fx.add_agent(graph, did=fx.OTHER_DID, name="someone-elses")

    rows = list(graph.query(load_query("account-fleet"), initBindings={Variable("tenant"): fx.tenant()}))
    assert [str(r.did) for r in rows] == [fx.DID]


def test_operator_fleet_separates_control_from_membership():
    from rdflib import URIRef
    from rdflib.namespace import RDF

    from xibalba_ontology.namespaces import XBI

    graph = fx.new_graph()
    principal = XBI["principal/jacob"]
    graph.add((principal, RDF.type, XB.Principal))
    controlled = fx.add_agent(graph, did=fx.SUBJECT_DID, name="xibalba.agy")
    graph.add((controlled, XB.controlledBy, principal))
    fx.add_membership(graph, key="m1", agent_node=controlled, asserted_by="local-control-plane")
    # Serves the same tenant but is not controlled by this operator.
    shared = fx.add_agent(graph, did=fx.OTHER_DID, name="shield.cloud.v2")
    fx.add_membership(graph, key="m2", agent_node=shared, asserted_by="shield-store")

    rows = list(graph.query(load_query("operator-fleet"), initBindings={Variable("principal"): principal}))
    assert len(rows) == 1
    assert str(rows[0].did) == fx.SUBJECT_DID
    assert str(rows[0].assertedBy) == "local-control-plane"

    account_rows = list(graph.query(load_query("account-fleet"), initBindings={Variable("tenant"): fx.tenant()}))
    assert {str(r.did) for r in account_rows} == {fx.SUBJECT_DID, fx.OTHER_DID}


def test_agent_erc8004_returns_credentials_for_subject():
    graph = fx.new_graph()
    agent = fx.add_agent(graph)
    fx.add_erc8004(graph, agent_node=agent)

    rows = list(graph.query(load_query("agent-erc8004"), initBindings={Variable("subject"): agent}))
    assert len(rows) == 1
    assert int(rows[0].tokenId) == 10774
    assert str(rows[0].state).endswith("BindingVerified")


def test_agent_erc8004_empty_without_binding():
    graph = fx.new_graph()
    agent = fx.add_agent(graph)
    assert list(graph.query(load_query("agent-erc8004"), initBindings={Variable("subject"): agent})) == []


def _authorized_graph(*, granted=XB.Execute, proposed=XB.Execute, **grant_kwargs):
    from xibalba_ontology.namespaces import XBI

    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_membership(graph, agent_node=agent_node)
    fx.add_authority(graph, agent_node=agent_node, action_class=granted, **grant_kwargs)
    proposal_graph, proposal = fx.proposal_graph(action_class=proposed, agent_node=agent_node)
    for triple in proposal_graph:
        graph.add(triple)
    return graph, proposal, agent_node


def test_action_authorized_true_for_covering_grant():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph()
    assert ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_false_when_grant_rank_too_low():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph(granted=XB.Draft, proposed=XB.Execute)
    assert not ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_false_when_expired():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph(valid_until=fx.GRANT_FROM)
    assert not ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_false_when_revoked():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph(revoked_at=fx.NOW)
    assert not ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_true_when_revocation_is_future():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph(revoked_at=fx.GRANT_UNTIL)
    assert ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_false_when_not_yet_valid():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph(valid_from=fx.GRANT_UNTIL)
    assert not ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_false_across_tenants():
    from xibalba_ontology import ask
    from xibalba_ontology.namespaces import XBI

    graph, proposal, _ = _authorized_graph(tenant_node=XBI["tenant/other-org"])
    assert not ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def test_action_authorized_escalate_exempt_from_rank():
    from xibalba_ontology import ask

    graph, proposal, _ = _authorized_graph(granted=XB.Read, proposed=XB.Escalate)
    assert ask(graph, "action-authorized", now=fx.NOW, proposal=proposal)


def _zoned_graph(*, zone, proposed):
    graph = fx.new_graph()
    agent_node = fx.add_agent(graph)
    fx.add_control_zone(graph, agent_node=agent_node, zone=zone)
    proposal_graph, proposal = fx.proposal_graph(action_class=proposed, agent_node=agent_node)
    for triple in proposal_graph:
        graph.add(triple)
    return graph, proposal


def test_zone_permits_action_by_ceiling():
    from xibalba_ontology import ask

    graph, proposal = _zoned_graph(zone=XB.GreenZone, proposed=XB.Execute)
    assert ask(graph, "zone-permits-action", proposal=proposal)

    graph, proposal = _zoned_graph(zone=XB.YellowZone, proposed=XB.Execute)
    assert not ask(graph, "zone-permits-action", proposal=proposal)

    graph, proposal = _zoned_graph(zone=XB.YellowZone, proposed=XB.Draft)
    assert ask(graph, "zone-permits-action", proposal=proposal)

    graph, proposal = _zoned_graph(zone=XB.RedZone, proposed=XB.Read)
    assert ask(graph, "zone-permits-action", proposal=proposal)


def test_zone_permits_escalate_in_red_zone():
    from xibalba_ontology import ask

    graph, proposal = _zoned_graph(zone=XB.RedZone, proposed=XB.Escalate)
    assert ask(graph, "zone-permits-action", proposal=proposal)


def test_zone_permits_action_false_without_zone():
    from xibalba_ontology import ask

    graph, proposal = fx.proposal_graph()
    assert not ask(graph, "zone-permits-action", proposal=proposal)


def test_context_document_is_json():
    import json

    from xibalba_ontology import jsonld_context

    document = json.loads(jsonld_context())
    assert "@context" in document
