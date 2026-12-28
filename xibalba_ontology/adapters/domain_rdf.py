"""Domain adapters (v0.8): identity, memory, clinical, immunity, trading,
compliance and telemetry payloads -> xb: triples.

These replace the per-consumer graph builders that grew up next to their
models (erc8004_binding_graph in integrity-sdk / super-cortex / pca-os,
encounter_graph in pca-os clinical-core, antibody record triples in
xibalba-shield). Consumers keep their models and validate wrappers; the
projection itself lives here, once.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from ..namespaces import PROV, XBI, XB, bind_all
from .pydantic_rdf import (
    _action_class_uri,
    _add_agent,
    _add_instance,
    _dt,
    _entity_uri,
    _get,
    _host_node,
    _identity_node,
    _principal_node,
    _slug,
    _unwrap,
    _vocab_uri,
    tenant_uri,
)


def _sha256(payload: Any) -> str:
    text = payload if isinstance(payload, str) else json.dumps(
        _unwrap(payload), sort_keys=True, default=str
    )
    return hashlib.sha256(text.encode()).hexdigest()


def _node(graph: Graph, payload: Any, kind: str, *id_fields: str) -> URIRef:
    uri = _get(payload, "uri", "url", f"{kind}_uri")
    if uri:
        return _entity_uri(uri, kind=kind)
    ident = _get(payload, *id_fields, "id") if id_fields else _get(payload, "id")
    if ident:
        return _entity_uri(ident, kind=kind)
    return XBI[f"{kind}/{id(payload)}"]


def _dec(value: Any) -> Literal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Literal(Decimal(str(value)), datatype=XSD.decimal)
    except Exception:
        return None


def _str(graph: Graph, node: URIRef, prop: URIRef, payload: Any, *fields: str) -> None:
    value = _get(payload, *fields)
    if value is not None:
        graph.add((node, prop, Literal(str(value))))


def _dt_prop(graph: Graph, node: URIRef, prop: URIRef, payload: Any, *fields: str) -> None:
    value = _dt(_get(payload, *fields))
    if value is not None:
        graph.add((node, prop, value))


def _date_prop(graph: Graph, node: URIRef, prop: URIRef, payload: Any, *fields: str) -> None:
    value = _get(payload, *fields)
    if value is None:
        return
    text = str(value).strip()[:10]
    graph.add((node, prop, Literal(text, datatype=XSD.date)))


def _bool_prop(graph: Graph, node: URIRef, prop: URIRef, payload: Any, *fields: str) -> None:
    value = _get(payload, *fields)
    if value is None:
        return
    truthy = value if isinstance(value, bool) else str(value).strip().lower() in {"true", "1", "yes"}
    graph.add((node, prop, Literal(truthy, datatype=XSD.boolean)))


def _type_node(graph: Graph, value: Any, cls: URIRef, *, kind: str) -> URIRef:
    if isinstance(value, URIRef):
        graph.add((value, RDF.type, cls))
        return value
    if isinstance(value, Mapping) or hasattr(value, "model_dump") or hasattr(value, "dict"):
        node = XBI[f"{kind}/{_get(value, 'id', default='node')}"]
        graph.add((node, RDF.type, cls))
        name = _get(value, "name", "display_name", "displayName", "label")
        if name:
            graph.add((node, RDFS.label, Literal(str(name))))
        return node
    text = str(value).strip()
    if text.startswith(("http://", "https://", "did:")):
        node = URIRef(text)
    else:
        node = XBI[f"{kind}/{_slug(text)}"]
    graph.add((node, RDF.type, cls))
    if not text.startswith(("http://", "https://", "did:")):
        graph.add((node, RDFS.label, Literal(text)))
    return node


# ---------------------------------------------------------------------------
# Tenant / host / identity / ERC-8004 / account
# ---------------------------------------------------------------------------


def tenant_to_graph(tenant: Any, *, label: str | None = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = tenant_uri(tenant)
    graph.add((node, RDF.type, XB.Tenant))
    text = label or (str(tenant).rsplit("/", 1)[-1] if not str(tenant).startswith("http") else None)
    if text:
        graph.add((node, RDFS.label, Literal(text)))
    return graph


def host_to_graph(host: Any, *, name: str | None = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _host_node(graph, name or host)
    return graph


def identity_to_graph(payload: Any, *, subject: Any = None) -> Graph:
    """Project one credential (xb:Identity) bound to its subject."""
    graph = Graph()
    bind_all(graph)
    subj = _principal_node(graph, subject) if subject is not None else None
    if subj is None:
        raw = _get(payload, "subject", "has_subject", "subject_did")
        if raw is not None:
            subj = _principal_node(graph, raw)
    node = _node(graph, payload, "identity", "identity_id", "identityId")
    graph.add((node, RDF.type, XB.Identity))
    if subj is not None:
        graph.add((node, XB.hasSubject, subj))
    did = _get(payload, "identity_did", "identityDid", "did")
    if did:
        from .pydantic_rdf import _did_class_uri

        graph.add((node, XB.identityDid, Literal(str(did), datatype=XSD.string)))
        cls = _get(payload, "did_class", "didClass")
        if isinstance(cls, URIRef):
            graph.add((node, XB.didClass, cls))
        else:
            # Canonical class derives from the DID form; a producer label
            # ("subject"/"key") never overrides it.
            graph.add((node, XB.didClass, _did_class_uri(did)))
    _str(graph, node, XB.keyAlgorithm, payload, "key_algorithm", "keyAlgorithm")
    _str(graph, node, XB.publicKeyFingerprint, payload, "public_key_fingerprint", "publicKeyFingerprint")
    _dt_prop(graph, node, XB.validUntil, payload, "valid_until", "validUntil", "expires_at")
    _dt_prop(graph, node, XB.revokedAt, payload, "revoked_at", "revokedAt")
    return graph


_BINDING_STATES = {
    "verified": XB.BindingVerified,
    "bindingverified": XB.BindingVerified,
    "pending": XB.BindingPending,
    "bindingpending": XB.BindingPending,
    "revoked": XB.BindingRevoked,
    "bindingrevoked": XB.BindingRevoked,
}


def erc8004_to_graph(payload: Any, *, subject: Any = None, subject_did: Any = None) -> Graph:
    """Project an ERC-8004 passport credential (replaces per-repo builders)."""
    graph = Graph()
    bind_all(graph)
    subj_value = subject if subject is not None else (subject_did or _get(payload, "subject", "subject_did", "has_subject"))
    subj = _principal_node(graph, subj_value) if subj_value is not None else None

    token = _get(payload, "erc8004_token_id", "erc8004TokenId", "token_id", "tokenId")
    node = _node(graph, payload, "erc8004", "binding_id")
    if token is not None and not _get(payload, "uri", "url"):
        node = XBI[f"erc8004/{token}"]
    graph.add((node, RDF.type, XB.Erc8004Identity))
    if subj is not None:
        graph.add((node, XB.hasSubject, subj))
        graph.add((node, RDF.type, XB.Identity))
        if not isinstance(subj_value, Mapping):
            graph.add((subj, RDF.type, XB.Subject))
    _str(graph, node, XB.erc8004Registry, payload, "erc8004_registry", "erc8004Registry", "registry")
    chain = _get(payload, "chain_id", "chainId", "chain")
    if chain is not None:
        graph.add((node, XB.chainId, Literal(int(chain), datatype=XSD.nonNegativeInteger)))
    if token is not None:
        graph.add((node, XB.erc8004TokenId, Literal(int(token), datatype=XSD.nonNegativeInteger)))
    _str(graph, node, XB.registrationUri, payload, "registration_uri", "registrationUri")
    _str(graph, node, XB.registrationSha256, payload, "registration_sha256", "registrationSha256")
    _str(graph, node, XB.nftOwner, payload, "nft_owner", "nftOwner", "owner")
    _str(graph, node, XB.agentWallet, payload, "agent_wallet", "agentWallet", "wallet")
    state_raw = str(_get(payload, "binding_state", "bindingState", "state", default="pending")).lower()
    state_node = _BINDING_STATES.get(state_raw.replace("_", "").replace("-", ""), XB.BindingPending)
    graph.add((node, XB.bindingState, state_node))
    _dt_prop(graph, node, XB.verifiedAt, payload, "verified_at", "verifiedAt")
    return graph


def account_to_graph(payload: Any, *, principal: Any = None) -> Graph:
    """Project an xb:Account (+ optional AccountMembership entries)."""
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "account", "account_id", "accountId")
    graph.add((node, RDF.type, XB.Account))
    princ = principal if principal is not None else _get(payload, "principal", "represents")
    if princ is not None:
        pnode = _principal_node(graph, princ)
        graph.add((pnode, RDF.type, XB.Principal))
        graph.add((node, XB.represents, pnode))
    for entry in _get(payload, "memberships", default=[]) or []:
        m = XBI[f"account-membership/{_slug(_get(entry, 'tenant', 'tenant_id', default='t'))}"]
        graph.add((m, RDF.type, XB.AccountMembership))
        graph.add((m, XB.membershipAccount, node))
        tnode = tenant_uri(_get(entry, "tenant", "tenant_id", "tenantId"))
        graph.add((tnode, RDF.type, XB.Tenant))
        graph.add((m, XB.membershipTenant, tnode))
        role = _get(entry, "role", "membership_role")
        if role:
            rnode = _type_node(graph, role, XB.OperatorRole, kind="role")
            graph.add((m, XB.membershipRole, rnode))
    return graph


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------

_MEMORY_TYPES = {
    "semantic": XB.SemanticMemory,
    "episodic": XB.EpisodicMemory,
    "procedural": XB.ProceduralMemory,
    "taxonomic": XB.TaxonomicMemory,
    "thought": XB.Thought,
}

_EPISTEMIC = {
    "fact": XB.EpistemicFact,
    "inference": XB.EpistemicInference,
    "assumption": XB.EpistemicAssumption,
    "belief": XB.EpistemicBelief,
    "preference": XB.EpistemicBelief,
    "goal": XB.EpistemicGoal,
    "observation": XB.EpistemicObservation,
    "event": XB.EpistemicObservation,
    "rule": XB.EpistemicRule,
    "decision": XB.EpistemicDecision,
}

_LIFECYCLE = {
    "active": XB.LifecycleActive,
    "superseded": XB.LifecycleSuperseded,
    "contradicted": XB.LifecycleContradicted,
    "quarantined": XB.LifecycleQuarantined,
    "forgotten": XB.LifecycleForgotten,
}

_VISIBILITY = {
    "private": XB.VisibilityPrivate,
    "namespace": XB.VisibilityNamespace,
    "tenant": XB.VisibilityTenant,
    "shared": XB.VisibilityShared,
    "public": XB.VisibilityPublic,
}


def _axis(raw: Any, mapping: dict, default: URIRef) -> URIRef:
    if isinstance(raw, URIRef):
        return raw
    return mapping.get(str(raw or "").strip().lower().replace("-", "_"), default)


def memory_to_graph(
    payload: Any,
    *,
    tenant: Any = None,
    namespace: Any = None,
    owner: Any = None,
) -> Graph:
    """Project a durable memory record with the five axes (v0.8)."""
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "memory", "memory_id", "record_id")
    mtype = str(_get(payload, "memory_type", "memoryType", "record_type", default="semantic")).lower()
    cls = _MEMORY_TYPES.get(mtype, XB.SemanticMemory)
    graph.add((node, RDF.type, cls))
    graph.add((node, RDF.type, XB.MemoryRecord))

    graph.add((node, XB.epistemicClass, _axis(_get(payload, "epistemic_class", "epistemicClass", "kind"), _EPISTEMIC, XB.EpistemicFact)))
    graph.add((node, XB.lifecycleStatus, _axis(_get(payload, "lifecycle_status", "lifecycleStatus", default="active"), _LIFECYCLE, XB.LifecycleActive)))
    graph.add((node, XB.visibilityScope, _axis(_get(payload, "visibility_scope", "visibilityScope", "visibility", default="private"), _VISIBILITY, XB.VisibilityPrivate)))

    owner_tenant = tenant or _get(payload, "tenant_id", "tenantId", "tenant")
    if owner_tenant:
        tnode = tenant_uri(owner_tenant)
        graph.add((tnode, RDF.type, XB.Tenant))
        graph.add((node, XB.ownedBy, tnode))
    ns = namespace or _get(payload, "namespace_id", "namespaceId", "namespace")
    if ns:
        ns_node = _type_node(graph, ns, XB.MemoryNamespace, kind="namespace")
        graph.add((node, XB.inNamespace, ns_node))
    if owner is not None:
        graph.add((node, PROV.wasAttributedTo, _principal_node(graph, owner)))

    content_hash = _get(payload, "content_hash", "contentHash")
    if not content_hash:
        content = _get(payload, "content", "text", "body")
        if content is not None:
            content_hash = _sha256(str(content))
    if content_hash:
        graph.add((node, XB.contentHash, Literal(str(content_hash))))

    derived = _get(payload, "derived_from", "derivedFrom", "source_id", "provenance")
    if derived is not None:
        if isinstance(derived, Mapping):
            derived = _get(derived, "doc_id", "source_id", "id")
        if derived is not None:
            snode = _type_node(graph, derived, XB.MemorySource, kind="source")
            graph.add((node, XB.derivedFrom, snode))

    supersedes = _get(payload, "supersedes", "supersedes_id")
    if supersedes:
        graph.add((node, XB.supersedes, _entity_uri(supersedes, kind="memory")))

    rc = _get(payload, "reinforcement_count", "reinforcementCount")
    if rc is not None:
        graph.add((node, XB.reinforcementCount, Literal(int(rc), datatype=XSD.nonNegativeInteger)))

    bitemporal = _get(payload, "bitemporal")
    if isinstance(bitemporal, Mapping) or bitemporal:
        inode = XBI[f"bitemporal/{_slug(node.rsplit('/', 1)[-1])}"]
        graph.add((inode, RDF.type, XB.BitemporalInterval))
        graph.add((node, XB.hasBitemporalInterval, inode))
        src = bitemporal if isinstance(bitemporal, Mapping) else payload
        _dt_prop(graph, inode, XB.validFrom, src, "valid_from", "validFrom")
        _dt_prop(graph, inode, XB.validUntil, src, "valid_until", "validUntil")
        _dt_prop(graph, inode, XB.txFrom, src, "tx_from", "txFrom")
        _dt_prop(graph, inode, XB.txTo, src, "tx_to", "txTo")
    return graph


def memory_share_to_graph(payload: Any, *, memory: Any = None, recipient: Any = None, grantor: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "memory-share", "share_id")
    graph.add((node, RDF.type, XB.MemoryShare))
    mem = memory if memory is not None else _get(payload, "shared_memory", "memory_id", "memory")
    if mem is not None:
        graph.add((node, XB.sharedMemory, _entity_uri(mem, kind="memory") if not isinstance(mem, URIRef) else mem))
    recip = recipient if recipient is not None else _get(payload, "recipient", "share_recipient")
    if recip is not None:
        rnode = _principal_node(graph, recip) if not str(recip).startswith("http") or str(recip).startswith("did:") else URIRef(str(recip))
        graph.add((node, XB.shareRecipient, rnode))
    granter_value = grantor if grantor is not None else _get(payload, "grantor", "share_granted_by", "granted_by")
    if granter_value is not None:
        graph.add((node, XB.shareGrantedBy, _principal_node(graph, granter_value)))
    _str(graph, node, XB.sharePurpose, payload, "purpose", "share_purpose", "sharePurpose")
    _dt_prop(graph, node, XB.shareExpiresAt, payload, "expires_at", "share_expires_at", "shareExpiresAt")
    return graph


def ais_to_graph(payload: Any, *, agent: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "score")
    graph.add((node, RDF.type, XB.AisScore))
    for prop, fields in [
        (XB.groundingScore, ("grounding_score", "groundingScore")),
        (XB.complianceScore, ("compliance_score", "complianceScore")),
        (XB.sacrificeScore, ("sacrifice_score", "sacrificeScore")),
        (XB.entropyScore, ("entropy_score", "entropyScore")),
        (XB.ais, ("ais", "score", "total")),
    ]:
        value = _dec(_get(payload, *fields))
        if value is not None:
            graph.add((node, prop, value))
    scored = agent if agent is not None else _get(payload, "agent", "agent_did", "scores_agent")
    if scored is not None:
        graph.add((node, XB.scoresAgent, _principal_node(graph, scored)))
    return graph


# ---------------------------------------------------------------------------
# Clinical (pca-os)
# ---------------------------------------------------------------------------


def _patient_node(graph: Graph, value: Any) -> URIRef:
    if isinstance(value, Mapping) or hasattr(value, "model_dump"):
        node = _entity_uri(_get(value, "patient_id", "patientId", "id", default="patient"), kind="patient")
        name = _get(value, "name", "first_name")
        if _get(value, "last_name"):
            name = f"{name or ''} {_get(value, 'last_name')}".strip()
        if name:
            graph.add((node, RDFS.label, Literal(str(name))))
    else:
        node = _entity_uri(value, kind="patient")
    graph.add((node, RDF.type, XB.Patient))
    return node


def _practitioner_node(graph: Graph, value: Any) -> URIRef:
    return _type_node(graph, value, XB.Practitioner, kind="practitioner")


def patient_to_graph(payload: Any) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _patient_node(graph, payload)
    return graph


_CONSENT_STATUS = {
    "granted": XB.ConsentStatusGranted,
    "revoked": XB.ConsentStatusRevoked,
    "expired": XB.ConsentStatusExpired,
    "active": XB.ConsentStatusGranted,
}


def consent_to_graph(payload: Any, *, subject: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "consent", "consent_id")
    graph.add((node, RDF.type, XB.Consent))
    subj = subject if subject is not None else _get(payload, "patient", "patient_id", "subject")
    if subj is not None:
        graph.add((node, XB.consentSubject, _patient_node(graph, subj)))
    status = _CONSENT_STATUS.get(str(_get(payload, "status", "consent_status", default="granted")).lower(), XB.ConsentStatusGranted)
    graph.add((node, XB.consentStatus, status))
    _dt_prop(graph, node, XB.consentValidUntil, payload, "valid_until", "consent_valid_until", "expires_at")
    giver = _get(payload, "given_by", "consent_given_by")
    if giver is not None:
        graph.add((node, XB.consentGivenBy, _type_node(graph, giver, XB.Person, kind="person")))
    return graph


_POLICY_NODE_CACHE: dict[str, URIRef] = {}


def policy_pack_to_graph(payload: Any) -> Graph:
    """Project a pack.yaml-shaped payload (name/version/kernel_range/...)."""
    graph = Graph()
    bind_all(graph)
    name = str(_get(payload, "pack_name", "packName", "name", default="base"))
    node = _entity_uri(str(_get(payload, "uri", "url", default=name)), kind="pack")
    graph.add((node, RDF.type, XB.PolicyPack))
    graph.add((node, XB.packName, Literal(name)))
    version = _get(payload, "pack_version", "packVersion", "version")
    if version:
        graph.add((node, XB.packVersion, Literal(str(version))))
    _str(graph, node, XB.packKernelRange, payload, "kernel_range", "packKernelRange", "kernelRange")
    _str(graph, node, XB.packDecisionContract, payload, "decision_contract", "packDecisionContract")
    _str(graph, node, XB.packEntrypoint, payload, "entrypoint", "packEntrypoint")
    return graph


def _pack_node(graph: Graph, value: Any) -> URIRef:
    if isinstance(value, Mapping) or hasattr(value, "model_dump"):
        sub = policy_pack_to_graph(value)
        for triple in sub:
            graph.add(triple)
        return _entity_uri(str(_get(value, "name", default="base")), kind="pack")
    node = _entity_uri(value, kind="pack")
    graph.add((node, RDF.type, XB.PolicyPack))
    if not str(value).startswith("http"):
        graph.add((node, XB.packName, Literal(str(value))))
    return node


def encounter_to_graph(payload: Any, *, patient: Any = None, consent: Any = None, pack: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "encounter", "encounter_id")
    graph.add((node, RDF.type, XB.Encounter))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.encounterPatient, _patient_node(graph, pat)))
    cons = consent if consent is not None else _get(payload, "consent", "consent_id")
    if cons is not None:
        cnode = cons if isinstance(cons, URIRef) else _entity_uri(_get(cons, "id", default=cons) if isinstance(cons, Mapping) else cons, kind="consent")
        graph.add((cnode, RDF.type, XB.Consent))
        graph.add((node, XB.consentBasis, cnode))
    pk = pack if pack is not None else _get(payload, "policy_pack", "pack")
    if pk is not None:
        graph.add((node, XB.governedBy, _pack_node(graph, pk)))
    prac = _get(payload, "practitioner", "encounter_practitioner", "author")
    if prac is not None:
        graph.add((node, XB.encounterPractitioner, _practitioner_node(graph, prac)))
    _str(graph, node, XB.encounterType, payload, "encounter_type", "encounterType", "type")
    _dt_prop(graph, node, PROV.startedAtTime, payload, "started_at", "startedAt", "encounter_date", "date")
    _dt_prop(graph, node, PROV.endedAtTime, payload, "ended_at", "endedAt")
    return graph


def condition_to_graph(payload: Any, *, patient: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "condition", "condition_id", "diagnosis_id")
    graph.add((node, RDF.type, XB.Condition))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.conditionSubject, _patient_node(graph, pat)))
    _str(graph, node, XB.conditionCode, payload, "icd10_code", "icd10", "code", "condition_code")
    _str(graph, node, XB.conditionDescription, payload, "description")
    sev = _get(payload, "severity", "condition_severity")
    if sev is not None:
        graph.add((node, XB.conditionSeverity, Literal(str(sev).lower())))
    status = _get(payload, "status", "condition_status", "is_active")
    if isinstance(status, bool):
        graph.add((node, XB.conditionStatus, Literal("active" if status else "inactive")))
    elif status is not None:
        graph.add((node, XB.conditionStatus, Literal(str(status))))
    by = _get(payload, "diagnosed_by", "diagnosed_by_provider", "diagnosedBy")
    if by is not None:
        graph.add((node, XB.conditionDiagnosedBy, _practitioner_node(graph, by)))
    return graph


def observation_to_graph(payload: Any, *, patient: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "observation", "observation_id", "wound_id")
    is_wound = _get(payload, "wound_staging", "woundStaging", "staging") is not None
    graph.add((node, RDF.type, XB.WoundAssessment if is_wound else XB.Observation))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.observationSubject, _patient_node(graph, pat)))
    _str(graph, node, XB.observationCode, payload, "code", "observation_code", "observationCode")
    quantity = _dec(_get(payload, "value_quantity", "valueQuantity", "quantity"))
    if quantity is not None:
        graph.add((node, XB.observationValueQuantity, quantity))
    _str(graph, node, XB.observationValueString, payload, "value_string", "valueString", "value")
    _str(graph, node, XB.observationUnit, payload, "unit", "observation_unit")
    _dt_prop(graph, node, XB.effectiveAt, payload, "effective_at", "effectiveAt", "evaluated_at", "observed_at")
    perf = _get(payload, "performer", "evaluator", "evaluator_rn")
    if perf is not None:
        graph.add((node, XB.observationPerformer, _practitioner_node(graph, perf)))
    if is_wound:
        staging = _get(payload, "wound_staging", "staging")
        graph.add((node, XB.woundStaging, Literal(str(staging).lower())))
        _str(graph, node, XB.anatomicLocation, payload, "anatomic_location", "anatomicLocation", "location")
        for prop, fields in [(XB.woundLengthCm, ("length_cm", "lengthCm")), (XB.woundWidthCm, ("width_cm", "widthCm")), (XB.woundDepthCm, ("depth_cm", "depthCm"))]:
            value = _dec(_get(payload, *fields))
            if value is not None:
                graph.add((node, prop, value))
    return graph


def medication_request_to_graph(payload: Any, *, patient: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "medication-request", "order_id", "medication_request_id")
    graph.add((node, RDF.type, XB.MedicationRequest))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.medicationSubject, _patient_node(graph, pat)))
    _str(graph, node, XB.medicationName, payload, "medication_name", "medicationName", "name")
    _str(graph, node, XB.medicationDosage, payload, "dosage")
    route = _get(payload, "route", "medication_route")
    if route is not None:
        graph.add((node, XB.medicationRoute, Literal(str(route).lower())))
    _str(graph, node, XB.medicationFrequency, payload, "frequency")
    by = _get(payload, "prescribing_physician", "prescribed_by", "prescriber")
    if by is not None:
        graph.add((node, XB.prescribedBy, _practitioner_node(graph, by)))
    _str(graph, node, XB.prescriberNpi, payload, "prescribing_npi", "prescriber_npi")
    _str(graph, node, XB.medicationIndication, payload, "indication")
    _bool_prop(graph, node, XB.medicationHighRisk, payload, "is_high_risk", "high_risk")
    _date_prop(graph, node, XB.medicationStart, payload, "start_date", "start")
    _date_prop(graph, node, XB.medicationEnd, payload, "end_date", "end")
    return graph


def allergy_to_graph(payload: Any, *, patient: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "allergy")
    graph.add((node, RDF.type, XB.AllergyIntolerance))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.allergySubject, _patient_node(graph, pat)))
    _str(graph, node, XB.allergen, payload, "allergen")
    sev = _get(payload, "severity")
    if sev is not None:
        graph.add((node, XB.allergySeverity, Literal(str(sev).lower())))
    _str(graph, node, XB.allergyManifestation, payload, "manifestation")
    return graph


def care_plan_to_graph(payload: Any, *, patient: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "care-plan")
    graph.add((node, RDF.type, XB.CarePlan))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.carePlanSubject, _patient_node(graph, pat)))
    _str(graph, node, XB.carePlanStatus, payload, "status")
    goals = _get(payload, "goals", "goal")
    if goals is not None:
        for goal in goals if isinstance(goals, (list, tuple)) else [goals]:
            graph.add((node, XB.carePlanGoal, Literal(str(goal))))
    author = _get(payload, "author", "authored_by")
    if author is not None:
        graph.add((node, XB.carePlanAuthor, _practitioner_node(graph, author)))
    return graph


def clinical_note_to_graph(payload: Any, *, patient: Any = None, encounter: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "clinical-note", "note_id")
    graph.add((node, RDF.type, XB.ClinicalNote))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.noteSubject, _patient_node(graph, pat)))
    author = _get(payload, "author", "author_rn_name", "author_name")
    if author is not None:
        graph.add((node, XB.noteAuthor, _practitioner_node(graph, author)))
    enc = encounter if encounter is not None else _get(payload, "encounter", "encounter_id")
    if enc is not None:
        enode = _entity_uri(_get(enc, "id", default=enc) if isinstance(enc, Mapping) else enc, kind="encounter")
        graph.add((enode, RDF.type, XB.Encounter))
        graph.add((node, XB.noteEncounter, enode))
    for prop, fields in [(XB.noteSubjective, ("subjective",)), (XB.noteObjective, ("objective",)), (XB.noteAssessment, ("assessment",)), (XB.notePlan, ("plan",))]:
        _str(graph, node, prop, payload, *fields)
    _bool_prop(graph, node, XB.noteLocked, payload, "is_locked", "locked")
    return graph


def advance_directive_to_graph(payload: Any, *, patient: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "advance-directive")
    graph.add((node, RDF.type, XB.AdvanceDirective))
    pat = patient if patient is not None else _get(payload, "patient", "patient_id")
    if pat is not None:
        graph.add((node, XB.directiveSubject, _patient_node(graph, pat)))
    dtype = _get(payload, "directive_type", "type", "advance_directive")
    if dtype is not None:
        graph.add((node, XB.directiveType, Literal(str(dtype).lower())))
    return graph


def clinical_record_to_graph(payload: Any, *, record_type: str, **kwargs: Any) -> Graph:
    """Dispatch helper: build any clinical record by FHIR-aligned type name."""
    fn = {
        "patient": patient_to_graph,
        "encounter": encounter_to_graph,
        "consent": consent_to_graph,
        "condition": condition_to_graph,
        "observation": observation_to_graph,
        "woundassessment": observation_to_graph,
        "medicationrequest": medication_request_to_graph,
        "medicationorder": medication_request_to_graph,
        "allergy": allergy_to_graph,
        "allergyintolerance": allergy_to_graph,
        "careplan": care_plan_to_graph,
        "clinicalnote": clinical_note_to_graph,
        "soapnote": clinical_note_to_graph,
        "advancedirective": advance_directive_to_graph,
    }.get(str(record_type).lower().replace("_", "").replace("-", ""))
    if fn is None:
        raise ValueError(f"unknown clinical record_type {record_type!r}")
    return fn(payload, **kwargs)


# ---------------------------------------------------------------------------
# Immunity (Shield Mesh)
# ---------------------------------------------------------------------------


def _individual_by_label(label: Any, mapping: dict[str, URIRef], default: URIRef) -> URIRef:
    if isinstance(label, URIRef):
        return label
    key = str(label).strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    return mapping.get(key, default)


_BEHAVIOR = {
    "credentialaccess": XB.BehaviorClassCredentialAccess,
    "exfiltration": XB.BehaviorClassExfiltration,
    "ransomware": XB.BehaviorClassRansomware,
    "reverseshell": XB.BehaviorClassReverseShell,
    "persistence": XB.BehaviorClassPersistence,
    "lateralmovement": XB.BehaviorClassLateralMovement,
    "toolabuse": XB.BehaviorClassToolAbuse,
    "promptinjection": XB.BehaviorClassPromptInjection,
    "shadowagent": XB.BehaviorClassShadowAgent,
    "unknownactivity": XB.BehaviorClassUnknownActivity,
}
_CAPABILITY = {
    "readsensitive": XB.CapabilityReadSensitive,
    "writesensitive": XB.CapabilityWriteSensitive,
    "networkegress": XB.CapabilityNetworkEgress,
    "encrypt": XB.CapabilityEncrypt,
    "spawnshell": XB.CapabilitySpawnShell,
    "modifyautostart": XB.CapabilityModifyAutostart,
    "privilegeescalation": XB.CapabilityPrivilegeEscalation,
    "processinjection": XB.CapabilityProcessInjection,
    "credentialtheft": XB.CapabilityCredentialTheft,
    "datastaging": XB.CapabilityDataStaging,
}
_TARGET = {
    "credentialstore": XB.TargetClassCredentialStore,
    "sshkeyring": XB.TargetClassSshKeyring,
    "agentmemory": XB.TargetClassAgentMemory,
    "browserprofile": XB.TargetClassBrowserProfile,
    "systembinary": XB.TargetClassSystemBinary,
    "configstore": XB.TargetClassConfigStore,
    "userdocuments": XB.TargetClassUserDocuments,
    "networkinfra": XB.TargetClassNetworkInfra,
}
_LINEAGE = {
    "agentruntime": XB.LineageTokenAgentRuntime,
    "shell": XB.LineageTokenShell,
    "child": XB.LineageTokenChild,
    "service": XB.LineageTokenService,
    "browser": XB.LineageTokenBrowser,
    "ide": XB.LineageTokenIde,
    "unknown": XB.LineageTokenUnknown,
}
_LABELS = {"malicious": XB.AntibodyLabelMalicious, "suspicious": XB.AntibodyLabelSuspicious, "benign": XB.AntibodyLabelBenign}
_EVIDENCE = {
    "tier1": XB.EvidenceSourceTier1,
    "tier2advisory": XB.EvidenceSourceTier2Advisory,
    "tier3": XB.EvidenceSourceTier3,
    "operator": XB.EvidenceSourceOperator,
    "edr": XB.EvidenceSourceEdr,
}
_DECISION_ACTION = {
    "allow": XB.DecisionActionAllow,
    "deny": XB.DecisionActionDeny,
    "contain": XB.DecisionActionContain,
    "logonly": XB.DecisionActionLogOnly,
    "log_only": XB.DecisionActionLogOnly,
    "escalate": XB.DecisionActionEscalate,
}
_DECISION_TIER = {
    "tier1": XB.DecisionTierTier1,
    "tier2": XB.DecisionTierTier2,
    "tier2unresolved": XB.DecisionTierTier2Unresolved,
    "tier3": XB.DecisionTierTier3,
}
_CONSENT_SCOPE = {
    "localonly": XB.MeshConsentScopeLocalOnly,
    "local_only": XB.MeshConsentScopeLocalOnly,
    "tenantshared": XB.MeshConsentScopeTenantShared,
    "tenant_shared": XB.MeshConsentScopeTenantShared,
    "globalanonymized": XB.MeshConsentScopeGlobalAnonymized,
    "global_anonymized": XB.MeshConsentScopeGlobalAnonymized,
}
_SEVERITY = {
    "informational": XB.SeverityInformational,
    "low": XB.SeverityLow,
    "medium": XB.SeverityMedium,
    "high": XB.SeverityHigh,
    "critical": XB.SeverityCritical,
}
_PRIVACY_MECH = {"none": XB.PrivacyMechanismNone, "laplace": XB.PrivacyMechanismLaplace, "suppressed": XB.PrivacyMechanismSuppressed}
_CLUSTER = {"exact": XB.ClusterModeExact, "fuzzy": XB.ClusterModeFuzzy, "unknown": XB.ClusterModeUnknown}
_RULE_ACTION = {"observe": XB.Read, "escalate": XB.Escalate, "contain": XB.Execute}


def _descriptor_node(graph: Graph, descriptor: Any) -> URIRef:
    d = _unwrap(descriptor) or {}
    behavior = _get(d, "behavior_class", "behaviorClass")
    salt = ""
    privacy = _get(d, "privacy") if isinstance(_get(d, "privacy"), Mapping) else {}
    if isinstance(privacy, Mapping):
        salt = str(_get(privacy, "salt_id", default="") or "")
    key_src = behavior or salt or "descriptor"
    node = XBI[f"behavior-descriptor/{_slug(_sha256({'b': behavior, 's': salt})[:16])}"]
    graph.add((node, RDF.type, XB.BehaviorDescriptor))
    if behavior:
        graph.add((node, XB.behaviorClass, _individual_by_label(behavior, _BEHAVIOR, XB.BehaviorClassUnknownActivity)))
    for cap in _get(d, "capabilities", default=[]) or []:
        graph.add((node, XB.hasCapability, _individual_by_label(cap, _CAPABILITY, XB.CapabilityReadSensitive)))
    for tgt in _get(d, "target_classes", "targetClasses", default=[]) or []:
        graph.add((node, XB.hasTargetClass, _individual_by_label(tgt, _TARGET, XB.TargetClassConfigStore)))
    for lin in _get(d, "lineage_shape", "lineageShape", default=[]) or []:
        graph.add((node, XB.hasLineageToken, _individual_by_label(lin, _LINEAGE, XB.LineageTokenUnknown)))
    flow = _get(d, "flow") if isinstance(_get(d, "flow"), Mapping) else {}
    agent = _get(d, "agent") if isinstance(_get(d, "agent"), Mapping) else {}
    taint = _get(d, "taint") if isinstance(_get(d, "taint"), Mapping) else {}
    slm = _get(d, "slm") if isinstance(_get(d, "slm"), Mapping) else {}
    if flow:
        _str(graph, node, XB.flowDirection, flow, "direction")
        _str(graph, node, XB.flowDestClass, flow, "dest_class", "destClass")
        _str(graph, node, XB.flowPortClass, flow, "port_class", "portClass")
    if agent:
        _str(graph, node, XB.descriptorAgentKind, agent, "kind")
        _str(graph, node, XB.descriptorToolClass, agent, "tool_class", "toolClass")
        _str(graph, node, XB.descriptorModelClass, agent, "model_class", "modelClass")
    if taint:
        _str(graph, node, XB.taintSource, taint, "source")
        _str(graph, node, XB.taintSink, taint, "sink")
    if slm:
        conf = _dec(_get(slm, "confidence"))
        if conf is not None:
            graph.add((node, XB.slmConfidence, conf))
    if salt:
        graph.add((node, XB.descriptorSaltId, Literal(salt)))
    kmin = _get(privacy, "k_min", "kMin") if isinstance(privacy, Mapping) else None
    if kmin is not None:
        graph.add((node, XB.descriptorKMin, Literal(int(kmin), datatype=XSD.nonNegativeInteger)))
    return node


def antibody_to_graph(payload: Any, *, tenant: Any = None, namespace: Any = None, owner: Any = None) -> Graph:
    """Project a Shield Antibody (descriptor nested or flat) to xb: triples."""
    graph = Graph()
    bind_all(graph)
    descriptor = _get(payload, "descriptor") or payload
    dnode = _descriptor_node(graph, descriptor)
    node = _node(graph, payload, "antibody", "antibody_id", "id")
    graph.add((node, RDF.type, XB.Antibody))
    graph.add((node, RDF.type, XB.EpisodicMemory))
    graph.add((node, XB.antibodyDescriptor, dnode))

    label = _get(payload, "label")
    if label:
        graph.add((node, XB.antibodyLabel, _individual_by_label(label, _LABELS, XB.AntibodyLabelSuspicious)))
    for src in _get(payload, "evidence_sources", "evidenceSources", default=[]) or []:
        graph.add((node, XB.evidenceSource, _individual_by_label(src, _EVIDENCE, XB.EvidenceSourceTier1)))
    decision = _get(payload, "decision") if isinstance(_get(payload, "decision"), Mapping) else {}
    if decision:
        action = _get(decision, "action")
        if action:
            graph.add((node, XB.decisionAction, _individual_by_label(action, _DECISION_ACTION, XB.DecisionActionLogOnly)))
        tier = _get(decision, "tier")
        if tier:
            graph.add((node, XB.decisionTier, _individual_by_label(tier, _DECISION_TIER, XB.DecisionTierTier1)))
        _str(graph, node, XB.decisionRuleId, decision, "rule_id", "ruleId")
    _str(graph, node, XB.reporterId, payload, "reporter_id", "reporterId")
    consent = _get(payload, "consent_scope", "consentScope")
    if consent:
        graph.add((node, XB.meshConsentScope, _individual_by_label(consent, _CONSENT_SCOPE, XB.MeshConsentScopeLocalOnly)))
    _str(graph, node, XB.antibodyNonce, payload, "nonce")
    signature = _get(payload, "signature")
    if signature:
        graph.add((node, XB.signature, Literal(str(signature))))

    # Memory axes (Antibody is an EpisodicMemory): explicit fields win,
    # Shield defaults otherwise (observation warrant, active, consent-driven visibility).
    graph.add((node, XB.epistemicClass, _axis(_get(payload, "epistemic_class", "epistemicClass"), _EPISTEMIC, XB.EpistemicObservation)))
    graph.add((node, XB.lifecycleStatus, _axis(_get(payload, "lifecycle_status", "lifecycleStatus", default="active"), _LIFECYCLE, XB.LifecycleActive)))
    vis_map = {
        XB.MeshConsentScopeLocalOnly: XB.VisibilityPrivate,
        XB.MeshConsentScopeTenantShared: XB.VisibilityTenant,
        XB.MeshConsentScopeGlobalAnonymized: XB.VisibilityShared,
    }
    vis_default = vis_map.get(_individual_by_label(consent, _CONSENT_SCOPE, XB.MeshConsentScopeLocalOnly), XB.VisibilityPrivate) if consent else XB.VisibilityPrivate
    graph.add((node, XB.visibilityScope, _axis(_get(payload, "visibility_scope", "visibility"), _VISIBILITY, vis_default)))

    tenant_value = tenant or _get(payload, "tenant_ref", "tenant_id", "tenant")
    if tenant_value:
        tnode = tenant_uri(tenant_value)
        graph.add((tnode, RDF.type, XB.Tenant))
        graph.add((node, XB.ownedBy, tnode))
    ns = namespace or _get(payload, "namespace_id", "namespace")
    if ns:
        graph.add((node, XB.inNamespace, _type_node(graph, ns, XB.MemoryNamespace, kind="namespace")))
    if owner is not None:
        graph.add((node, PROV.wasAttributedTo, _principal_node(graph, owner)))
    chash = _get(payload, "content_hash", "contentHash") or _sha256(_unwrap(payload))
    graph.add((node, XB.contentHash, Literal(str(chash))))
    bitemporal = XBI[f"bitemporal/antibody-{_slug(node.rsplit('/', 1)[-1])}"]
    graph.add((bitemporal, RDF.type, XB.BitemporalInterval))
    graph.add((node, XB.hasBitemporalInterval, bitemporal))
    _dt_prop(graph, bitemporal, XB.txFrom, payload, "created_at", "createdAt")
    return graph


def _provenance_node(graph: Graph, provenance: Any, *, rule_key: str) -> URIRef:
    p = _unwrap(provenance) or {}
    node = XBI[f"bundle-provenance/{rule_key}"]
    graph.add((node, RDF.type, XB.BundleProvenance))
    for aid in _get(p, "antibody_ids", "antibodyIds", default=[]) or []:
        graph.add((node, XB.provenanceAntibodyId, Literal(str(aid))))
    rc = _get(p, "reporter_count", "reporterCount")
    if rc is not None:
        graph.add((node, XB.provenanceReporterCount, Literal(int(rc), datatype=XSD.nonNegativeInteger)))
    tc = _get(p, "tenants", "tenant_count", "tenantCount")
    if tc is not None:
        graph.add((node, XB.provenanceTenantCount, Literal(int(tc), datatype=XSD.nonNegativeInteger)))
    for src in _get(p, "sources", default=[]) or []:
        graph.add((node, XB.provenanceSource, _individual_by_label(src, _EVIDENCE, XB.EvidenceSourceTier1)))
    mech = _get(p, "privacy_mechanism", "privacyMechanism")
    if mech:
        graph.add((node, XB.privacyMechanism, _individual_by_label(mech, _PRIVACY_MECH, XB.PrivacyMechanismNone)))
    eps = _dec(_get(p, "privacy_epsilon", "privacyEpsilon"))
    if eps is not None:
        graph.add((node, XB.privacyEpsilon, eps))
    cluster = _get(p, "cluster_mode", "clusterMode")
    if cluster:
        graph.add((node, XB.clusterMode, _individual_by_label(cluster, _CLUSTER, XB.ClusterModeUnknown)))
    return node


def bundle_to_graph(payload: Any) -> Graph:
    """Project a Shield ImmunityBundle (rules + provenance) to xb: triples."""
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "immunity-bundle", "bundle_id", "bundleId")
    graph.add((node, RDF.type, XB.ImmunityBundle))
    _str(graph, node, XB.bundleId, payload, "bundle_id", "bundleId", "id")
    version = _get(payload, "version", "bundle_version")
    if version is not None:
        graph.add((node, XB.bundleVersion, Literal(int(version), datatype=XSD.positiveInteger)))
    _dt_prop(graph, node, XB.bundleExpiresAt, payload, "expires_at", "expiresAt")
    _dt_prop(graph, node, PROV.generatedAtTime, payload, "created_at", "createdAt")
    signature = _get(payload, "signature")
    if signature:
        if isinstance(signature, Mapping):
            sig_text = _get(signature, "sig", "signature", default="")
        else:
            sig_text = str(signature)
        if sig_text:
            graph.add((node, XB.signature, Literal(str(sig_text))))
    for index, rule in enumerate(_get(payload, "rules", default=[]) or []):
        r = _unwrap(rule) or {}
        rnode = XBI[f"bundle-rule/{_slug(_get(r, 'rule_id', 'ruleId', default=f'rule-{index}'))}"]
        graph.add((rnode, RDF.type, XB.BundleRule))
        graph.add((node, XB.hasBundleRule, rnode))
        _str(graph, rnode, XB.ruleId, r, "rule_id", "ruleId")
        action_raw = _get(r, "action", "rule_action")
        if action_raw is not None:
            try:
                anode = _action_class_uri(action_raw)
            except ValueError:
                anode = _RULE_ACTION.get(str(action_raw).lower(), XB.Execute)
            graph.add((rnode, XB.ruleAction, anode))
        sev = _get(r, "severity")
        if sev:
            graph.add((rnode, XB.ruleSeverity, _individual_by_label(sev, _SEVERITY, XB.SeverityMedium)))
        conf = _dec(_get(r, "confidence"))
        if conf is not None:
            graph.add((rnode, XB.ruleConfidence, conf))
        match = _get(r, "match") if isinstance(_get(r, "match"), Mapping) else {}
        if match:
            if _get(match, "behavior_class"):
                graph.add((rnode, XB.ruleMatchBehaviorClass, _individual_by_label(_get(match, "behavior_class"), _BEHAVIOR, XB.BehaviorClassUnknownActivity)))
            for cap in _get(match, "capabilities_all", "capabilitiesAll", default=[]) or []:
                graph.add((rnode, XB.ruleMatchCapability, _individual_by_label(cap, _CAPABILITY, XB.CapabilityReadSensitive)))
            for tgt in _get(match, "target_classes_all", "targetClassesAll", default=[]) or []:
                graph.add((rnode, XB.ruleMatchTargetClass, _individual_by_label(tgt, _TARGET, XB.TargetClassConfigStore)))
            _str(graph, rnode, XB.ruleMatchAgentKind, match, "agent_kind")
            _str(graph, rnode, XB.ruleMatchToolClass, match, "tool_class")
            _str(graph, rnode, XB.ruleMatchTaintSource, match, "taint_source")
            _str(graph, rnode, XB.ruleMatchTaintSink, match, "taint_sink")
            _str(graph, rnode, XB.ruleMatchDestClass, match, "dest_class")
        prov = _get(r, "provenance")
        if prov is not None:
            pnode = _provenance_node(graph, prov, rule_key=f"{index}")
            graph.add((rnode, XB.ruleProvenance, pnode))
    return graph


# ---------------------------------------------------------------------------
# Trading (quant)
# ---------------------------------------------------------------------------


def portfolio_to_graph(payload: Any, *, owner: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "portfolio", "portfolio_id")
    graph.add((node, RDF.type, XB.Portfolio))
    own = owner if owner is not None else _get(payload, "owner", "owner_agent", "agent")
    if own is not None:
        graph.add((node, XB.portfolioOwner, _principal_node(graph, own)))
    equity = _dec(_get(payload, "equity_base", "equityBase", "equity", "capital"))
    if equity is not None:
        graph.add((node, XB.equityBase, equity))
    _str(graph, node, XB.portfolioCurrency, payload, "currency", "portfolio_currency")
    return graph


def instrument_to_graph(payload: Any) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "instrument", "symbol", "instrument_symbol")
    graph.add((node, RDF.type, XB.Instrument))
    _str(graph, node, XB.instrumentSymbol, payload, "symbol", "instrument_symbol", "instrumentSymbol")
    _str(graph, node, XB.instrumentVenue, payload, "venue", "exchange", "instrument_venue")
    _str(graph, node, XB.assetClass, payload, "asset_class", "assetClass")
    return graph


_SIDES = {"buy": XB.OrderSideBuy, "sell": XB.OrderSideSell}
_ORDER_STATUS = {
    "pending": XB.OrderStatusPending,
    "filled": XB.OrderStatusFilled,
    "cancelled": XB.OrderStatusCancelled,
    "canceled": XB.OrderStatusCancelled,
    "rejected": XB.OrderStatusRejected,
}


def _instrument_node(graph: Graph, value: Any) -> URIRef:
    if isinstance(value, Mapping) or hasattr(value, "model_dump"):
        sub = instrument_to_graph(value)
        for triple in sub:
            graph.add(triple)
        return _entity_uri(str(_get(value, "symbol", default="instrument")), kind="instrument")
    node = _entity_uri(value, kind="instrument")
    graph.add((node, RDF.type, XB.Instrument))
    if not str(value).startswith("http"):
        graph.add((node, XB.instrumentSymbol, Literal(str(value))))
    return node


def _portfolio_node(graph: Graph, value: Any) -> tuple[URIRef, Decimal | None]:
    if isinstance(value, Mapping) or hasattr(value, "model_dump"):
        sub = portfolio_to_graph(value)
        for triple in sub:
            graph.add(triple)
        node = _entity_uri(str(_get(value, "id", "portfolio_id", default="portfolio")), kind="portfolio")
        equity = None
        raw = _get(value, "equity_base", "equityBase", "equity", "capital")
        if raw is not None:
            equity = Decimal(str(raw))
        return node, equity
    node = _entity_uri(value, kind="portfolio")
    graph.add((node, RDF.type, XB.Portfolio))
    return node, None


def order_to_graph(payload: Any, *, agent: Any = None) -> Graph:
    """Project a trade order as an xb:ActionProposal + trading fields.

    Missing intentHash/notional/riskFraction are derived (sha256 of the
    canonical payload; quantity*price; notional/portfolio equity) so the
    action-proposal and trade-order shapes can both validate the result.
    """
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "order", "order_id", "proposal_id")
    graph.add((node, RDF.type, XB.Order))
    graph.add((node, RDF.type, XB.ActionProposal))

    proposer = agent if agent is not None else _get(payload, "agent", "proposed_by", "agent_did")
    if proposer is not None:
        graph.add((node, XB.proposedBy, _principal_node(graph, proposer)))

    raw_class = _get(payload, "action_class", "proposalActionClass", default="execute")
    graph.add((node, XB.proposalActionClass, _action_class_uri(raw_class)))

    instrument = _get(payload, "instrument", "symbol", "target", "target_entity")
    inode = None
    if instrument is not None:
        inode = _instrument_node(graph, instrument)
        graph.add((node, XB.orderInstrument, inode))
        graph.add((node, XB.targetEntity, inode))

    side_raw = _get(payload, "side", "order_side")
    if side_raw is not None:
        graph.add((node, XB.orderSide, _individual_by_label(side_raw, _SIDES, XB.OrderSideBuy)))

    portfolio_raw = _get(payload, "portfolio", "portfolio_id")
    equity: Decimal | None = None
    if isinstance(payload, Mapping) and isinstance(_get(payload, "portfolio_details"), Mapping):
        portfolio_raw = _get(payload, "portfolio_details")
    if portfolio_raw is not None:
        pnode, equity = _portfolio_node(graph, portfolio_raw)
        graph.add((node, XB.orderPortfolio, pnode))

    quantity = _dec(_get(payload, "quantity", "order_quantity", "amount", "size"))
    price = _dec(_get(payload, "price", "order_price"))
    if quantity is not None:
        graph.add((node, XB.orderQuantity, quantity))
    if price is not None:
        graph.add((node, XB.orderPrice, price))

    notional = _dec(_get(payload, "notional_value", "notionalValue", "notional", "size_usd"))
    if notional is None and quantity is not None and price is not None:
        notional = Literal(quantity.toPython() * price.toPython(), datatype=XSD.decimal)
    if notional is not None:
        graph.add((node, XB.notionalValue, notional))

    risk = _dec(_get(payload, "risk_fraction", "riskFraction"))
    if risk is None and notional is not None:
        base = equity
        if base is None:
            base_raw = _get(payload, "equity_base", "equityBase", "equity")
            base = Decimal(str(base_raw)) if base_raw is not None else None
        if base:
            risk = Literal(notional.toPython() / base, datatype=XSD.decimal)
    if risk is not None:
        graph.add((node, XB.riskFraction, risk))

    for prop, fields in [(XB.stopLossPct, ("stop_loss_pct", "stopLossPct")), (XB.takeProfitPct, ("take_profit_pct", "takeProfitPct"))]:
        value = _dec(_get(payload, *fields))
        if value is not None:
            graph.add((node, prop, value))

    status_raw = _get(payload, "status", "order_status")
    if status_raw:
        graph.add((node, XB.orderStatus, _individual_by_label(status_raw, _ORDER_STATUS, XB.OrderStatusPending)))

    intent_hash = _get(payload, "intent_hash", "intentHash") or _sha256({k: v for k, v in _unwrap(payload).items() if k != "intent_hash"})
    graph.add((node, XB.intentHash, Literal(str(intent_hash))))

    signature = _get(payload, "signature")
    if signature:
        graph.add((node, XB.signature, Literal(str(signature))))

    stamp = _dt(_get(payload, "generated_at", "generatedAt", "proposed_at", "created_at", "timestamp")) or Literal(
        datetime.now(timezone.utc).isoformat(), datatype=XSD.dateTime
    )
    graph.add((node, PROV.generatedAtTime, stamp))
    return graph


def position_to_graph(payload: Any, *, portfolio: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "position", "position_id")
    graph.add((node, RDF.type, XB.Position))
    pf = portfolio if portfolio is not None else _get(payload, "portfolio", "portfolio_id")
    if pf is not None:
        pnode, _ = _portfolio_node(graph, pf)
        graph.add((node, XB.positionPortfolio, pnode))
    inst = _get(payload, "instrument", "symbol")
    if inst is not None:
        graph.add((node, XB.positionInstrument, _instrument_node(graph, inst)))
    qty = _dec(_get(payload, "quantity", "position_quantity"))
    if qty is not None:
        graph.add((node, XB.positionQuantity, qty))
    notional = _dec(_get(payload, "notional_value", "notionalValue", "notional"))
    if notional is not None:
        graph.add((node, XB.notionalValue, notional))
    pnl = _dec(_get(payload, "unrealized_pnl", "unrealizedPnl"))
    if pnl is not None:
        graph.add((node, XB.unrealizedPnl, pnl))
    return graph


def trade_to_graph(payload: Any, *, order: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "trade", "trade_id")
    graph.add((node, RDF.type, XB.Trade))
    ord_value = order if order is not None else _get(payload, "order", "order_id")
    if ord_value is not None:
        onode = ord_value if isinstance(ord_value, URIRef) else _entity_uri(str(_get(ord_value, "id", default=ord_value) if isinstance(ord_value, Mapping) else ord_value), kind="order")
        graph.add((onode, RDF.type, XB.Order))
        graph.add((node, XB.tradeOrder, onode))
    for prop, fields in [(XB.tradePrice, ("price", "trade_price")), (XB.tradeQuantity, ("quantity", "trade_quantity")), (XB.notionalValue, ("notional_value", "notional")), (XB.realizedPnl, ("realized_pnl", "realizedPnl"))]:
        value = _dec(_get(payload, *fields))
        if value is not None:
            graph.add((node, prop, value))
    _dt_prop(graph, node, XB.executedAt, payload, "executed_at", "executedAt", "timestamp", "created_at")
    return graph


# ---------------------------------------------------------------------------
# Compliance
# ---------------------------------------------------------------------------

_FRAMEWORKS = {
    "hipaa": XB.FrameworkHIPAA,
    "soc2": XB.FrameworkSOC2,
    "iso42001": XB.FrameworkISO42001,
    "iso/iec42001": XB.FrameworkISO42001,
}
_FINDING_STATUS = {
    "compliant": XB.FindingStatusCompliant,
    "noncompliant": XB.FindingStatusNonCompliant,
    "non_compliant": XB.FindingStatusNonCompliant,
    "not_applicable": XB.FindingStatusNotApplicable,
    "notapplicable": XB.FindingStatusNotApplicable,
}


def _framework_node(graph: Graph, value: Any) -> URIRef:
    if isinstance(value, URIRef):
        return value
    key = str(value).strip().lower()
    node = _FRAMEWORKS.get(key) or _type_node(graph, value, XB.ComplianceFramework, kind="framework")
    graph.add((node, RDF.type, XB.ComplianceFramework))
    return node


def control_to_graph(payload: Any, *, framework: Any = None, pack: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    cid = str(_get(payload, "control_id", "controlId", "id", default="control"))
    node = XBI[f"control/{_slug(cid)}"]
    graph.add((node, RDF.type, XB.Control))
    graph.add((node, XB.controlId, Literal(cid)))
    fw = framework if framework is not None else _get(payload, "framework")
    if fw is not None:
        graph.add((node, XB.controlFramework, _framework_node(graph, fw)))
    _str(graph, node, XB.controlTitle, payload, "title", "control_title", "controlTitle")
    pk = pack if pack is not None else _get(payload, "pack", "policy_pack")
    if pk is not None:
        graph.add((node, XB.controlPack, _pack_node(graph, pk)))
    return graph


def control_mapping_to_graph(payload: Any, *, control: Any = None, pack: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    reason = str(_get(payload, "reason_code", "mapping_reason_code", "reasonCode", default=""))
    node = XBI[f"control-mapping/{_slug(reason)}"]
    graph.add((node, RDF.type, XB.ControlMapping))
    if reason:
        graph.add((node, XB.mappingReasonCode, Literal(reason)))
    _str(graph, node, XB.mappingIntentType, payload, "intent_type", "mapping_intent_type")
    ctrl = control if control is not None else _get(payload, "control", "control_id")
    if ctrl is not None:
        if isinstance(ctrl, Mapping) or hasattr(ctrl, "model_dump"):
            sub = control_to_graph(ctrl)
            for triple in sub:
                graph.add(triple)
            cnode = XBI[f"control/{_slug(_get(ctrl, 'control_id', 'id', default='control'))}"]
        elif isinstance(ctrl, URIRef):
            cnode = ctrl
        else:
            cnode = XBI[f"control/{_slug(ctrl)}"]
            graph.add((cnode, RDF.type, XB.Control))
            graph.add((cnode, XB.controlId, Literal(str(ctrl))))
        graph.add((node, XB.mappingControl, cnode))
    pk = pack if pack is not None else _get(payload, "pack", "policy_pack")
    if pk is not None:
        graph.add((node, XB.mappingPack, _pack_node(graph, pk)))
    _str(graph, node, XB.mappingVersion, payload, "mapping_version", "version")
    return graph


def compliance_finding_to_graph(payload: Any, *, control: Any = None, subject: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "compliance-finding", "finding_id")
    graph.add((node, RDF.type, XB.ComplianceFinding))
    ctrl = control if control is not None else _get(payload, "control", "control_id")
    if ctrl is not None:
        cnode = ctrl if isinstance(ctrl, URIRef) else XBI[f"control/{_slug(_get(ctrl, 'control_id', 'id', default=ctrl) if isinstance(ctrl, Mapping) else ctrl)}"]
        graph.add((cnode, RDF.type, XB.Control))
        graph.add((node, XB.findingControl, cnode))
    subj = subject if subject is not None else _get(payload, "subject", "finding_subject")
    if subj is not None:
        graph.add((node, XB.findingSubject, _entity_uri(subj, kind="subject") if not isinstance(subj, URIRef) else subj))
    status = _get(payload, "status", "finding_status")
    if status:
        graph.add((node, XB.findingStatus, _individual_by_label(status, _FINDING_STATUS, XB.FindingStatusNotApplicable)))
    _str(graph, node, XB.findingReasonCode, payload, "reason_code", "finding_reason_code")
    return graph


def evidence_report_to_graph(payload: Any, *, agent: Any = None, framework: Any = None, signed_by: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "evidence-report", "report_id")
    graph.add((node, RDF.type, XB.EvidenceReport))
    ag = agent if agent is not None else _get(payload, "agent", "agent_did")
    if ag is not None:
        graph.add((node, XB.reportAgent, _principal_node(graph, ag)))
    fw = framework if framework is not None else _get(payload, "framework")
    if fw is not None:
        graph.add((node, XB.reportFramework, _framework_node(graph, fw)))
    for finding in _get(payload, "findings", default=[]) or []:
        fnode = _entity_uri(_get(finding, "id", default=finding) if isinstance(finding, Mapping) else finding, kind="compliance-finding")
        graph.add((fnode, RDF.type, XB.ComplianceFinding))
        graph.add((node, XB.hasFinding, fnode))
    _dt_prop(graph, node, XB.reportGeneratedAt, payload, "generated_at", "generatedAt", "created_at")
    signer = signed_by if signed_by is not None else _get(payload, "signed_by", "signer")
    if signer is not None:
        snode = signer if isinstance(signer, URIRef) else _identity_node(graph, _principal_node(graph, signer), str(signer)) if str(signer).startswith("did:") else _entity_uri(signer, kind="identity")
        graph.add((snode, RDF.type, XB.Identity))
        graph.add((node, XB.reportSignedBy, snode))
    return graph


# ---------------------------------------------------------------------------
# Telemetry activity (session / run / turn / OTel span)
# ---------------------------------------------------------------------------

_STEP_KINDS = {
    "llm": XB.LlmStep,
    "tool": XB.ToolStep,
    "memory": XB.MemoryStep,
    "guardrail": XB.GuardrailStep,
    "policy": XB.PolicyStep,
    "policycheck": XB.PolicyStep,
    "a2a": XB.A2AStep,
    "agenttoagent": XB.A2AStep,
    "graph": XB.GraphStep,
    "graphnode": XB.GraphStep,
    "humanreview": XB.HumanReviewStep,
}


def agent_session_to_graph(payload: Any, *, host_instance: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "session", "session_id")
    graph.add((node, RDF.type, XB.AgentSession))
    for run in _get(payload, "runs", default=[]) or []:
        rnode = _entity_uri(_get(run, "id", "run_id", default=run) if isinstance(run, Mapping) else run, kind="run")
        graph.add((rnode, RDF.type, XB.AgentRun))
        graph.add((node, XB.hasRun, rnode))
    if host_instance is not None:
        graph.add((node, XB.hostedOn, _entity_uri(host_instance, kind="instance") if not isinstance(host_instance, URIRef) else host_instance))
    return graph


def agent_run_to_graph(payload: Any, *, session: Any = None, agent: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "run", "run_id")
    graph.add((node, RDF.type, XB.AgentRun))
    if session is not None:
        graph.add((node, XB.inSession, _entity_uri(session, kind="session") if not isinstance(session, URIRef) else session))
    for step in _get(payload, "steps", default=[]) or []:
        snode = _entity_uri(_get(step, "span_id", "id", default=step) if isinstance(step, Mapping) else step, kind="span")
        graph.add((snode, RDF.type, XB.OtelSpan))
        graph.add((node, XB.hasStep, snode))
    return graph


def turn_to_graph(payload: Any, *, session: Any = None) -> Graph:
    graph = Graph()
    bind_all(graph)
    node = _node(graph, payload, "turn", "turn_id")
    graph.add((node, RDF.type, XB.Turn))
    index = _get(payload, "turn_index", "turnIndex", "index")
    if index is not None:
        graph.add((node, XB.turnIndex, Literal(int(index), datatype=XSD.nonNegativeInteger)))
    _str(graph, node, XB.turnRole, payload, "role", "turn_role", "turnRole")
    sess = session if session is not None else _get(payload, "session", "session_id")
    if sess is not None:
        graph.add((node, XB.inSession, _entity_uri(sess, kind="session") if not isinstance(sess, URIRef) else sess))
    parent = _get(payload, "parent_turn", "parentTurn")
    if parent is not None:
        graph.add((node, XB.parentTurn, _entity_uri(parent, kind="turn") if not isinstance(parent, URIRef) else parent))
    return graph


def otel_span_to_graph(payload: Any, *, run: Any = None, execution_span: Any = None) -> Graph:
    """Project one OTel span. Telemetry only: never emits proposal/authority triples."""
    graph = Graph()
    bind_all(graph)
    span_id = _get(payload, "span_id", "spanId", "id", default="span")
    node = XBI[f"otel-span/{span_id}"]
    graph.add((node, RDF.type, XB.OtelSpan))
    _str(graph, node, XB.traceId, payload, "trace_id", "traceId")
    graph.add((node, XB.spanId, Literal(str(span_id))))
    _str(graph, node, XB.parentSpanId, payload, "parent_span_id", "parentSpanId")
    kind = _get(payload, "step_kind", "stepKind", "kind")
    if kind:
        graph.add((node, XB.stepKind, _individual_by_label(kind, _STEP_KINDS, XB.GraphStep)))
    _dt_prop(graph, node, PROV.startedAtTime, payload, "started_at", "startedAt")
    _dt_prop(graph, node, PROV.endedAtTime, payload, "ended_at", "endedAt")
    if run is not None:
        graph.add((node, XB.inRun, _entity_uri(run, kind="run") if not isinstance(run, URIRef) else run))
    if execution_span is not None:
        enode = execution_span if isinstance(execution_span, URIRef) else _entity_uri(execution_span, kind="span")
        graph.add((enode, RDF.type, XB.ExecutionSpan))
        graph.add((node, XB.correlatesWith, enode))
    return graph


__all__ = [
    "account_to_graph",
    "advance_directive_to_graph",
    "agent_run_to_graph",
    "agent_session_to_graph",
    "ais_to_graph",
    "allergy_to_graph",
    "antibody_to_graph",
    "bundle_to_graph",
    "care_plan_to_graph",
    "clinical_note_to_graph",
    "clinical_record_to_graph",
    "compliance_finding_to_graph",
    "condition_to_graph",
    "consent_to_graph",
    "control_mapping_to_graph",
    "control_to_graph",
    "encounter_to_graph",
    "erc8004_to_graph",
    "evidence_report_to_graph",
    "host_to_graph",
    "identity_to_graph",
    "instrument_to_graph",
    "medication_request_to_graph",
    "memory_share_to_graph",
    "memory_to_graph",
    "observation_to_graph",
    "order_to_graph",
    "otel_span_to_graph",
    "patient_to_graph",
    "policy_pack_to_graph",
    "portfolio_to_graph",
    "position_to_graph",
    "tenant_to_graph",
    "trade_to_graph",
    "turn_to_graph",
]
