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
| Same agent, four names | namespace / device / agent / DID | one `xb:Agent` node, one `xb:did` |
| Fleet lists disagree | four ad-hoc queries | `xb:FleetMembership` + `fleet-parity.rq` |
| Malformed span accepted | per-service validation drift | `sh:closed` span shape |
| Provenance reconstructed by hand | log archaeology | PROV-O triples on write |

## Install

```bash
pip install "xibalba-ontology[shacl] @ git+https://github.com/XibalbaTechSol/xibalba-ontology@v0.1.0"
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

Shapes available: `agent-registration`, `span`, `receipt`, `ais`,
`fleet-projection`, `contact-submission`, `clinical-encounter`.

## Layout

```
xibalba_ontology/
  ontology/integrity-core.ttl    TBox: xb: classes, properties, map to real artifacts
  ontology/imports.ttl           FOAF, PROV-O, SKOS, schema.org, ODRL
  shapes/*.shacl.ttl             deterministic gates
  queries/*.rq                   ASK preconditions + fleet parity
  context/integrity.jsonld       JSON-LD @context for application/ld+json
  adapters/pydantic_rdf.py       existing models -> triples, no rewrite
```

## The vocabulary, in one table

| Class | Superclass | Surface meaning |
|---|---|---|
| `xb:Agent` | `prov:Agent`, `foaf:Agent` | any actor in the fleet |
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

Identity is a **functional** property: an agent has exactly one
`xb:did`, matching `^did:integrity:[0-9a-f]{64}$`. That single constraint is what
makes fleet parity provable instead of aspirational.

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

- `v0.1.0` — TBox, seven shapes, four queries, adapters, CI.
- Phase 1 (read-only JSON-LD on live endpoints) is consumer-side work and
  intentionally not enabled here.
- Phase 3 will emit `prov:`/`xb:` triples into embedded pyoxigraph.

## References

Gruber, T. (1993) *A Translation Approach to Portable Ontology Specifications*.
W3C SHACL, PROV-O, SKOS, ODRL, FOAF, schema.org. Coyle, F. *Ontologies as
Guardrails for Agents* (AI Engineer, 2026).
