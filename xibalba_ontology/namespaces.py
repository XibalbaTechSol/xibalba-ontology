"""Canonical namespace bindings for the Integrity Protocol ontology.

Everything in this package resolves its terms through here. No consumer should
hard-code a namespace string.
"""

from __future__ import annotations

from rdflib import Namespace
from rdflib.namespace import OWL, RDF, RDFS, XSD  # noqa: F401  (re-exported)

#: Term namespace for the Integrity Protocol core ontology.
XB = Namespace("https://ontology.xibalba.solutions/ns#")

#: Instance namespace. DIDs are used directly as IRIs where available.
XBI = Namespace("https://ontology.xibalba.solutions/instances#")

# Reused vocabularies -- imported, never re-declared.
PROV = Namespace("http://www.w3.org/ns/prov#")
FOAF = Namespace("http://xmlns.com/foaf/0.1/")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
ODRL = Namespace("http://www.w3.org/ns/odrl/2/")
SCHEMA = Namespace("https://schema.org/")
SH = Namespace("http://www.w3.org/ns/shacl#")
DCTERMS = Namespace("http://purl.org/dc/terms/")

ONTOLOGY_IRI = "https://ontology.xibalba.solutions/integrity-core"
ONTOLOGY_VERSION = "0.8.0"

#: The durable v2 subject identifier (128 random bits, base32). It is not
#: derived from any key, so key rotation cannot change or orphan it.
SUBJECT_DID_PATTERN = r"^did:integrity:agent:[a-z2-7]{26}$"

#: The v1 key-derived identifier: sha256(public key) in hex. Still accepted,
#: but reported honestly as non-rotatable rather than promoted to a subject.
LEGACY_KEY_DID_PATTERN = r"^did:integrity:[0-9a-f]{64}$"

#: Every accepted identity form. Enforced in the TBox (functional property)
#: and again in ``shapes/agent-registration`` (pattern). One agent still has
#: exactly one DID; the alternation is about which trust model that DID is.
DID_PATTERN = r"^did:integrity:(agent:[a-z2-7]{26}|[0-9a-f]{64})$"

#: Shapes shipped with this package, in validation order.
SHAPE_NAMES: tuple[str, ...] = (
    "agent-registration",
    "authority-grant",
    "action-proposal",
    "span",
    "receipt",
    "ais",
    "fleet-projection",
    "contact-submission",
    "clinical-encounter",
    "memory-record",
    "memory-share",
    "otel-span",
    "scope-identity",
    "namespace-scope",
    "erc8004-binding",
    "identity",
    "tenant",
    "host",
    "policy-pack",
    "control-zone",
    "agent-activity",
    "memory-source",
    "clinical-record",
    "immunity",
    "trade-order",
    "compliance",
)

PREFIXES: dict[str, Namespace] = {
    "xb": XB,
    "xbi": XBI,
    "prov": PROV,
    "foaf": FOAF,
    "skos": SKOS,
    "odrl": ODRL,
    "schema": SCHEMA,
    "sh": SH,
    "owl": OWL,
    "rdf": RDF,
    "rdfs": RDFS,
    "xsd": XSD,
}


def bind_all(graph) -> None:
    """Bind every canonical prefix on ``graph`` for readable serialization."""
    for prefix, ns in PREFIXES.items():
        graph.bind(prefix, ns, replace=False)
