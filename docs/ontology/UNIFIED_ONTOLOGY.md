# Unified Agent Memory & Telemetry Ontology

Version: 0.6.0
Namespace: `https://ontology.xibalba.solutions/ns#` (`xb:`)
Status: canonical. Supersedes the memory and trace vocabulary in v0.3.0, the
fleet/control axis in §9 (v0.5), and the single-slot identity model with the
subject/identity/principal/instance split in §10 (v0.6).

## 1. Why this document exists

Three models were in play at once:

1. **The protocol ontology** (`xibalba-ontology` v0.3.0) - identity, tenancy,
   authority, evidence, governance, and two memory classes.
2. **The Super-Cortex claim model** - `epistemic_class` and `lifecycle_status`,
   plus a second, overlapping `kind` enum (`fact | preference | goal | decision |
   rule | event`).
3. **The MongoDB agent-memory architecture** - short-term memory, four long-term
   types (semantic, episodic, procedural, taxonomic), asynchronous extraction,
   and `ADD` / `UPDATE` / `REINFORCE` reconciliation.

They are not competing ontologies. They describe different axes of the same
record, and the names collided. This document fixes one vocabulary.

## 2. The five axes

Every durable memory record has exactly one value on axes B, C and D, at most
one interval on E, and exactly one memory shape on A.

| Axis | Field | Values | Question it answers |
|---|---|---|---|
| A. Memory type | `rdf:type` (`memory_type` in MongoDB) | semantic, episodic, procedural, taxonomic, thought | What shape is it, and how is it retrieved? |
| B. Epistemic class | `xb:epistemicClass` | fact, inference, assumption, belief, goal, observation, rule, decision | What is the warrant for the claim? |
| C. Lifecycle | `xb:lifecycleStatus` | active, superseded, contradicted, quarantined, forgotten | What happened to it? |
| D. Visibility | `xb:visibilityScope` | private, namespace, tenant, shared, public | Who may read it? |
| E. Bitemporal | `xb:hasBitemporalInterval` | validFrom/validUntil, txFrom/txTo | When was it true, and when did we know? |

**The rule that keeps them separate:** memory type describes shape and
retrieval. It never grants authority and never widens visibility. A taxonomic
memory is shared because an `xb:MemoryShare` says so, not because the type is
called taxonomic.

### Defaults, not equivalences

| Memory type | Default epistemic class | Default visibility |
|---|---|---|
| semantic | fact | private |
| episodic | observation or decision | private |
| procedural | rule | namespace |
| taxonomic | rule or inference | tenant |
| thought | inference | private |

A semantic memory can be a belief. An episodic memory can contain facts. The
defaults are extraction hints, not constraints.

### Legacy `kind` collapse

Super-Cortex's engine `kind` enum is deprecated in favour of
`epistemic_class`:

```text
preference -> belief
event      -> observation
fact, goal, decision, rule -> unchanged
```

## 3. Class tree

```text
xb:Subject                      # durable actor, not derived from a key
  xb:Agent
    xb:HumanAgent
    xb:SoftwareAgent
      xb:Device
  xb:Person
  xb:Organization
  xb:ServiceAccount
xb:Identity                     # rotating credential
xb:Principal                    # authority holder
xb:AgentInstance                # one running process on one host
xb:Tenant
xb:Account                      # a login, not a tenant
xb:AccountMembership            # role scoped to one tenant
xb:Workspace                    # narrows a tenant, never widens it

xb:MemoryNamespace
xb:MemorySource                 # raw document, chunk, turn, span
xb:MemoryRecord                 # extracted knowledge
  xb:SemanticMemory
  xb:EpisodicMemory
  xb:ProceduralMemory
  xb:TaxonomicMemory
  xb:Thought
xb:MemoryShare

xb:EpistemicClass               # 8 named individuals
xb:LifecycleStatus              # 5 named individuals
xb:VisibilityScope              # 5 named individuals
xb:BitemporalInterval

xb:ExecutionSpan                # signed evidence; equivalent to the legacy xb:Span
xb:OtelSpan                     # telemetry; attributes are untrusted
xb:AgentSession
xb:AgentRun
xb:Turn
xb:StepKind                     # 8 named individuals
```

### Evidence is not telemetry

- `xb:ExecutionSpan` is signed, intent-bound, and governed by a policy pack.
- `xb:OtelSpan` is observability data. Its attributes are attacker-controlled
  input. It is `owl:disjointWith xb:ActionProposal`, and the OTel shape refuses
  a node that is both.
- `xb:correlatesWith` links a telemetry span to the execution span it observed.
  Correlation is not equivalence.

## 4. Storage mapping

