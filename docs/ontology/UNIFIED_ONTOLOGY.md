# Unified Agent Memory & Telemetry Ontology

Version: 0.7.0
Namespace: `https://ontology.xibalba.solutions/ns#` (`xb:`)
Status: canonical. Supersedes the memory and trace vocabulary in v0.3.0, the
fleet/control axis in §9 (v0.5), the single-slot identity model with the
subject/identity/principal/instance split in §10 (v0.6), and — in v0.8 (§12) —
every deprecated alias those sections carried.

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

Agents have no direct tenant edge since v0.8 (tenancy is `xb:FleetMembership`). Memory records use `xb:ownedBy`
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
  integrity-core.ttl   # header + actors, execution, fleet membership, placement, AIS, authority/gate
  scope.ttl            # subject/identity/principal/instance, account memberships, workspaces, DID classes, ERC-8004
  memory.ttl           # memory sources/records, four types + thought, five axes, shares
  telemetry.ttl        # session/run/turn/step, OTel span, step kinds, evidence correlation
  clinical.ttl         # FHIR-aligned clinical records (pca-os) -- §12
  immunity.ttl         # Shield mesh descriptors/antibodies/bundles -- §12
  trading.ttl          # quant portfolios/orders/positions/trades -- §12
  compliance.ttl       # frameworks/controls/mappings/findings/reports -- §12
  imports.ttl          # external vocabulary manifest (declared, not fetched)
```

`load_graph()` parses every `.ttl` in the directory and merges them, so module
boundaries are editorial, not semantic.

## 7. Naming and deprecation

- Classes are `CamelCase`; properties are `lowerCamel`; named individuals are
  `<StateClass><Value>` (`xb:AnchorStatePending`, `xb:VisibilityPrivate`).
- `xb:MemoryDocument` was removed in v0.8. Raw material is `xb:MemorySource`;
  extracted knowledge is `xb:MemoryRecord`.
- All bare-name state aliases (`xb:Pending`, `xb:Anchored`, `xb:Registered`,
  ...) were removed in v0.8. Only `<StateClass><Value>` individuals exist.
- Deleting a term is a breaking release (v0.8 removed the v0.6 deprecations
  in one coordinated cleanup). Deprecating is a minor version, and a
  deprecation must name the release that removes it.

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

---

## 10. Tenant scope and agent identity, reimagined (v0.6 proposal)

Section 9 answers "whose fleet is this?" It does so by putting five different
questions in one graph: who the actor is, what credential proves it, where it
serves, who controls it, and what is running. Three concrete defects follow:

- `xb:controls` is functional and ranges over a human `xb:Operator`. A shared
  cloud service is controlled by an organization, and a jointly governed agent
  may have two controllers. Neither is expressible.
- `xb:runsOn` and `xb:deploymentScope` sit on the durable agent. A logical agent
  can have many instances (cloud replicas) or move hosts; a process property is
  being asserted of an identity.
- `xb:withinTenant` duplicates `xb:FleetMembership`. Two sources for the same
  fact is exactly the drift the fleet projection exists to prevent.

The proposal below keeps section 9's evidence (the local control plane fields,
the DID forms, the honest liveness states) and separates the questions.

### 10.1 Five questions, five nodes

| Question | Node | Relation |
|---|---|---|
| Who is the durable actor? | `xb:Subject` | `xb:hasSubject` |
| What credential proves it now? | `xb:Identity` | `xb:activeIdentity`, `xb:identityDid` |
| Where does it serve? | `xb:Tenant` | `xb:FleetMembership` |
| Under whose authority? | `xb:Principal` | `xb:controlledBy`, `xb:actsFor` |
| What is running? | `xb:AgentInstance` | `xb:instanceOf`, `xb:runsOn` |

**Independence rule:** no relation may be inferred from another. Membership is
not control. Control is not delegation. An instance is not an identity.

### 10.2 Scope chain

```text
xb:Organization              legal and billing entity
  └─ xb:Tenant              authorization and data boundary
       └─ xb:Workspace      optional operational grouping
            └─ xb:MemoryNamespace   data partition
                 └─ xb:MemoryRecord
