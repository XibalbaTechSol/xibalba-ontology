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

    pending = fx.receipt_graph(state=XB.Pending, tx_hash=None)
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

    for name in ("agent-registered", "agent-owns-namespace", "receipt-anchored", "fleet-parity"):
        prepareQuery(load_query(name))


def test_context_document_is_json():
    import json

    from xibalba_ontology import jsonld_context

    document = json.loads(jsonld_context())
    assert "@context" in document
