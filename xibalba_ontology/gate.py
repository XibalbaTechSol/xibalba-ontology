"""The ordered gate: one decision envelope over shape and truth layers.

Gates run cheapest-first. A malformed DID should never reach a SPARQL endpoint,
and a graph query should never be the first line of defense against a string of
the wrong length. This module fixes that order and makes the whole thing return
one object:

    shape  ->  truth (one or more ASK preconditions)

The *policy* stage (ODRL / the signed BCC pack) deliberately is not reimplemented
here -- it already decides in ``bcc_middleware``, and two implementations of the
same rule is the duplication this package exists to remove. Call this gate first,
then hand the authorized proposal to the policy engine.

Every path other than "all checks passed" returns ``allowed=False``. An
exception inside a layer is a denial, never a pass: a gate that crashes has not
authorized anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from rdflib import Graph

from .preconditions import PRECONDITIONS, Precondition, check
from .shapes import GuardrailViolation, ValidationResult, Violation, validate

#: Canonical stage order. The names are stable because responses carry them.
STAGES: tuple[str, ...] = ("shape", "truth")


@dataclass(frozen=True)
class Decision:
    """One gate outcome, with enough detail to pattern-match in a caller."""

    allowed: bool
    stage: str
    shape: str | None = None
    checks: tuple[Precondition, ...] = ()
    reasons: list[dict[str, Any]] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict[str, Any]:
        """HTTP-safe envelope. Mirrors ``GuardrailViolation.to_dict`` keys."""
        return {
            "allowed": self.allowed,
            "stage": self.stage,
            "shape": self.shape,
            "reasons": list(self.reasons),
        }


def _reject_shape(shape: str, result: ValidationResult) -> Decision:
    return Decision(
        allowed=False,
        stage="shape",
        shape=shape,
        reasons=result.reasons(),
    )


def _reject_check(outcome: Precondition, stage: str) -> Decision:
    return Decision(
        allowed=False,
        stage=stage,
        checks=(outcome,),
        reasons=[
            {
                "shape": f"precondition:{outcome.name}",
                "focus_node": "",
                "path": "",
                "message": outcome.detail or "precondition not satisfied",
                "unavailable": outcome.unavailable,
            }
        ],
    )


def guard(
    graph: Graph,
    *,
    shape: str | None = None,
    preconditions: Sequence[str] | Iterable[str] = (),
    bindings: dict[str, Any] | None = None,
    now: Any = None,
    raise_on_fail: bool = False,
) -> Decision:
    """Run the shape gate, then each named precondition, cheapest-first.

    ``bindings`` carries the SPARQL placeholders (``proposal``, ``agent``, ...).
    ``now`` is required by time-sensitive preconditions and is passed through
    unchanged so callers can pin a replay to its recorded moment.

    With ``raise_on_fail``, a denial raises ``GuardrailViolation`` -- the same
    error type the shape layer raises, carrying the failing shape or
    precondition name.
    """
    names = tuple(preconditions)
    unknown = [n for n in names if n not in PRECONDITIONS]
    if unknown:  # fail closed on a typo, rather than silently skipping a gate
        decision = Decision(
            allowed=False,
            stage="truth",
            reasons=[{"shape": "config", "focus_node": "", "path": "",
                      "message": f"unknown precondition(s): {', '.join(unknown)}"}],
        )
        if raise_on_fail:
            raise GuardrailViolation(
                ValidationResult(
                    shape="config",
                    conforms=False,
                    violations=[Violation(None, None, decision.reasons[0]["message"])],
                )
            )
        return decision

    outcomes: list[Precondition] = []

    if shape is not None:
        try:
            result = validate(graph, shape)
        except Exception as exc:  # pyshacl missing, shape unreadable: deny
            decision = Decision(
                allowed=False,
                stage="shape",
                shape=shape,
                reasons=[{"shape": shape, "focus_node": "", "path": "",
                          "message": f"{type(exc).__name__}: {exc}", "unavailable": True}],
            )
            if raise_on_fail:
                raise GuardrailViolation(
                    ValidationResult(
                        shape=shape,
                        conforms=False,
                        violations=[Violation(None, None, decision.reasons[0]["message"])],
                    )
                ) from exc
            return decision
        if not result.conforms:
            decision = _reject_shape(shape, result)
            if raise_on_fail:
                raise GuardrailViolation(result)
            return decision

    for name in names:
        outcome = check(graph, name, now=now, **(bindings or {}))
        outcomes.append(outcome)
        if not outcome.holds:
            decision = _reject_check(outcome, "truth")
            decision = Decision(
                allowed=False,
                stage="truth",
                shape=shape,
                checks=tuple(outcomes),
                reasons=decision.reasons,
            )
            if raise_on_fail:
                raise GuardrailViolation(
                    ValidationResult(
                        shape=f"precondition:{outcome.name}",
                        conforms=False,
                        violations=[Violation(None, None, outcome.detail or "denied")],
                    )
                )
            return decision

    return Decision(allowed=True, stage="allow", shape=shape, checks=tuple(outcomes))


__all__ = ["Decision", "STAGES", "guard"]
