# The Integrity Guardrail Stack

Normative mapping between the neurosymbolic guardrail literature and the
Integrity Protocol. Where the two conflict, this document wins, and the
conflict is called out rather than smoothed over.

## Pipeline

| Layer | Question | Technology | Protocol artifact |
|---|---|---|---|
| Syntax | Is it well-formed? | Pydantic (consumer repos) | DID, wallet address, tx hash formats |
| Shape | Does it have the right structure? | SHACL (`shapes/`) | span has one intent hash, one signature, one agent |
| Truth | Is it true in this graph? | SPARQL ASK (`queries/`) | is the agent registered; is the receipt anchored |
| Policy | What rule applies? | ODRL + SHACL-SPARQL | `packs/{base,bcc,hipaa}` |
| Lineage | Who did it, from what, when? | PROV-O | spans, receipts, memory writes |

Interception points in the agent loop: **pre-tool** (shape + truth, before any
side effect) and **post-tool** (lineage, before the observation re-enters
context). Nothing in this stack runs *after* an irreversible effect.

## Three corrections to common framings

### 1. BCC means Bounded Context Constraints

`integrity-core/SPECIFICATION.md` defines BCC as **Bounded Context
Constraints**: the deterministic evaluation of an agent's intent vector against
a policy pack *before* any external tool, database, or API is touched.

A competing expansion — "Behavioral Commitment Chain" — circulates informally.
It describes something real but different: the chain of signed spans and
bilateral receipts that PROV-O already models as
`xb:Span` → `prov:wasGeneratedBy` → `xb:Receipt`. That is **lineage**, not
constraint.

Keep the distinction: BCC is the gate; the span→receipt chain is the record the
gate produces. Collapsing the two is how "we log everything" gets mistaken for
"we prevent the bad thing."

### 2. SWRL is not the enforcement language here

SWRL encodes Horn-clause rules over OWL, and it is a fine specification
notation. It is **not** executed by `pyshacl`, which implements SHACL-Core plus
SHACL-SPARQL. A domain rule expressed only in SWRL is documentation that runs
nowhere.

Express enforceable rules as SHACL-SPARQL constraints (see `shapes/ais.shacl.ttl`
for the zero-collapse invariant) or ODRL policies. If a rule is authored in
SWRL, treat it as a requirement that still needs a SHACL translation before it
guards anything.

Example — an equity-risk boundary for a trading consumer (implemented in
v0.8 as `xb:riskFraction` in `ontology/trading.ttl` with
`shapes/trade-order.shacl.ttl` and the `order-risk-within-limit` ASK):

```turtle
sh:sparql [
    sh:message "Trade exceeds the 5% equity risk boundary." ;
    sh:select """
        PREFIX xb: <https://ontology.xibalba.solutions/ns#>
        SELECT $this ?value WHERE {
            $this xb:riskFraction ?value .
            FILTER (?value > 0.05)
        }
    """ ;
] .
```

### 3. One error type, not two

The package ships `GuardrailViolation` with a machine-readable envelope:

```python
try:
    validate(graph, "span", raise_on_fail=True)
except GuardrailViolation as exc:
    return JSONResponse(exc.to_dict(), status_code=422)
```

A second type (`SemanticGuardrailError` or similar) defined per-service
reintroduces exactly the duplication this package exists to remove. Consumers
import the one from `xibalba_ontology`.

## Vocabulary mapping for consumers

Recommended, and compatible with broader vocabularies, because `xb:` terms are
subclasses rather than replacements:

| Common phrasing | Use this | Why |
|---|---|---|
| Agent | `xb:Agent` | `⊑ foaf:Agent, prov:Agent`; fleet queries need the specific class |
| Person | `xb:HumanAgent` | disjoint from `xb:SoftwareAgent`, so contradictions are detectable |
| Tool execution | `xb:Span` | `⊑ prov:Activity`, carries signature + intent hash |
| Evidence, state anchor | `xb:Receipt` | `⊑ prov:Entity`, anchored or explicitly pending |
| Tenant, org boundary | `xb:Tenant` | `⊑ foaf:Organization` |
| "Sovereign identity" | `xb:Identity` + `xb:currentDid`/`xb:identityDid` | one functional DID per agent; avoids a parallel identity schema |
| Policy pack | `xb:PolicyPack` | `⊑ odrl:Policy` |

## Ordering rule

Gates run cheapest-first: syntax, then shape, then truth, then policy. A
malformed DID should never reach a SPARQL endpoint, and a graph query should
never be the first line of defense against a string of the wrong length.

## The action gate (authority + proposal)

Implemented in v0.2.0 as two shapes, two ASK preconditions, and one `guard()`
orchestrator (`xibalba_ontology/gate.py`):

| Artifact | Layer | Rule |
|---|---|---|
| `shapes/action-proposal.shacl.ttl` | shape (closed) | one proposer, one action class, one target, one intent hash, timestamped; escalate ⇒ `requiresHumanApproval true` |
| `shapes/authority-grant.shacl.ttl` | shape | expiry mandatory, one tenant, cannot expire before it begins |
| `queries/action-authorized.rq` | truth | unrevoked, in-window grant in the agent's tenant covering the class rank |
| `queries/zone-permits-action.rq` | truth | oracle control zone ceiling `(green=execute, yellow=draft, red=read)` covers the rank |
| `queries/consent-active.rq` | truth | encounter consent basis is granted and unexpired at `$now` |
| `queries/bundle-active.rq` | truth | immunity bundle is signed and unexpired at `$now` |
| `queries/order-risk-within-limit.rq` | truth | `xb:riskFraction` within `[0, 0.05]` |
| `queries/control-mapped.rq` | truth | finding resolves to a control in a framework |
| `queries/memory-readable.rq` | truth | visibility ladder + unexpired share at `$now` |

Semantics that are easy to get wrong, stated once here:

- **Escalate bypasses both rank tests, nowhere else.** It still needs a grant
  in-tenant for `action-authorized` and a zone triple for
  `zone-permits-action`, and the shape still requires the human-approval flag.
  A red agent with no zone at all still fails closed.
- **`now` is a parameter, not the wall clock.** Replaying a recorded proposal
  must reproduce the gate's original answer, so `action-authorized` takes an
  explicit `$now`. A missing `now` is reported `unavailable` and denies.
- **Preconditions query ontology ∪ data.** `xb:actionRank` and
  `xb:zoneCeiling` are TBox facts; `check()`/`guard()` merge `load_graph()`
  in so a consumer that forgets gets the same answer, not a silent false.
- **Revocation is a timestamp.** A revoked grant remains in the graph;
  deleting it would delete the evidence it once authorized an action.
- **The policy stage is not duplicated.** `guard()` covers shape + truth.
  ODRL/pack policy continues to be decided by the signed BCC pack in
  `bcc_middleware`; two implementations of one rule is the drift this
  package exists to remove.
