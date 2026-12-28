# Namespace hosting — `ontology.xibalba.solutions`

Status: **not yet live.** As of v0.8.0 the namespace host has no DNS record
(verified: resolution fails), so the ontology IRIs
(`https://ontology.xibalba.solutions/ns#`, `/integrity-core`, `/imports`, …)
are identifiers, not dereferenceable URLs. Consumers pin the package by git
tag/SHA and never fetch these IRIs at runtime, so nothing breaks today —
but `owl:imports` IRI resolution, linked-data inspection, and third-party
tooling all assume the host answers.

## What "done" looks like

1. **DNS:** `ontology.xibalba.solutions` A/AAAA (or CNAME) → the static host
   below. This is a registrar/DNS-ops action; no code change in this repo
   can substitute for it.
2. **Static serving** of the TBox files at their ontology IRIs:
   - `/integrity-core` → `xibalba_ontology/ontology/integrity-core.ttl` (following its `owl:imports`)
   - `/imports`, `/memory`, `/telemetry`, `/scope`, `/clinical`, `/immunity`, `/trading`, `/compliance` → the matching module files
   - Content type `text/turtle`; also serve the `.ttl` filenames directly for tooling that guesses extensions.
3. **Content negotiation (nice-to-have):** `Accept: application/ld+json`
   returns the graph serialized with `context/integrity.jsonld`;
   `Accept: text/turtle` (default) returns Turtle.
4. **Versioning:** serve the tagged release's files. Older IRIs in instance
   data (`instances#…`) are identifiers minted by consumers and are not
   expected to resolve.

## Interim state

Until DNS exists, the canonical distribution is the `xibalba-ontology`
package at the `v0.8.0` tag (git), which is what every consumer pins.
`load_graph()` parses the vendored modules and never dereferences
`owl:imports` IRIs (see `ontology/imports.ttl`).

## Verification (when DNS lands)

```bash
curl -s https://ontology.xibalba.solutions/integrity-core | head
# expect Turtle beginning with the @prefix block; then:
curl -s -H 'Accept: application/ld+json' https://ontology.xibalba.solutions/integrity-core | head
```
