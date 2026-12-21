# Archived ontology snapshots

These files are historical. They are outside `xibalba_ontology/ontology/`, so
`load_graph()` never parses them, and nothing in the package imports them.

| File | Superseded by | Why it was archived |
|---|---|---|
| `integrity-core-v0.3.0.ttl` | v0.4.0 (`integrity-core.ttl` + `memory.ttl` + `telemetry.ttl`) | The v0.3 monolith conflated `xb:MemoryDocument` (source) with extracted memory, had no memory-type axis, no OTel span model, and used bare state names that will collide. |

The unified model is documented in `../UNIFIED_ONTOLOGY.md`. The v0.3 file is
kept verbatim so old proofs, receipts, and JSON-LD payloads can still be
interpreted against the vocabulary that was live when they were issued.
