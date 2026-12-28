"""The truth layer: shipped SPARQL ASK preconditions, executed fail-closed.

A SHACL shape answers "is this payload well formed". It cannot answer "is this
proposal true in this graph" -- whether the agent is registered, holds an
unrevoked grant, or sits in a zone that permits the action class. That is a
query, and a query has three outcomes, not two: true, false, and *the gate could
not find out*.

The third outcome is the one that matters. ``ask`` treats it as an exception,
while ``check`` folds it into ``holds=False, unavailable=True`` so a decision
envelope can distinguish "the graph says no" from "the graph did not answer".
Both deny. Neither authorizes. That is what fail-closed means here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from rdflib import Graph, Literal, URIRef, Variable
from rdflib.namespace import XSD

from .graph import load_graph, load_query
from .shapes import GuardrailViolation, ValidationResult, Violation

#: Preconditions shipped with this package, in the order they appear in the
#: documented pipeline: registration, then tenancy, then authority, then zone.
PRECONDITIONS: tuple[str, ...] = (
    "agent-registered",
    "agent-owns-namespace",
    "action-authorized",
    "zone-permits-action",
    "receipt-anchored",
    "consent-active",
    "bundle-active",
    "order-risk-within-limit",
    "control-mapped",
    "memory-readable",
)

#: Preconditions that compare timestamps. They require an explicit ``now``;
#: silently defaulting to the wall clock would make a replayed proposal get a
#: different answer than the gate gave at the time it was recorded.
TIME_SENSITIVE = frozenset({"action-authorized", "consent-active", "bundle-active", "memory-readable"})


class UnknownPrecondition(KeyError):
    """Raised for a precondition name this package does not ship."""


class PreconditionUnavailable(RuntimeError):
    """Raised when a precondition cannot be evaluated. Always denies."""


@dataclass(frozen=True)
class Precondition:
    """Outcome of one truth-layer check."""

    name: str
    holds: bool
    unavailable: bool = False
    detail: str = ""

    def __bool__(self) -> bool:
        return self.holds


def _now_literal(now: Any) -> Literal:
    if isinstance(now, (int, float)) and not isinstance(now, bool):
        seconds = float(now) / 1000.0 if float(now) > 1e11 else float(now)
        moment = datetime.fromtimestamp(seconds, tz=timezone.utc)
    elif isinstance(now, datetime):
        moment = now
    else:
        moment = datetime.fromisoformat(str(now).strip().replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return Literal(moment.isoformat(), datatype=XSD.dateTime)


def _bind(name: str, value: Any) -> Any:
    """Coerce a binding into the SPARQL term the query expects."""
    if name == "now":
        return _now_literal(value)
    if isinstance(value, datetime):
        return _now_literal(value)
    if isinstance(value, URIRef):
        return value
    if isinstance(value, str) and value.startswith(("http://", "https://", "did:")):
        return URIRef(value)
    return value


def _run(graph: Graph, name: str, bindings: dict[str, Any]) -> bool:
    if name not in PRECONDITIONS:
        raise UnknownPrecondition(
            f"unknown precondition {name!r}; available: {', '.join(PRECONDITIONS)}"
        )
    try:
        text = load_query(name)
    except KeyError as exc:  # pragma: no cover - PRECONDITIONS and files agree
        raise UnknownPrecondition(str(exc)) from exc

    prepared = {Variable(k): v for k, v in bindings.items() if v is not None}
    # Several shipped queries read TBox facts (xb:actionRank, xb:zoneCeiling)
    # that live in the ontology, not in a caller's data graph. Querying the
    # union means a consumer cannot silently get a false DENY (or, worse, a
    # crash) by forgetting to merge -- the ranks are part of the vocabulary.
    combined = load_graph()
    for triple in graph:
        combined.add(triple)
    try:
        result = combined.query(text, initBindings=prepared)
    except Exception as exc:  # malformed query or graph, never an allow
        raise PreconditionUnavailable(f"{name}: {type(exc).__name__}: {exc}") from exc

    return bool(result.askAnswer)


def ask(graph: Graph, name: str, *, now: Any = None, **bindings: Any) -> bool:
    """Evaluate a shipped ASK precondition. Raises when it cannot be evaluated."""
    if name in TIME_SENSITIVE:
        if now is None:
            raise PreconditionUnavailable(f"{name}: explicit `now` is required")
        bindings["now"] = now
    return _run(graph, name, {k: _bind(k, v) for k, v in bindings.items()})


def check(graph: Graph, name: str, *, now: Any = None, **bindings: Any) -> Precondition:
    """Evaluate a precondition, folding every failure into a denial.

    Use this inside a gate. Use ``ask`` when you want the exception.
    """
    try:
        holds = ask(graph, name, now=now, **bindings)
    except UnknownPrecondition:
        raise
    except Exception as exc:
        return Precondition(name=name, holds=False, unavailable=True, detail=str(exc))
    detail = "" if holds else "graph does not entail the precondition"
    return Precondition(name=name, holds=holds, detail=detail)


def require(graph: Graph, name: str, *, now: Any = None, **bindings: Any) -> None:
    """Raise ``GuardrailViolation`` unless the precondition holds.

    The violation is the package's one error type, with the precondition name
    in place of the shape name, so consumers keep a single ``except``.
    """
    outcome = check(graph, name, now=now, **bindings)
    if outcome.holds:
        return
    reason = outcome.detail or "precondition not satisfied"
    raise GuardrailViolation(
        ValidationResult(
            shape=f"precondition:{name}",
            conforms=False,
            violations=[Violation(focus_node=None, path=None, message=reason)],
        )
    )


__all__ = [
    "PRECONDITIONS",
    "TIME_SENSITIVE",
    "Precondition",
    "PreconditionUnavailable",
    "UnknownPrecondition",
    "ask",
    "check",
    "require",
]