| MongoDB field | RDF |
|---|---|
| `memory_type` | `rdf:type xb:SemanticMemory` (denormalized for indexes) |
| `epistemic_class` | `xb:epistemicClass` |
| `lifecycle_status` | `xb:lifecycleStatus` |
| `visibility` | `xb:visibilityScope` |
| `tenant_id` | `xb:ownedBy` (Tenant) |
| `namespace_id` | `xb:inNamespace` (MemoryNamespace) |
| `owner_agent_id` | `prov:wasAttributedTo` |
| `content_hash` | `xb:contentHash` |
| `bitemporal` | `xb:hasBitemporalInterval` |
| `provenance.doc_id` | `xb:derivedFrom xb:MemorySource` |
| `supersedes_id` | `xb:supersedes` |

`xb:withinTenant` stays reserved for agents. Memory records use `xb:ownedBy`
so RDFS reasoning cannot infer that a memory is an Agent.

Embeddings, model keys, index names, and collection names are operational
metadata and stay out of the ontology.

## 5. Containment

The visibility ladder is ordered:

```text
private -> namespace -> tenant -> shared -> public
```

- `private` is the default.
- `shared` requires an unexpired `xb:MemoryShare` with a recipient, grantor,
  purpose, and mandatory expiry.
- Sharing never moves or copies a record.
- A memory share is validated by `memory-share.shacl.ttl`; a record is
  validated by `memory-record.shacl.ttl`.

## 6. Module layout

```text
xibalba_ontology/ontology/
  integrity-core.ttl   # header + actors, identity, execution, governance, clinical
  identity_v06.ttl     # subject/identity/principal/instance, account memberships, workspaces
  memory.ttl           # memory sources/records, four types + thought, five axes, shares
  telemetry.ttl        # session/run/turn/step, OTel span, step kinds, evidence correlation
  imports.ttl          # external vocabularies
```

`load_graph()` parses every `.ttl` in the directory and merges them, so module
boundaries are editorial, not semantic.

## 7. Naming and deprecation

- Classes are `CamelCase`; properties are `lowerCamel`; named individuals are
  `<StateClass><Value>` (`xb:AnchorStatePending`, `xb:VisibilityPrivate`).
- `xb:MemoryDocument` is deprecated: it now means the raw source and is
  equivalent to `xb:MemorySource`. Extracted knowledge is `xb:MemoryRecord`.
- `xb:Pending`, `xb:Failed`, `xb:Anchored`, `xb:Registered`,
  `xb:PendingVerification`, and `xb:Expired` remain as deprecated
  `owl:sameAs` aliases for one release.
- Deleting a term is a major version. Deprecating is a minor version.

## 8. Archive

The v0.3.0 single-file ontology is snapshotted at
`docs/ontology/archive/integrity-core-v0.3.0.ttl`. It is outside the package
ontology directory, so `load_graph()` never parses it.

## 9. Fleet, account and control (v0.5)

The memory axes above describe what an agent *knows*. This section describes
who an agent *is* and whose authority it acts under, because the four UIs
disagreed about exactly that.

### Identity has two trust models, one slot

| Form | Example | Meaning |
|---|---|---|
| `xb:SubjectId` | `did:integrity:agent:g6r7tjfcwabqa4wgt6w5gdgxtu` | durable logical agent; not derived from a key; survives rotation |
| `xb:LegacyKeyId` | `did:integrity:<64 hex>` | v1 key pointer, `sha256(pubkey)`; cannot survive rotation |

`xb:did` stays functional (one DID per agent). `xb:didClass` states which form it
is, so a legacy identifier is displayed honestly instead of being promoted
to a subject. Rejecting one form would reject half the real fleet.

> Superseded in v0.6 by §10: the DID belongs to the active `xb:Identity`, the
> agent mirrors it with `xb:currentDid`, and `xb:did` is deprecated.

### Control is not membership

```text
xb:Operator --xb:controls--> xb:Agent --xb:withinTenant--> xb:Tenant
                                  ^                             ^
                                  |                             |
                        xb:memberAgent                 xb:memberOf
                                  \---- xb:FleetMembership ----/
```

- `xb:controls` answers "whose fleet is this?" and is functional per agent.
- `xb:withinTenant` / `xb:memberOf` answer "where does it serve?" and are many.
- A shared cloud agent (`xb:SharedCloud`) is a member of every tenant it
  serves but is controlled by one operator.
- `account-fleet.rq` is bound to a tenant; `operator-fleet.rq` is bound to an
  operator. Neither query may be used to answer the other's question.

`xb:Account` is the authenticated user identity; `xb:accountOf` links it to
the tenants it administers. An account is not a tenant.

> Superseded in v0.6 by §10: `xb:controls` and `xb:accountOf` are deprecated.
> Control is the non-functional `xb:controlledBy`, and an account's tenant roles
> are `xb:AccountMembership` rows.

### Classification and honest state

