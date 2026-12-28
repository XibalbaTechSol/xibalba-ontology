# xibalba-ontology

Shared ontology and SHACL guardrail shapes for Integrity Protocol agent surfaces.

One vocabulary for the same actor across Shield, Cortex, Console, and the oracle.
The protocol already has the deterministic half — signed spans, bilateral
receipts, BCC policy packs, AIS scoring. What was missing was a shared
representation, so every surface named the same agent differently and the fleet
lists could not agree.

**Probabilistic reasoning on the inside, formal constraints on the outside.**

## Why this exists

| Problem | Without a shared vocabulary | With this package |
|---|---|---|
| Same agent, four names | namespace / device / agent / DID | one `xb:Agent` node, one `xb:currentDid` |
| Fleet lists disagree | four ad-hoc queries | `xb:FleetMembership` + `fleet-parity.rq` |
| Malformed span accepted | per-service validation drift | `sh:closed` span shape |
| Provenance reconstructed by hand | log archaeology | PROV-O triples on write |

## Install

```bash
pip install "xibalba-ontology[shacl] @ git+https://github.com/XibalbaTechSol/xibalba-ontology@v0.8.0"
```

Extras: `shacl` (validation), `store` (pyoxigraph), `adapters` (pydantic),
or `dev` for everything.

## Usage

```python
from xibalba_ontology import load_graph, load_shapes, validate, GuardrailViolation
from xibalba_ontology.adapters import agent_to_graph

graph = load_graph()                      # TBox + imported vocabularies
data = agent_to_graph({                   # pydantic model or plain dict
    "did": "did:integrity:" + "a" * 64,
    "display_name": "hermes",
    "tenant_id": "jacob-v-universe-org",
    "registration_state": "registered",
})

result = validate(data, "agent-registration")
print(result.conforms, result.messages())

validate(data, "agent-registration", raise_on_fail=True)  # -> GuardrailViolation
```

Shapes available (26): `agent-registration`, `authority-grant`, `action-proposal`,
`span`, `receipt`, `ais`, `fleet-projection`, `contact-submission`,
`clinical-encounter`, `memory-record`, `memory-share`, `otel-span`,
`scope-identity`, `namespace-scope`, `erc8004-binding`, `identity`, `tenant`,
`host`, `policy-pack`, `control-zone`, `agent-activity`, `memory-source`,
`clinical-record`, `immunity`, `trade-order`, `compliance`.

ASK preconditions (10, behind `guard()`): `agent-registered`,
`agent-owns-namespace`, `action-authorized`, `zone-permits-action`,
`receipt-anchored`, `consent-active`, `bundle-active`,
`order-risk-within-limit`, `control-mapped`, `memory-readable`.

### The action gate (PreToolUse)

Shape checks well-formedness. Authorization is a fact about the graph, so it
is checked by ASK preconditions — behind one `guard()` decision envelope that
runs shape first, then truth, cheapest-first, and fails closed on any error:

```python
from xibalba_ontology import guard
from xibalba_ontology.adapters import proposal_to_graph, proposal_uri

payload = {
    "proposal_id": "p1",
    "agent_did": "did:integrity:" + "a" * 64,
    "tenant_id": "jacob-v-universe-org",
    "action_class": "execute",
    "target": "https://ontology.xibalba.solutions/instances#order/42",
    "intent_hash": "c" * 64,
}
graph = proposal_to_graph(payload)   # merge grants / zone / membership triples in

decision = guard(
    graph,
    shape="action-proposal",
    preconditions=["agent-registered", "action-authorized", "zone-permits-action"],
    bindings={"proposal": proposal_uri(payload)},
    now="2026-12-14T04:00:00Z",        # explicit clock: replays stay reproducible
)
if not decision.allowed:
    return JSONResponse(decision.to_dict(), status_code=422)
```

`action-authorized` requires an unrevoked, unexpired grant in the agent's
tenant whose action-rank covers the proposal. `zone-permits-action` caps the
proposal by the oracle-computed control zone. **Escalate is exempt from both
rank tests**: a demoted agent must always be able to hand the decision to a
human, and an escalate proposal must set `requiresHumanApproval true` (shape
enforced). The policy stage itself (the signed BCC pack in `bcc_middleware`)
is deliberately not reimplemented here — `guard()` authorizes the proposal,
then the pack decides.