```

- `xb:Tenant` is the only hard authorization boundary. A workspace narrows it;
  it never widens it.
- A namespace is owned by exactly one tenant (`xb:ownedBy`), optionally bound to
  one workspace (`xb:workspaceOf`) and one agent (`xb:boundAgent`).
- A record names exactly one namespace (`xb:inNamespace`). Its tenant is
  **derived** from the namespace, never independently asserted. SHACL: the
  record's `xb:ownedBy` must equal the namespace's `xb:ownedBy`.
- Cross-tenant reads require an `xb:MemoryShare`. There is no query that joins
  across tenants without one.

### 10.3 Identity is a subject plus a credential

```text
xb:Subject                    durable; not derived from a key
  xb:Person
  xb:Organization
  xb:ServiceAccount
  xb:SoftwareAgent
    xb:Agent
  xb:Device

xb:Identity                  key-bearing credential
  xb:identityDid             functional
  xb:didClass                DidClassSubject | DidClassKey
  xb:keyAlgorithm
  xb:publicKeyFingerprint
  xb:validFrom / xb:validUntil / xb:revokedAt

xb:Account                   authenticated login (Auth0 sub)
  xb:represents              exactly one xb:Principal
```

- A DID belongs to a **credential**, not to a person. `xb:identityDid` lives on
  `xb:Identity`; `xb:Agent` keeps `xb:currentDid` as a functional convenience,
  and SHACL requires it to equal the active identity's DID. `xb:did` on Agent is
  deprecated after one release.
- A subject may hold many identities over time. `xb:activeIdentity` is
  functional; `xb:hasIdentity` is not. Rotation appends a new identity and
  revokes the old one; history is never rewritten.
- `xb:didClass` describes the DID form, not the trustworthiness of the agent.
  `DidClassKey` is displayed as non-rotatable and is never promoted to a subject.
- `xb:Account` is a login, not a principal and not a tenant. It represents
  exactly one principal and may hold memberships in many tenants.
- `xb:Principal` is the authority-holding entity: `Person | Organization |
  ServiceAccount`. `Operator` is a **role** a person holds in a tenant
  (`xb:OperatorRole`), not a separate identity class.

### 10.4 Account principal and operator

| v0.5 | v0.6 |
|---|---|
| `xb:Operator rdfs:subClassOf xb:HumanAgent` | `xb:Person` + `xb:AccountMembership` with `xb:OperatorRole` |
| `xb:Account --xb:accountOf--> xb:Tenant` | `xb:AccountMembership` (account, tenant, role, state) |
| `xb:Account --xb:ownedByOperator--> xb:Operator` | `xb:Account --xb:represents--> xb:Principal` |

An account is how someone signs in. A principal is who they act for. A role is
what they may do in one tenant. Keeping these three separate is what stops
"agents associated with my account" from meaning "agents I do not own".

### 10.5 Membership, control and delegation are independent

```text
xb:Principal <--xb:controlledBy-- xb:Agent        (many; person or org)
xb:Principal <--xb:actsFor------ xb:Agent        (many; requires grant)
xb:Agent --xb:FleetMembership--> xb:Tenant        (many)
```

- `xb:controlledBy` is **not functional**. A shared cloud agent is controlled by
  the platform organization; a local enforcer by the endpoint owner; a jointly
  governed agent may name both. Each edge carries `xb:assertedBy`.
- `xb:actsFor` is delegation. It is asserted only with an unexpired
  `xb:AuthorityGrant` whose tenant matches the membership.
- `xb:FleetMembership` is the only agent↔tenant relation. `xb:withinTenant` is
  deprecated and must not be asserted.
- A `xb:SharedCloud` agent is a member of every tenant it serves, but does not
  thereby act for those tenants' users. Acting requires a grant.

### 10.6 Instances and execution

```text
xb:AgentInstance
  xb:instanceOf       -> xb:Agent       functional
  xb:runsOn           -> xb:Host        functional per instance
  xb:deploymentScope  -> DedicatedLocal | SharedCloud
  xb:startedAt / xb:endedAt

