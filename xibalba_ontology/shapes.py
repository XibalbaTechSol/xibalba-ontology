"""Deterministic validation gates.

``validate`` runs a SHACL shape against a data graph with RDFS entailment from
the ontology, so subclass facts (a ``xb:Device`` is an ``xb:Agent``) are honoured
without every consumer restating them.

This is the Python-side implementation of the PreToolUse / PostToolUse gate: it
answers "does this payload match the required shape?" before anything with side
effects is executed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rdflib import Graph
from rdflib.namespace import SH

from .graph import load_graph, load_shape


@dataclass(frozen=True)
class Violation:
    """One SHACL result, flattened to what a caller actually needs."""

    focus_node: str | None
    path: str | None
    message: str
    severity: str | None = None


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of a single shape validation."""

    shape: str
    conforms: bool
    violations: list[Violation] = field(default_factory=list)
    report_text: str = ""

    def messages(self) -> list[str]:
        return [v.message for v in self.violations]

    def reasons(self) -> list[dict[str, str]]:
        """Machine-readable rejection envelope for HTTP responses."""
        return [
            {
                "shape": self.shape,
                "focus_node": v.focus_node or "",
                "path": v.path or "",
                "message": v.message,
            }
            for v in self.violations
        ]

    def __bool__(self) -> bool:  # truthy when conforming
        return self.conforms


class GuardrailViolation(Exception):
    """Raised when a payload fails a mandatory gate."""

    def __init__(self, result: ValidationResult):
        self.result = result
        detail = "; ".join(result.messages()) or "shape not satisfied"
        super().__init__(f"{result.shape}: {detail}")

    def to_dict(self) -> dict:
        return {"conforms": False, "reasons": self.result.reasons()}


def _flatten(report: Graph) -> list[Violation]:
    violations: list[Violation] = []
    for result in report.objects(None, SH.result):
        focus = report.value(result, SH.focusNode)
        path = report.value(result, SH.resultPath)
        message = report.value(result, SH.resultMessage)
        severity = report.value(result, SH.resultSeverity)
        violations.append(
            Violation(
                focus_node=str(focus) if focus is not None else None,
                path=str(path) if path is not None else None,
                message=str(message) if message is not None else "constraint violated",
                severity=str(severity) if severity is not None else None,
            )
        )
    return violations


def validate(
    data: Graph,
    shape: str,
    *,
    raise_on_fail: bool = False,
    inference: str = "rdfs",
) -> ValidationResult:
    """Validate ``data`` against the named shape.

    Raises ``KeyError`` for an unknown shape name, ``GuardrailViolation`` when
    ``raise_on_fail`` is set and the data does not conform.
    """
    try:
        from pyshacl import validate as shacl_validate
    except ImportError as exc:  # pragma: no cover - dependency hint
        raise ImportError(
            "SHACL validation requires pyshacl: pip install 'xibalba-ontology[shacl]'"
        ) from exc

    shacl_graph = load_shape(shape)
    conforms, report_graph, report_text = shacl_validate(
        data,
        shacl_graph=shacl_graph,
        ont_graph=load_graph(),
        inference=inference,
        abort_on_first=False,
        allow_infos=True,
        allow_warnings=True,
        serialize_report_graph=False,
    )

    result = ValidationResult(
        shape=shape,
        conforms=bool(conforms),
        violations=_flatten(report_graph),
        report_text=report_text,
    )
    if raise_on_fail and not result.conforms:
        raise GuardrailViolation(result)
    return result


__all__ = ["GuardrailViolation", "ValidationResult", "Violation", "validate"]