## Layout

```
xibalba_ontology/
  ontology/integrity-core.ttl    TBox: xb: classes, properties, map to real artifacts
  ontology/scope.ttl             subject/identity/principal/instance, account, namespace scope
  ontology/memory.ttl            memory sources/records, five axes, shares
  ontology/telemetry.ttl         session/run/turn/step, OTel span vs execution span
  ontology/clinical.ttl          FHIR-aligned clinical records (pca-os)
  ontology/immunity.ttl          Shield mesh: descriptors, antibodies, bundles
  ontology/trading.ttl           quant: portfolios, orders (proposals), positions, trades
  ontology/compliance.ttl        frameworks, controls, mappings, findings, evidence reports
  ontology/imports.ttl           FOAF, PROV-O, SKOS, schema.org, ODRL (manifest, not fetched)
  shapes/*.shacl.ttl             deterministic gates
  queries/*.rq                   ASK preconditions + fleet parity
  context/integrity.jsonld       JSON-LD @context for application/ld+json
  adapters/pydantic_rdf.py       existing models -> triples, no rewrite
```

## The vocabulary, in one table

| Class | Superclass | Surface meaning |
|---|---|---|
| `xb:Agent` | `prov:Agent`, `foaf:Agent` | any actor in the fleet |
| `xb:Operator` | `xb:HumanAgent` | the accountable principal who controls agents |
| `xb:Account` | `prov:Entity` | authenticated user-API identity administering tenants |
| `xb:HumanAgent` | `foaf:Person` | a person (disjoint from software) |
| `xb:SoftwareAgent` | `prov:SoftwareAgent` | an autonomous runtime |
| `xb:Device` | `xb:SoftwareAgent` | a telemetry shipper acting for a human |
| `xb:Tenant` | `foaf:Organization` | organizational boundary |
| `xb:Span` | `prov:Activity` | one signed execution span |
| `xb:Receipt` | `prov:Entity` | bilateral evidence, anchored or pending |
| `xb:PolicyPack` | `odrl:Policy` | `packs/{base,bcc,hipaa}` |
| `xb:FleetMembership` | `prov:Entity` | **reified** agent↔tenant relation with state |
| `xb:AisScore` | — | grounding/compliance/sacrifice/entropy dimensions |
| `xb:ContactSubmission` | `schema:Message` | unified contact form payload |
| `xb:ActionProposal` | `prov:Plan` | PreToolUse claim: one agent, one class, one target |
| `xb:AuthorityGrant` | `prov:Entity` | delegated permission, tenant-scoped, expiry mandatory |
| `xb:ControlZone` | `prov:Entity` | oracle green/yellow/red ceiling over action classes |
| `xb:Host` | `prov:Entity` | an endpoint machine agents run on (workstation, kiosk, cloud node) |
| `xb:DedicatedLocal` / `xb:SharedCloud` | `xb:DeploymentScope` | one instance per endpoint vs one fleet-wide instance (`shield.cloud`) |
| `xb:Erc8004Identity` | `xb:Identity` | on-chain passport credential bound to one subject |
| `xb:Subject` / `xb:Identity` / `xb:Principal` / `xb:AgentInstance` | `prov:Agent`/`prov:Entity` | durable actor / credential / authority / one running process (v0.6 split) |
| `xb:Patient`, `xb:Encounter`, `xb:Condition`, `xb:Observation`, `xb:MedicationRequest`, ... | `xb:Person`/`prov:Activity`/`prov:Entity` | FHIR-aligned clinical records (clinical.ttl) |
| `xb:Antibody`, `xb:BehaviorDescriptor`, `xb:ImmunityBundle`, `xb:BundleRule` | `xb:EpisodicMemory`/`prov:Entity` | Shield mesh herd immunity, content-free (immunity.ttl) |
| `xb:Order` (⊑ `xb:ActionProposal`), `xb:Position`, `xb:Trade`, `xb:Portfolio` | `xb:ActionProposal`/`prov:Entity` | quant trading under the same pre-execution gate (trading.ttl) |
| `xb:Control`, `xb:ControlMapping`, `xb:ComplianceFinding`, `xb:EvidenceReport` | `skos:Concept`/`prov:Entity` | compliance frameworks + reason-code mapping (compliance.ttl) |

