# Unified Agent Memory & Telemetry Ontology

Version: 0.4.0
Namespace: `https://ontology.xibalba.solutions/ns#` (`xb:`)
Status: canonical. Supersedes the memory and trace vocabulary in v0.3.0.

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
