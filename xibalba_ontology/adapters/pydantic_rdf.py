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

#: Canonical evidence source for each UI surface. Kept beside the adapter so a
#: new surface cannot silently project memberships with no provenance.
_SURFACE_EVIDENCE = {
    "shield": "shield-store",
    "cortex": "cortex-roster",
    "console": "userapi-ownership",
    "oracle": "oracle-directory",
    "local": "local-control-plane",
}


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
    """Coerce an ISO string / datetime / epoch into an xsd:dateTime literal."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = float(value) / 1000.0 if float(value) > 1e11 else float(value)
        parsed = datetime.fromtimestamp(seconds, tz=timezone.utc)
    elif isinstance(value, datetime):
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


def _host_node(graph: Graph, host: Any) -> URIRef:
    """Resolve a host label/IRI to a typed ``xb:Host`` node on the graph."""
    if isinstance(host, URIRef):
        graph.add((host, RDF.type, XB.Host))
        return host
    text = str(host).strip()
    if text.startswith(("http://", "https://")):
        node = URIRef(text)
        graph.add((node, RDF.type, XB.Host))
        return node
    node = XBI[f"host/{text.replace(' ', '-').lower()}"]
    graph.add((node, RDF.type, XB.Host))
    graph.add((node, XB.hostName, Literal(text)))
    return node


_DEPLOYMENT_SCOPES: dict[str, URIRef] = {
    "dedicatedlocal": XB.DedicatedLocal,
    "dedicated": XB.DedicatedLocal,
    "local": XB.DedicatedLocal,
    "sharedcloud": XB.SharedCloud,
    "shared": XB.SharedCloud,
    "cloud": XB.SharedCloud,
}


def _deployment_scope_uri(value: Any) -> URIRef:
    """Map a deployment-scope label onto its ``xb:`` individual.

    Unknown labels raise rather than default: silently treating an unreviewed
    placement as shared (or dedicated) is how a per-device enforcer ends up
    displayed -- or worse, enrolled -- as the fleet-wide one.
    """
    if isinstance(value, URIRef):
        return value
    text = str(value).strip()
    if text.startswith(("http://", "https://")):
        return URIRef(text)
    key = text.rsplit("#", 1)[-1].rsplit(":", 1)[-1].strip().lower()
    key = key.replace("_", "").replace("-", "").replace(" ", "")
    if key in _DEPLOYMENT_SCOPES:
        return _DEPLOYMENT_SCOPES[key]
    raise ValueError(
        f"unknown deployment scope {value!r}; expected one of: {', '.join(sorted(_DEPLOYMENT_SCOPES))}"
    )


def _did_class_uri(did: Any) -> URIRef:
    """Canonical DidClass individual for a DID string (v0.8)."""
    text = str(did).strip()
    if text.startswith("did:integrity:agent:"):
        return XB.DidClassSubject
    return XB.DidClassKey


def did_class_for_did(did: Any) -> URIRef:
    """Public alias: the xb:DidClass individual for ``did``."""
    return _did_class_uri(did)


def _slug(value: Any) -> str:
    return str(value).strip().replace(" ", "-").lower()


def _identity_node(graph: Graph, agent_node: URIRef, did: Any) -> URIRef:
    """Emit the credential node for an agent and link it active.

    The agent node IS the subject (xb:Agent ⊑ xb:Subject): the credential's
    hasSubject is the agent itself, never a separate subject node.
    """
    tail = str(did).rsplit(":", 1)[-1][:24] or _slug(agent_node.rsplit("/", 1)[-1])
    node = XBI[f"identity/{tail}"]
    graph.add((node, RDF.type, XB.Identity))
    graph.add((node, XB.hasSubject, agent_node))
    graph.add((node, XB.identityDid, Literal(str(did), datatype=XSD.string)))
    graph.add((node, XB.didClass, _did_class_uri(did)))
    graph.add((agent_node, XB.hasIdentity, node))
    graph.add((agent_node, XB.activeIdentity, node))
    return node


_HARNESS_INDIVIDUALS = {
    "antigravity": XB.AntigravityHarness,
    "claudecode": XB.ClaudeCodeHarness,
    "codex": XB.CodexHarness,
    "hermes": XB.HermesHarness,
    "daemon": XB.DaemonHarness,
    "custom": XB.CustomHarness,
}

_ROLE_INDIVIDUALS = {
    "orchestrator": XB.OrchestratorRole,
    "engineeringharness": XB.EngineeringHarnessRole,
    "endpointenforcer": XB.EndpointEnforcerRole,
    "cloudreasoner": XB.CloudReasonerRole,
    "domainagent": XB.DomainAgentRole,
    "quantagent": XB.QuantAgentRole,
}


def _vocab_uri(value: Any, known: dict[str, URIRef], *, kind: str) -> URIRef:
    if isinstance(value, URIRef):
        return value
    text = str(value).strip()
    if text.startswith(("http://", "https://")):
        return URIRef(text)
    key = text.rsplit("#", 1)[-1].rsplit(":", 1)[-1].lower()
    key = key.replace("_", "").replace("-", "").replace(" ", "")
    if key in known:
        return known[key]
    node = XBI[f"{kind}/{_slug(text)}"]
    return node


def _add_instance(graph: Graph, agent_node: URIRef, payload: Any) -> URIRef | None:
    """Emit an xb:AgentInstance when placement fields are present.

    Placement (host, scope, start/end) is a fact about the running instance,
    not the durable agent: v0.8 never puts runsOn on the agent node.
    """
    host = _get(payload, "runs_on", "runsOn", "host", "host_name", "hostName", "device_id")
    instance_id = _get(payload, "instance_id", "instanceId")
    started = _dt(_get(payload, "instance_started_at", "started_at", "startedAt"))
    if not (host or instance_id or started):
        return None
    tail = str(agent_node).rsplit("/", 1)[-1].rsplit(":", 1)[-1][:24]
    suffix = _slug(instance_id or _get(payload, "host_name", "hostName", "host", default="instance"))
    node = XBI[f"instance/{tail}-{suffix}"]
    graph.add((node, RDF.type, XB.AgentInstance))
    graph.add((node, XB.instanceOf, agent_node))
    if host:
        graph.add((node, XB.runsOn, _host_node(graph, host)))
    scope = _get(payload, "deployment_scope", "deploymentScope", "instance_deployment_scope")
    if scope:
        graph.add((node, XB.deploymentScope, _deployment_scope_uri(scope)))
    if started is not None:
        graph.add((node, XB.startedAt, started))
    ended = _dt(_get(payload, "instance_ended_at", "ended_at", "endedAt"))
    if ended is not None:
        graph.add((node, XB.endedAt, ended))
    return node


def _add_agent(graph: Graph, agent: Any, tenant: Any = None) -> URIRef:
    """Project an agent payload (v0.8 canonical terms).

    Emits xb:currentDid + an xb:Identity credential linked via
    activeIdentity/hasIdentity, optional harness/role/synthetic/agentClass/
    handle, controlledBy/actsFor when a principal is named, and an
    xb:AgentInstance when placement fields are present. ``tenant`` is
    accepted for call-site compatibility but emits NO agent->tenant edge:
    tenancy is FleetMembership (see membership_to_graph).
    """
    node = agent_uri(agent)
    graph.add((node, RDF.type, XB.Agent))
    graph.add((node, RDF.type, XB.Subject))

    did = _get(agent, "did", "agent_did", "current_did", "currentDid")
    if did:
        graph.add((node, XB.currentDid, Literal(str(did), datatype=XSD.string)))
        graph.add((node, XB.didClass, _did_class_uri(did)))
        _identity_node(graph, node, did)
        key_alg = _get(agent, "key_algorithm", "keyAlgorithm")
        if key_alg:
            ident = [o for o in graph.objects(node, XB.activeIdentity)][0]
            graph.add((ident, XB.keyAlgorithm, Literal(str(key_alg))))

    name = _get(agent, "display_name", "displayName", "name")
    if name:
        graph.add((node, XB.displayName, Literal(str(name))))

    handle = _get(agent, "handle", "xns_handle")
    if handle:
        graph.add((node, XB.handle, Literal(str(handle))))

    harness = _get(agent, "harness")
    if harness:
        hnode = _vocab_uri(harness, _HARNESS_INDIVIDUALS, kind="harness")
        if hnode not in _HARNESS_INDIVIDUALS.values():
            graph.add((hnode, RDF.type, XB.Harness))
        graph.add((node, XB.harness, hnode))

    role = _get(agent, "agent_role", "agentRole", "role")
    if role:
        rnode = _vocab_uri(role, _ROLE_INDIVIDUALS, kind="role")
        if rnode not in _ROLE_INDIVIDUALS.values():
            graph.add((rnode, RDF.type, XB.AgentRole))
        graph.add((node, XB.agentRole, rnode))

    agent_class = _get(agent, "agent_class", "agentClass")
    if agent_class:
        graph.add((node, XB.agentClass, Literal(str(agent_class))))

    synthetic = _get(agent, "synthetic")
    if synthetic is not None:
        truthy = synthetic if isinstance(synthetic, bool) else str(synthetic).strip().lower() in {"true", "1", "yes"}
        graph.add((node, XB.synthetic, Literal(truthy, datatype=XSD.boolean)))

    principal = _get(agent, "controlled_by", "controlledBy", "principal", "owner", "operator")
    if principal is not None:
        graph.add((node, XB.controlledBy, _principal_node(graph, principal)))
    acts_for = _get(agent, "acts_for", "actsFor")
    if acts_for is not None:
        graph.add((node, XB.actsFor, _principal_node(graph, acts_for)))

    instance_payload = _get(agent, "instance")
    if isinstance(instance_payload, Mapping) or hasattr(instance_payload, "model_dump") or hasattr(instance_payload, "dict"):
        instance = _add_instance(graph, node, instance_payload)
    else:
        instance = _add_instance(graph, node, agent)

    scope = _get(agent, "deployment_scope", "deploymentScope")
    if scope and instance is None:
        # No instance node was built from placement fields; the scope on the
        # durable agent is still expressible (Agent is in the domain union).
        graph.add((node, XB.deploymentScope, _deployment_scope_uri(scope)))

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
    asserted_by: str | None = None,
) -> Graph:
    """Project a fleet listing from one surface into ``xb:FleetMembership`` nodes.

    Run this per surface, then load all surfaces into one graph: duplicates and
    missing agents become visible as SHACL violations instead of UI disagreement.
    ``asserted_by`` names the evidence source; it defaults to the canonical
    source for the surface, because a membership without a source is
    indistinguishable from a hardcoded roster row.
    """
    graph = Graph()
    bind_all(graph)
    tenant_node = tenant_uri(tenant)
    evidence = asserted_by or _SURFACE_EVIDENCE.get(surface, surface)

    for index, agent in enumerate(agents):
        agent_node = _add_agent(graph, agent, tenant)
        tail = str(agent_node).rsplit("/", 1)[-1].rsplit(":", 1)[-1][:24]
        membership = XBI[f"membership/{surface}/{index}-{tail}"]
        graph.add((membership, RDF.type, XB.FleetMembership))
        graph.add((membership, XB.memberAgent, agent_node))
        graph.add((membership, XB.memberOf, tenant_node))
        graph.add((membership, XB.observedOn, Literal(surface)))
        graph.add((membership, XB.assertedBy, Literal(evidence)))

        raw_state = _get(agent, "registration_state", "registrationState", "state", default=state)
        state_node = {
            "registered": XB.RegistrationStateRegistered,
            "registrationstateregistered": XB.RegistrationStateRegistered,
            "pending": XB.RegistrationStatePendingVerification,
            "pending_verification": XB.RegistrationStatePendingVerification,
            "registrationstatependingverification": XB.RegistrationStatePendingVerification,
            "expired": XB.RegistrationStateExpired,
            "registrationstateexpired": XB.RegistrationStateExpired,
        }.get(
            str(raw_state or "registered").lower().replace(" ", "_").replace("-", ""),
            XB.RegistrationStateRegistered,
        )
        graph.add((membership, XB.registrationState, state_node))

        enrolled = _dt(_get(agent, "enrolled_at", "enrolledAt", "created_at", "createdAt"))
        if enrolled is not None:
            graph.add((membership, XB.enrolledAt, enrolled))

        seen = _dt(_get(agent, "last_seen_at", "lastSeenAt", "updated_at", "updatedAt"))
        if seen is not None:
            graph.add((membership, XB.lastSeenAt, seen))

        liveness = _get(agent, "liveness_state", "livenessState", "liveness")
        if liveness is not None:
            lmap = {
                "active": XB.LivenessActive,
                "idle": XB.LivenessIdle,
                "enforcing": XB.LivenessEnforcing,
                "quarantined": XB.LivenessQuarantined,
                "unknown": XB.LivenessUnknown,
            }
            lnode = lmap.get(str(liveness).lower().replace("_", "").replace("-", ""))
            if lnode is not None:
                graph.add((membership, XB.livenessState, lnode))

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
    state_node = {
        "anchored": XB.AnchorStateAnchored,
        "anchorstateanchored": XB.AnchorStateAnchored,
        "pending": XB.AnchorStatePending,
        "anchorstatepending": XB.AnchorStatePending,
        "failed": XB.AnchorStateFailed,
        "anchorstatefailed": XB.AnchorStateFailed,
    }.get(state.replace("_", "").replace("-", ""), XB.AnchorStatePending)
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


_ACTION_CLASSES: dict[str, URIRef] = {
    "read": XB.Read,
    "draft": XB.Draft,
    "execute": XB.Execute,
    "escalate": XB.Escalate,
}


def _action_class_uri(value: Any) -> URIRef:
    """Map a string / URIRef action class onto its xb: individual.

    An unknown class raises rather than defaulting: silently treating an
    unreviewed label as a lower class is how a write becomes a "read".
    Defaulting goes the other way in the middleware (unknown -> execute);
    raising here forces the caller to fix the label before projection.
    """
    if isinstance(value, URIRef):
        return value
    text = str(value).strip()
    tail = text.rsplit("#", 1)[-1].rsplit(":", 1)[-1].strip()
    key = tail.lower().replace("_", "").replace("-", "")
    for suffix, node in _ACTION_CLASSES.items():
        if key == suffix:
            return node
    raise ValueError(
        f"unknown action class {value!r}; expected one of: {', '.join(sorted(_ACTION_CLASSES))}"
    )


def _entity_uri(value: Any, *, kind: str) -> URIRef:
    if isinstance(value, URIRef):
        return value
    text = str(value).strip()
    if text.startswith(("http://", "https://", "did:")):
        return URIRef(text)
    return XBI[f"{kind}/{text.replace(' ', '-').lower()}"]


def _principal_node(graph: Graph, value: Any, *, tenant: Any = None) -> URIRef:
    """Resolve a principal (agent mapping, DID, IRI, or name) to a node.

    v0.8: DIDs become currentDid + credential (no xb:did, no tenant edge;
    ``tenant`` is accepted for call-site compatibility and ignored).
    """
    if isinstance(value, URIRef):
        return value
    if isinstance(value, Mapping) or hasattr(value, "model_dump") or hasattr(value, "dict"):
        return _add_agent(graph, value, tenant)
    text = str(value).strip()
    if text.startswith(("http://", "https://")):
        return URIRef(text)
    if text.startswith("did:"):
        node = URIRef(text)
        graph.add((node, RDF.type, XB.Agent))
        graph.add((node, XB.currentDid, Literal(text, datatype=XSD.string)))
        graph.add((node, XB.didClass, _did_class_uri(text)))
        _identity_node(graph, node, text)
        return node
    node = XBI[f"agent/{text.replace(' ', '-').lower()}"]
    graph.add((node, RDF.type, XB.Agent))
    graph.add((node, XB.displayName, Literal(text)))
    return node


def _agent_payload_for(payload: Any, explicit: Any = None) -> Any:
    if explicit is not None:
        return explicit
    nested = _get(payload, "agent", "proposed_by_agent", "proposer")
    if nested is not None:
        return nested
    return payload


def proposal_uri(proposal: Any) -> URIRef:
    """Stable IRI for a proposal: explicit URI, else ``proposal/<id>``."""
    uri = _get(proposal, "proposal_uri", "uri", "url")
    if uri:
        return _entity_uri(uri, kind="proposal")
    pid = _get(proposal, "proposal_id", "proposalId", "id")
    if pid:
        return _entity_uri(pid, kind="proposal")
    return XBI[f"proposal/{id(proposal)}"]


def authority_uri(grant: Any) -> URIRef:
    """Stable IRI for an authority grant: explicit URI, else ``authority-grant/<id>``."""
    uri = _get(grant, "grant_uri", "authority_uri", "uri", "url")
    if uri:
        return _entity_uri(uri, kind="authority-grant")
    gid = _get(grant, "grant_id", "authority_grant_id", "id")
    if gid:
        return _entity_uri(gid, kind="authority-grant")
    return XBI[f"authority-grant/{id(grant)}"]


def proposal_to_graph(proposal: Any, *, agent: Any = None, tenant: Any = None) -> Graph:
    """Project a pre-execution action proposal (PreToolUse payload) into triples.

    The proposal is a claim, not an authorization: this adapter only puts the
    claim in the graph so the shape gate and the ASK preconditions can judge
    it. ``agent`` overrides the proposing agent when the payload carries one
    nested or alongside a bare DID.
    """
    graph = Graph()
    bind_all(graph)

    node = proposal_uri(proposal)
    graph.add((node, RDF.type, XB.ActionProposal))

    agent_value = _agent_payload_for(proposal, agent)
    agent_node = _principal_node(graph, agent_value, tenant=tenant)
    graph.add((node, XB.proposedBy, agent_node))

    raw_class = _get(
        proposal,
        "action_class", "proposal_action_class", "actionClass", "class",
    )
    if raw_class is not None:
        graph.add((node, XB.proposalActionClass, _action_class_uri(raw_class)))

    target = _get(proposal, "target", "target_entity", "targetEntity", "target_uri")
    if target is not None:
        graph.add((node, XB.targetEntity, _entity_uri(target, kind="target")))

    intent_hash = _get(proposal, "intent_hash", "intentHash", "intended_state_hash")
    if intent_hash:
        graph.add((node, XB.intentHash, Literal(str(intent_hash))))

    signature = _get(proposal, "signature")
    if signature:
        graph.add((node, XB.signature, Literal(str(signature))))

    stamp = _dt(
        _get(proposal, "generated_at", "generatedAt", "proposed_at", "created_at", "timestamp")
        or datetime.now(timezone.utc)
    )
    if stamp is not None:
        graph.add((node, PROV.generatedAtTime, stamp))

    flag = _get(proposal, "requires_human_approval", "requiresHumanApproval")
    if flag is None and raw_class is not None:
        try:
            flag = _action_class_uri(raw_class) == XB.Escalate
        except ValueError:
            flag = None
    if flag is not None:
        truthy = flag if isinstance(flag, bool) else str(flag).strip().lower() in {"true", "1", "yes"}
        graph.add((node, XB.requiresHumanApproval, Literal(truthy, datatype=XSD.boolean)))

    pack = _get(proposal, "policy_pack", "policyPack", "pack")
    if pack:
        pack_node = URIRef(str(pack)) if str(pack).startswith("http") else XBI[f"pack/{pack}"]
        graph.add((pack_node, RDF.type, XB.PolicyPack))
        graph.add((node, XB.governedBy, pack_node))

    return graph


def authority_to_graph(grant: Any, *, tenant: Any = None) -> Graph:
    """Project a delegated-authority grant into triples.

    ``grants_action_class`` accepts one value or an iterable. Revocation is
    projected as ``xb:revokedAt`` -- a timestamp, never an omission -- so a
    revoked grant stays in the graph as evidence it once existed.
    """
    graph = Graph()
    bind_all(graph)

    node = authority_uri(grant)
    graph.add((node, RDF.type, XB.AuthorityGrant))

    tenant_ref = tenant or _get(grant, "grant_tenant", "tenant_id", "tenantId", "tenant", "scope_tenant")
    tenant_node = tenant_uri(tenant_ref) if tenant_ref else None
    if tenant_node is not None:
        graph.add((tenant_node, RDF.type, XB.Tenant))
        graph.add((node, XB.grantTenant, tenant_node))

    granter = _get(grant, "granted_by", "grantedBy", "grantor", "principal", "issuer")
    if granter is not None:
        graph.add((node, XB.grantedBy, _principal_node(graph, granter, tenant=tenant_ref)))

    grantee = _get(grant, "granted_to", "grantedTo", "grantee", "agent", "agent_did")
    if grantee is not None:
        graph.add((node, XB.grantedTo, _principal_node(graph, grantee, tenant=tenant_ref)))

    classes = _get(
        grant,
        "grants_action_class", "granted_action_class", "granted_action_classes",
        "action_class", "action_classes", "classes", "permissions",
    )
    if classes is not None:
        values = classes if isinstance(classes, (list, tuple, set)) else [classes]
        for value in values:
            graph.add((node, XB.grantsActionClass, _action_class_uri(value)))

    start = _dt(_get(grant, "valid_from", "validFrom", "starts_at", "not_before"))
    if start is not None:
        graph.add((node, XB.validFrom, start))

    until = _dt(_get(grant, "valid_until", "validUntil", "expires_at", "expiry", "not_after"))
    if until is not None:
        graph.add((node, XB.validUntil, until))

    revoked = _dt(_get(grant, "revoked_at", "revokedAt", "revoked"))
    if revoked is not None:
        graph.add((node, XB.revokedAt, revoked))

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
    "authority_to_graph",
    "authority_uri",
    "contact_to_graph",
    "membership_to_graph",
    "parse_jsonld",
    "proposal_to_graph",
    "proposal_uri",
    "receipt_to_graph",
    "span_to_graph",
    "tenant_uri",
    "to_jsonld",
]