Placement is first-class because Shield is a device security platform: a
local enforcer is minted on its endpoint (`xb:runsOn` the host, `xb:DedicatedLocal`,
one `xb:FleetMembership`), while `shield.cloud` is `xb:SharedCloud` — one agent
holding a membership in every tenant it serves. "Agents associated with my
account" is therefore the `account-fleet.rq` query bound to the signed-in
account's tenant: the shared cloud appears in each served tenant's fleet, a
dedicated local appears only under its own endpoint's tenant, and an agent
with no membership in the tenant never appears. There is no per-UI roster to
drift — every surface projects the same memberships.

Identity is a **functional** property: an agent has exactly one `xb:currentDid`
(mirroring its active credential's `xb:identityDid`), one of two forms -- the
durable v2 subject `did:integrity:agent:<26 base32>` or the legacy v1
key-derived `did:integrity:<64 hex>` -- with `xb:didClass`
(`xb:DidClassSubject`/`xb:DidClassKey`) saying which trust model applies.
An `xb:Agent` is itself an `xb:Subject`; its credential proves the agent node.
That single constraint is what makes fleet parity provable instead of
aspirational.

Control is separate from membership: `xb:controlledBy` (Agent → Principal) is
the authority relation, and `xb:FleetMembership` (`xb:memberOf`) is the ONLY
agent↔tenant relation -- where it serves. "Operator" is a tenant-scoped role
(`xb:OperatorRole` via `xb:AccountMembership`), not an identity class. A shared cloud agent can be a member of
many tenants while being controlled by exactly one operator, and
`operator-fleet.rq` vs `account-fleet.rq` keeps those two questions apart.

The ERC-8004 passport is a **credential, not an identity**: `xb:Erc8004Identity`
is an `xb:Identity` bound to its owner by `xb:hasSubject`, and is unique only as
`(xb:erc8004Registry, xb:chainId, xb:erc8004TokenId)`. A token can transfer, a
registry can migrate, and one agent can hold passports on several chains, so
nothing keys the fleet by token id. `agent-erc8004.rq` lists a subject's
passports with their binding state.

## Guardrail mapping

| Layer | Technology | Question |
|---|---|---|
| syntax | Pydantic (in consumer repos) | is it well-formed? |
| graph shape | SHACL | does it match the required shape? |
| ground truth | SPARQL ASK | is it true in this graph? |
| policy | ODRL + SHACL-SPARQL | what rule applies? |
| lineage | PROV-O | who did it, from what, when? |

See [docs/guardrails.md](docs/guardrails.md) for the normative mapping, the BCC
disambiguation (Bounded Context Constraints, not "Behavioral Commitment
Chain"), and why enforceable rules are SHACL-SPARQL rather than SWRL.

## Status

- `v0.8.0` — **breaking cleanup + domain modules.** Removed every deprecated
  alias: `xb:did`, `xb:withinTenant`, `xb:controls`, `xb:accountOf`,
  `xb:ownedByOperator`, the `xb:Operator` class, bare state individuals
  (`xb:Registered`, `xb:Anchored`, ...), `xb:SubjectId`/`xb:LegacyKeyId`,
  and `xb:MemoryDocument`. Canonical replacements: `xb:currentDid`/
  `xb:identityDid`, `xb:FleetMembership` only, `xb:controlledBy`,
  `xb:AccountMembership`, `xb:represents`, `xb:OperatorRole`,
  `<StateClass><Value>` individuals, `xb:MemorySource`/`xb:MemoryRecord`.
  `xb:HumanAgent ⊑ xb:Person` links the two person models; new disjointness
  axioms (Identity⊥Subject, Tenant⊥Agent, Host⊥Agent, OtelSpan⊥Span) and
  `owl:hasKey` on the ERC-8004 composite. Eleven new shapes (`identity`,
  `tenant`, `host`, `policy-pack`, `control-zone`, `agent-activity`,
  `memory-source`, `clinical-record`, `immunity`, `trade-order`,
  `compliance`), five new ASK preconditions (`consent-active`,
  `bundle-active`, `order-risk-within-limit`, `control-mapped`,
  `memory-readable`), complete JSON-LD @context (every defined term, with a
  completeness test), domain adapters for identity/ERC-8004/account/memory/
  AIS/clinical/immunity/trading/compliance/telemetry, deterministic
  `ontology_version()`, and four new TBox modules: `clinical.ttl`
  (FHIR-aligned), `immunity.ttl` (Shield mesh), `trading.ttl` (quant,
  `xb:riskFraction` 5% boundary), `compliance.ttl` (evidence-export Phase B).
  `load_graph()` docstrings now state honestly that `owl:imports` IRIs are a
  manifest and are not fetched at runtime. Tag `v0.8.0` is the release pin
  for consumers (supersedes raw-SHA pinning of `06f5f56`).
- `v0.7.0` — ERC-8004 passports as credentials: `xb:Erc8004Identity` under
  `xb:Identity`, `(registry, chainId, tokenId)` as the composite key,
  `xb:bindingState` (`Verified`/`Pending`/`Revoked`), owner/wallet/registration
  digest, the `erc8004-binding` closed shape (a verified binding must state
  `xb:verifiedAt`) and `agent-erc8004.rq`.
- `v0.5.0` — control and evidence: dual DID forms (`SubjectId`/`LegacyKeyId`),
  `xb:Operator` + `xb:controls` separated from `xb:withinTenant`,
  `xb:Account`, harness/role classification, `xb:synthetic`, observed
  `xb:livenessState`, and `xb:assertedBy` on every membership (with the
  synthetic-vs-oracle gate and `operator-fleet.rq`).
- `v0.3.0` — account fleet projection: `xb:Host`, `xb:runsOn`,
  `xb:deploymentScope` (`DedicatedLocal`/`SharedCloud`), and the
  `account-fleet.rq` SELECT that binds a tenant to exactly its member agents.
- `v0.2.0` — authority/action gate: `xb:ActionProposal`, `xb:AuthorityGrant`,
  `xb:ControlZone` with action ranks; nine shapes; `action-authorized` and
  `zone-permits-action` ASK preconditions behind `guard()` (shape → truth,
  fail-closed, explicit-clock).
- `v0.1.0` — TBox, seven shapes, four queries, adapters, CI.
- Phase 1 (read-only JSON-LD on live endpoints) is consumer-side work and
  intentionally not enabled here.
- Phase 3 will emit `prov:`/`xb:` triples into embedded pyoxigraph.

## Consuming this ontology

This package is the single vocabulary source for all five Integrity
Protocol repositories. Consumers pin releases **by Git tag, never by raw
SHA** of an unmerged branch:

```toml
[tool.uv.sources]
xibalba-ontology = { git = "https://github.com/XibalbaTechSol/xibalba-ontology", rev = "v0.8.0", extras = ["shacl"] }
```

Current release: **v0.8.0** (see Status above). Breaking changes ship only
in major-minor tags, and deprecated aliases must name the release that
removes them.

Consumers keep their own pydantic models and project payloads to triples
through `xibalba_ontology.adapters` (`agent_to_graph`,
`membership_to_graph`, `erc8004_to_graph`, `encounter_to_graph`,
`antibody_to_graph`, `order_to_graph`, `policy_pack_to_graph`, …) — do not
hand-build `xb:` triples outside the adapter layer, and do not mint new
`xb:` terms downstream; propose vocabulary changes here first. One error
type, `GuardrailViolation`, carries a machine-readable `to_dict()` envelope.

`https://ontology.xibalba.solutions/` (the namespace host) [PLANNED] is
specified in [docs/ontology/NAMESPACE.md](docs/ontology/NAMESPACE.md) but
currently has no DNS record, so the IRIs are identifiers, not
dereferenceable URLs. Distribution is the tagged package; `load_graph()`
never fetches `owl:imports` IRIs at runtime. Validate against the tagged
package locally until the host is live; once it serves the namespace,
validate the deployed host first. Protocol-side explainers:
[integrity-core wiki — Ontology](https://github.com/XibalbaTechSol/integrity-core/blob/main/docs/wiki/concepts/ontology.md)
and
[xibalba-shield wiki — Ontology](https://github.com/XibalbaTechSol/xibalba-shield/blob/main/docs/wiki/concepts/ontology.md).

## References

Gruber, T. (1993) *A Translation Approach to Portable Ontology Specifications*.
W3C SHACL, PROV-O, SKOS, ODRL, FOAF, schema.org. Coyle, F. *Ontologies as
Guardrails for Agents* (AI Engineer, 2026).