| Property | Values | Rule |
|---|---|---|
| `xb:harness` | antigravity, claude code, codex, hermes, daemon, custom | how it runs |
| `xb:agentRole` | orchestrator, engineering harness, endpoint enforcer, cloud reasoner, domain agent, quant agent | what it is for; grants nothing |
| `xb:deploymentScope` | `DedicatedLocal`, `SharedCloud` | where it runs |
| `xb:synthetic` | boolean | demo persona, never presented as real |
| `xb:livenessState` | active, idle, enforcing, quarantined, unknown | observed only; absence is unknown |
| `xb:assertedBy` | local-control-plane, oracle-directory, shield-store, cortex-roster, userapi-ownership | why this membership exists |

`xb:assertedBy` is mandatory on every membership: a roster row without a
source is indistinguishable from a hardcoded constant, which is how the
console ended up showing stale DIDs. `xb:observedOn` names the UI surface;
`xb:assertedBy` names the evidence. A synthetic agent asserted by the oracle
directory is a SHACL violation, not a display preference.

### Local control plane mapping

| `~/.integrity/agents.json` field | RDF |
|---|---|
| entry key / `handle` | `xb:handle` (aliases collapse onto one DID) |
| `did` | `xb:did` + `xb:didClass` |
| `name` | `xb:displayName` |
| `kind` | `xb:agentClass` |
| `profile_root` | `xb:runsOn` → `xb:Host` |
| `registered` / `oracle_registered` | membership `xb:registrationState` |
| `erc8004_token_id` | stays outside the ontology (operational metadata) |

Entries are deduplicated by DID, never by entry key: the same agent appears
under `agy` and `xibalba.agy` today, and a roster keyed by name would list it
twice.

## 10. Subject, identity, principal and instance (v0.6)

Section 9 put five different questions into one graph. v0.6 separates them and
forbids inferring one from another:

| Question | Class |
|---|---|
| who is the durable actor? | `xb:Subject` |
| what proves it right now? | `xb:Identity` |
| where does it serve? | `xb:FleetMembership` → `xb:Tenant` |
| under whose authority? | `xb:Principal` |
| what is running? | `xb:AgentInstance` |

### Subject and credential

- `xb:Subject` is a durable actor, not derived from key material. `xb:Agent`,
  `xb:Person`, `xb:Organization` and `xb:ServiceAccount` are subjects.
- `xb:Identity` is a *credential*: `xb:hasSubject` (functional),
  `xb:identityDid` (functional), `xb:didClass`, `xb:keyAlgorithm`,
  `xb:publicKeyFingerprint`, and validity (`xb:validUntil`, `xb:revokedAt`).
- `xb:activeIdentity` is exactly one per subject, and `xb:currentDid` on the
  agent mirrors the active credential's DID. Rotation appends an identity and
  revokes the old one; history is never rewritten.
- A key DID (`did:integrity:<hex>`) is a credential pointer, never promoted to
  a subject. `xb:DidClassSubject` / `xb:DidClassKey` alias the old names for one
  release.

### Principal, control and delegation

- `xb:Principal` is the authority holder: a person, an organization, or a
  service account.
- `xb:controlledBy` is deliberately **not functional**: a shared platform agent
  and an endpoint-owned agent can both be named, and jointly governed agents may
  name both.
- `xb:actsFor` is delegation, asserted only with an unexpired
  `xb:AuthorityGrant` whose tenant matches the membership.

### Instance is not identity

- `xb:AgentInstance` is one running process of a harness on one host:
  `xb:instanceOf` exactly one durable agent, `xb:runsOn` exactly one host, at
  most one `xb:deploymentScope`.
- It is `owl:disjointWith xb:Agent`. Many instances can realize one agent (the
  same `shield.local` on two machines), and an agent can move hosts without
  changing identity.

### Account and workspace

- `xb:Account` is a login and `xb:represents` exactly one `xb:Principal`. It is
  not the principal and not the tenant.
- `xb:AccountMembership` scopes a role to a tenant (`membershipAccount`,
  `membershipTenant`, `membershipRole`).
- `xb:Workspace` is an optional grouping *inside* one tenant and can only narrow
  it (`workspaceOf`).

### Invariants (enforced by `subject-identity` and `account-principal` shapes)

1. `xb:currentDid` equals the active identity's `xb:identityDid`.
2. A revoked or expired credential is never the active identity.
3. `xb:didClass` matches the DID form: `did:integrity:agent:` is a subject;
   anything else is a key pointer.
4. An instance names exactly one agent and exactly one host.
5. An account represents exactly one principal and is never typed as a tenant.
6. An account membership names an account, a tenant and a role.

### Migration and deprecations

`xb:did`, `xb:withinTenant`, `xb:controls`, `xb:accountOf`,
`xb:ownedByOperator` and `xb:Operator` are deprecated with one release of
overlap. `xb:FleetMembership` is the only agent-to-tenant relation, an account's
tenant roles are `xb:AccountMembership`, and an operator is `xb:OperatorRole`,
not an identity class.

Module: `xibalba_ontology/ontology/identity_v06.ttl`, merged into the same `xb:`
graph by `load_graph()`.
