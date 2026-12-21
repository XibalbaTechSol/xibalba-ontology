# Unified Agent Memory & Telemetry Ontology

Version: 0.6.0
Namespace: `https://ontology.xibalba.solutions/ns#` (`xb:`)
Status: canonical. Supersedes the memory and trace vocabulary in v0.3.0,
extends v0.4.0 with the fleet/control axis (§9), and extends v0.5.0 with the
scope/identity axis (§10).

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
xb:Agent
  xb:HumanAgent
  xb:SoftwareAgent
    xb:Device
xb:Tenant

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

`xb:did` stays functional (one DID per agent). `xb:didClass` states which form
it is, so a legacy identifier is displayed honestly instead of being promoted
to a subject. Rejecting one form would reject half the real fleet.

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

---

## 10. Scope and identity (v0.6)

Section 9 answers "whose fleet is this?" This section separates five questions
that answer bundled together. The v0.5 terms remain; nothing is removed.

### 10.1 Five questions, five nodes

| Question | Node | Relation |
|---|---|---|
| Who is the durable actor? | `xb:Subject` | `xb:hasSubject` |
| What credential proves it now? | `xb:Identity` | `xb:activeIdentity`, `xb:identityDid` |
| Where does it serve? | `xb:Tenant` | `xb:FleetMembership` |
| Under whose authority? | `xb:Principal` | `xb:controlledBy`, `xb:actsFor` |
| What is running? | `xb:AgentInstance` | `xb:instanceOf`, `xb:instanceHost` |

**Independence rule:** no relation is inferred from another. Membership is not
control, control is not delegation, and an instance is not an identity.

### 10.2 Scope chain

```text
xb:Organization
  └─ xb:Tenant
       └─ xb:Workspace
            └─ xb:MemoryNamespace
                 └─ xb:MemoryRecord
```

- The tenant is the only hard authorization boundary; a workspace narrows it.
- A record names exactly one namespace. Its tenant is derived from the
  namespace, never independently asserted.
- Cross-tenant reads require an `xb:MemoryShare`.

### 10.3 Identity is a subject plus a credential

- `xb:Subject` is durable and not derived from a key: `Person`,
  `Organization`, `ServiceAccount`, `SoftwareAgent`/`Agent`, `Device`.
- `xb:Identity` is the key-bearing credential: `identityDid`, `keyAlgorithm`,
  `publicKeyFingerprint`, validity, revocation.
- `xb:activeIdentity` is functional; `xb:hasIdentity` is not. Rotation appends
  and revokes, never rewrites.
- `xb:Account` is a login that `xb:represents` exactly one `xb:Principal`. It
  is not a tenant and not a principal itself.
- `xb:Operator` is a `xb:Person`; operating is a role (`xb:OperatorRole`) held
  through `xb:AccountMembership`, not a separate identity class.

### 10.4 Control is many, delegation is granted

- `xb:controlledBy` is **not functional** and ranges over `xb:Principal`: a
  shared service can be jointly controlled by an organization and a person.
- `xb:controls` remains the v0.5 functional `Operator → Agent` edge for
  compatibility.
- `xb:actsFor` is delegation and requires an unexpired `xb:AuthorityGrant` in
  the same tenant.
- A `xb:SharedCloud` agent is a member of every tenant it serves but does not
  act for their users without a grant.

### 10.5 Instances carry process facts

`xb:runsOn` and `xb:deploymentScope` describe an instance, not a durable
agent. `xb:AgentInstance` carries `xb:instanceOf`, `xb:instanceHost` and
`xb:deploymentScope`; sessions are `xb:hostedOn` an instance and OTel spans
are `xb:inRun` a run. `agent-instances.rq` projects them.

### 10.6 Namespace containment

| Namespace scope | Effective record visibility | Required evidence |
|---|---|---|
| `NamespaceAgentPrivate` | private | `xb:boundAgent` |
| `NamespaceWorkspace` | namespace | workspace membership |
| `NamespaceTenant` | tenant | tenant membership |
| `NamespaceSharedExternal` | shared | unexpired `xb:MemoryShare` |
| `NamespacePublic` | public | `xb:PublicationRecord` |

A record's asserted visibility is a **ceiling**. It never widens the namespace,
and `xb:scopeRank` gives both axes the same ordering for validation.

### 10.7 Invariants

1. `xb:activeIdentity` exactly one per agent, unexpired and unrevoked.
2. `xb:controlledBy` edges carry a source; none is inferred from membership.
3. `xb:actsFor` requires a matching grant.
4. A record's tenant equals its namespace's tenant.
5. `NamespaceSharedExternal` requires a share; `NamespacePublic` requires a
   publication record.
6. `xb:OtelSpan` is never an `xb:ActionProposal`.
7. Agent-private namespaces name their bound agent.

### 10.8 Migration

The v0.5 terms stay as aliases for one release. `xb:controlledBy` supersedes
`xb:controls`; `xb:AccountMembership` supersedes `xb:accountOf`;
`xb:instanceHost` supersedes `xb:runsOn` on agents; `xb:AgentInstance` takes
`xb:deploymentScope` off the durable agent. `xb:SubjectId` and
`xb:LegacyKeyId` keep their v0.5 names.

### 10.9 Open decisions

1. Workspace now or later? Implemented as optional; it is the only place a team
   can share without exposing a whole tenant.
2. Public memory, or only published artifacts? The vocabulary allows both;
   policy should discourage raw public memory.
3. Joint control? Allowed by a non-functional property; each edge needs a
   source.