xb:AgentSession --xb:hostedOn--> xb:AgentInstance
xb:AgentRun --xb:inSession--> xb:AgentSession
xb:OtelSpan --xb:inRun--> xb:AgentRun
```

`xb:runsOn` and `xb:deploymentScope` move from `xb:Agent` to `xb:AgentInstance`.
An agent is a logical actor; an instance is a process. A shared service has many
instances; a laptop enforcer has one.

### 10.7 Namespace scope and containment

```text
xb:NamespaceScope
  xb:NamespaceAgentPrivate     only the bound agent
  xb:NamespaceWorkspace       agents in the workspace
  xb:NamespaceTenant          agents in the tenant
  xb:NamespaceSharedExternal  named recipients through a share
  xb:NamespacePublic          published deliberately
```

| Namespace scope | Effective record visibility | Required evidence |
|---|---|---|
| AgentPrivate | private | bound agent only |
| Workspace | namespace | workspace membership |
| Tenant | tenant | tenant membership |
| SharedExternal | shared | unexpired `xb:MemoryShare` |
| Public | public | `xb:PublicationRecord` |

- A record's `xb:visibilityScope` is **derived** from its namespace and grants.
  An agent may not self-assert `shared` or `public`.
- `xb:MemoryShare` names one memory or one namespace, one recipient (tenant or
  agent), one grantor, a purpose, and a mandatory expiry.
- Sharing never moves or copies data and never widens the recipient's tenant
  boundary.

### 10.8 Invariants (SHACL)

1. `xb:currentDid` functional; `xb:didClass` exactly one per identity.
2. `xb:activeIdentity` exactly one per agent, unexpired and unrevoked.
3. `xb:FleetMembership` unique per (agent, tenant); `xb:assertedBy` required.
4. Every `xb:controlledBy` edge carries `xb:assertedBy`; none is inferred from
   membership.
5. `xb:actsFor` requires a matching unexpired `xb:AuthorityGrant`.
6. `xb:MemoryRecord` exactly one `xb:inNamespace`; `xb:ownedBy` equals the
   namespace's owner.
7. `xb:NamespaceSharedExternal` requires at least one unexpired `xb:MemoryShare`.
8. `xb:NamespacePublic` requires `xb:PublicationRecord`; public memory is
   discouraged (see 10.12).
9. `xb:OtelSpan` is never an `xb:ActionProposal`.
10. `xb:Synthetic` agents are labelled and excluded from operator-fleet queries.

### 10.9 Query contracts

| Query | Bound to | Answers |
|---|---|---|
| `account-fleet.rq` | account's tenant memberships | which agents serve my tenants |
| `operator-fleet.rq` | principal | which agents I control |
| `agent-namespaces.rq` | agent | which namespaces I may write |
| `memory-readable-by.rq` | agent | which records I may read |

Never use one query to answer another's question.

### 10.10 Migration from v0.5

| v0.5 | v0.6 |
|---|---|
| `xb:withinTenant` on Agent | deprecated; backfill from `FleetMembership`, then remove |
| `xb:controls` (functional, Operator) | `xb:controlledBy` (many, Principal) |
| `xb:Operator` class | `xb:Person` + `xb:OperatorRole` |
| `xb:Account --xb:accountOf--> Tenant` | `xb:AccountMembership` with role |
| `xb:runsOn` on Agent | move to `xb:AgentInstance` |
| `xb:deploymentScope` on Agent | move to `xb:AgentInstance` |
| `xb:SubjectId` / `xb:LegacyKeyId` | `xb:DidClassSubject` / `xb:DidClassKey` |
| `xb:did` on Agent | `xb:identityDid` on Identity; `xb:currentDid` on Agent |

### 10.11 TTL delta

- New module `scope.ttl` imported by `integrity-core.ttl`: Subject/Principal,
  Identity, Account, AccountMembership, Workspace, AgentInstance, NamespaceScope,
  Role and the properties above.
- New shapes `scope-identity.shacl.ttl` and `namespace-scope.shacl.ttl`.
- Query changes: replace `operator-fleet.rq`, add `agent-namespaces.rq` and
  `memory-readable-by.rq`.
- Version bump to 0.6.0; v0.5 terms remain as deprecated aliases for one
  release.

### 10.12 Open decisions

1. **Workspace now or later?** Recommended now, as optional: it is the only
   place a team can share without exposing a whole tenant.
2. **Is a tenant one customer organization or one environment?** Recommended:
   customer organization. Environments are separate databases or clusters.
3. **Does public memory exist?** Recommended no: publish derived artifacts,
   never raw memory.
4. **Joint control?** Recommended yes, with `xb:assertedBy` on every controller
   edge.

## 11. ERC-8004 passports (v0.7)

ERC-8004 is an on-chain agent registry: an identity registry mints a passport
token and reputation/validation registries attach feedback. It is a credential
system, not an identity system.

### 11.1 The passport is an Identity

```text
xb:Subject (durable)
   ^
   | xb:hasSubject (functional)
xb:Erc8004Identity -- an xb:Identity
   xb:erc8004Registry  "0x..."   \
   xb:chainId          84532      > composite uniqueness
   xb:erc8004TokenId   10774     /
   xb:bindingState     xb:BindingVerified
   xb:verifiedAt       ...
   xb:nftOwner / xb:agentWallet / xb:registrationUri / xb:registrationSha256
```

A subject may hold many passports (one per chain or registry); a passport proves
exactly one subject. `xb:nftOwner` is custody of the token, not the subject, and
`xb:Erc8004Identity` is `owl:disjointWith xb:Subject`.

### 11.2 Rules

- Never key a fleet, namespace or grant by token id: the token is transferable.
- A token id is meaningless without its registry and chain.
- `xb:registrationSha256` pins what was verified at a mutable URI.
- Binding state is returned, not filtered: a revoked passport is evidence of a
  past binding, not a reason to hide the row.
- Reputation and validation feedback are attestations (`xb:AisScore`,
  `xb:Receipt`), not identity; they are not folded into the passport node.

### 11.3 TTL delta

- `scope.ttl`: `xb:Erc8004Identity`, ten properties, and the `xb:BindingState`
  individuals `BindingVerified` / `BindingPending` / `BindingRevoked`.
- New shape `shapes/erc8004-binding.shacl.ttl`; new query
  `queries/agent-erc8004.rq`.
- Version bump to 0.7.0.


## 12. Breaking cleanup and domain modules (v0.8)

### 12.1 Removed vocabulary (breaking)

v0.8 deletes every term §9/§10 deprecated "for one release". Consumers were
updated in the same effort; there is no compatibility shim.

| Removed | Canonical replacement |
|---|---|
| `xb:did` | `xb:identityDid` on the credential; `xb:currentDid` mirrors it on the agent |
| `xb:withinTenant` | `xb:FleetMembership` (`xb:memberOf`) — the only agent↔tenant relation |
| `xb:controls` (functional, Operator→Agent) | `xb:controlledBy` (Agent→Principal, non-functional) |
| `xb:accountOf`, `xb:ownedByOperator` | `xb:AccountMembership`, `xb:represents` |
| `xb:Operator` (class) | `xb:OperatorRole` held via `xb:AccountMembership` |
| `xb:Registered`/`PendingVerification`/`Expired` | `xb:RegistrationState*` |
| `xb:Anchored`/`Pending`/`Failed` | `xb:AnchorState*` |
| `xb:SubjectId`/`xb:LegacyKeyId` | `xb:DidClassSubject`/`xb:DidClassKey` |
| `xb:MemoryDocument` | `xb:MemorySource` (raw) / `xb:MemoryRecord` (extracted) |

Person modelling is linked, not duplicated: `xb:HumanAgent ⊑ xb:Person`
(a person acting as an agent), `Person ⊑ Subject, Principal, foaf:Person`,
both disjoint from `xb:SoftwareAgent`. An `xb:Agent` **is** its `xb:Subject`
— never mint a separate subject node for an agent; the active credential's
`xb:hasSubject` points at the agent node (the v0.6 shape that required
`hasSubject` on the Agent node was backwards and is fixed).

New axioms: `xb:Identity` disjoint `xb:Subject`/`xb:Principal`;
`xb:Tenant` and `xb:Host` disjoint `xb:Agent`; `xb:OtelSpan` disjoint
`xb:Span`/`xb:ExecutionSpan`; `owl:hasKey (erc8004Registry chainId
erc8004TokenId)` on `xb:Erc8004Identity` (enforced in-graph by the
duplicate-binding SHACL-SPARQL constraint).

### 12.2 Coverage completed

- Eleven new shapes: `identity`, `tenant`, `host`, `policy-pack`,
  `control-zone`, `agent-activity`, `memory-source`, `clinical-record`,
  `immunity`, `trade-order`, `compliance` (26 total).
- Five new ASK preconditions: `consent-active`, `bundle-active`,
  `order-risk-within-limit`, `control-mapped`, `memory-readable`
  (10 total; time-sensitive ones take explicit `$now`).
- JSON-LD `@context` regenerated over the whole TBox; a completeness test
  fails if any defined term is missing (except `xb:startedAt`/`xb:endedAt`,
  whose keys carry the `prov:` time aliases).
- Adapters (`adapters/domain_rdf.py`) for identity, ERC-8004, account,
  memory, AIS, clinical, immunity, trading, compliance and telemetry —
  replacing per-consumer graph builders.
- `load_graph()` honestly documents that `owl:imports` is a manifest of
  declared IRIs, not fetched at runtime; `ontology_version()` reads the
  core ontology IRI deterministically. The namespace IRI hosting itself
  (DNS + static serving of these files) is specified in
  `docs/ontology/NAMESPACE.md` — an ops action, not a code property.

### 12.3 Domain modules

- `clinical.ttl` — FHIR R5-aligned classes for pca-os (Patient,
  Practitioner, Encounter, Consent+status, Condition, Observation incl.
  WoundAssessment, MedicationRequest, AllergyIntolerance, CarePlan,
  ClinicalNote (SOAP), AdvanceDirective, ServiceRequest, EligibilityCheck,
  ElectronicVisitVerification, ClinicalIncident). String enums mirror the
  pydantic models, which remain the field authority.
- `immunity.ttl` — Shield mesh: content-free `BehaviorDescriptor`
  (behavior/capability/target/lineage vocabularies), `Antibody`
  (an `xb:EpisodicMemory`, pseudonymous reporter, mesh consent),
  `ImmunityBundle`/`BundleRule`/`BundleProvenance` (signed, expiring,
  DP-noised counts), `MeshContext` (annotation, never authority). Closed
  shapes make raw-content leakage a violation, not a convention.
- `trading.ttl` — quant: `xb:Order ⊑ xb:ActionProposal` so the existing
  gate binds capital movement; `xb:riskFraction` with the 5% boundary
  (shape + ASK), `notionalValue`, stop/take percentages, `Portfolio`,
  `Instrument`, `Position`, `Trade`.
- `compliance.ttl` — evidence-export Phase B graduated: `ComplianceFramework`
  (HIPAA/SOC 2/ISO 42001 individuals), `Control`, reified `ControlMapping`
  (reason_code/intent_type → control, pack-scoped, versioned),
  `ComplianceFinding`, `EvidenceReport`.
