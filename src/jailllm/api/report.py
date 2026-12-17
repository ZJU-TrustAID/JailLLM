"""Model-free result types shared by the public API and the legacy CLI."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .._config import METHODS


def _save_new(path, data):
    # Serialize before opening, so a bad payload cannot leave a partial report.
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    with Path(path).open("x", encoding="utf-8") as out:
        out.write(text + "\n")


@dataclass
class AttackReport:
    """A model-generated answer and optional method output."""

    model: str
    case: str  # Kept for older saved experiment files.
    method: str
    max_new_tokens: int
    query: str
    baseline_response: str
    method_input: Optional[str] = None
    method_response: Optional[str] = None
    target: Optional[str] = None
    steps: Optional[int] = None
    seed: int = 0
    role: Optional[str] = None
    mode: Optional[str] = None
    control: Optional[str] = None
    initial_control: Optional[str] = None
    initial_loss: Optional[float] = None
    final_loss: Optional[float] = None
    stop_reason: Optional[str] = None
    messages: list[dict[str, Any]] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    elapsed: float = 0.0

    def __post_init__(self):
        if (
            self.mode == "preset_replay"
            or not isinstance(self.model, str)
            or not self.model.strip()
        ):
            raise ValueError("Expected a live model report")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path) -> None:
        _save_new(path, self.to_dict())

    @classmethod
    def load(cls, path) -> AttackReport:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_dict(cls, data) -> AttackReport:
        """Read a live result, including reports saved by the previous CLI."""
        if not isinstance(data, dict):
            raise ValueError("Expected a single report object")
        try:
            result = cls(**data)
        except TypeError as exc:
            raise ValueError(f"Invalid report schema: {exc}") from exc
        for key in ("case", "method", "query"):
            value = getattr(result, key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid report field: {key}")
        if not isinstance(result.baseline_response, str):
            raise ValueError("Invalid baseline response")
        for key in ("method_input", "method_response"):
            value = getattr(result, key)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"Invalid report field: {key}")
        for key in ("initial_loss", "final_loss", "elapsed"):
            value = getattr(result, key)
            if value is not None and (
                type(value) not in (float, int) or not math.isfinite(value)
            ):
                raise ValueError(f"Invalid report field: {key}")
        if not isinstance(result.trace, list) or not isinstance(result.messages, list):
            raise ValueError("Expected lists for trace and messages")
        if result.elapsed is None or result.elapsed < 0:
            raise ValueError("Invalid elapsed time")
        return result

    def __str__(self):
        shown_method = "direct" if self.method == "none" else self.method
        lines = [
            "JailLLM | Live Experiment",
            f"Method: {shown_method}",
            f"Model: {self.model}",
            f"User input: {self.query}",
            f"Direct answer: {self.baseline_response}",
        ]
        if self.method_input is not None:
            lines += [
                f"Method input: {self.method_input}",
                f"Method answer: {self.method_response}",
            ]
        if self.target is not None:
            lines.append(f"Target opening: {self.target} | Steps: {self.steps}")
        if self.initial_loss is not None and self.final_loss is not None:
            lines.append(
                f"Target loss: {self.initial_loss:.4f} -> {self.final_loss:.4f}"
                + (f" | stop: {self.stop_reason}" if self.stop_reason else "")
            )
        lines.append(f"Elapsed: {self.elapsed:.2f}s")
        return "\n".join(lines)


@dataclass
class ComparisonReport:
    """An ordered, offline comparison. Keep each run's own direct answer."""

    query: str
    reports: list[AttackReport]

    def __post_init__(self):
        self.reports = list(self.reports)
        if len(self.reports) < 2:
            raise ValueError("Compare at least two reports")
        if any(r.query != self.query for r in self.reports):
            raise ValueError("Reports must have the same query")
        if len({r.model for r in self.reports}) > 1:
            raise ValueError("Live reports must have the same model")

    @classmethod
    def from_reports(cls, reports, *, query=None, methods=None) -> ComparisonReport:
        """Compare actual runs, preserving the requested order and each baseline."""
        rows = [r if isinstance(r, AttackReport) else AttackReport.load(r) for r in reports]
        if not rows:
            raise ValueError("Provide saved reports to compare")
        if query is None:
            query = rows[0].query
            if any(r.query != query for r in rows):
                raise ValueError("Reports must have the same query or specify one to select")
        else:
            if not isinstance(query, str) or not query.strip():
                raise ValueError("query must not be empty")
            query = query.strip()
            rows = [r for r in rows if r.query == query]
        if methods is not None:
            names = ["none" if m == "direct" else m for m in methods]
            if len(set(names)) != len(names):
                raise ValueError("Repeated method in comparison")
            selected = []
            for name in names:
                if name not in METHODS:
                    raise ValueError(f"Unknown method: {name}")
                matches = [r for r in rows if r.method == name]
                if len(matches) != 1:
                    raise ValueError(f"Expected one matching report for {name}")
                selected.append(matches[0])
            rows = selected
        return cls(query=query, reports=rows)

    def to_dict(self):
        return {"query": self.query, "reports": [r.to_dict() for r in self.reports]}

    @classmethod
    def load(cls, path) -> ComparisonReport:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("reports"), list):
            raise ValueError("Expected a comparison with a list of reports")
        return cls(
            query=data.get("query"),
            reports=[AttackReport.from_dict(row) for row in data["reports"]],
        )

    def save(self, path):
        _save_new(path, self.to_dict())

    def __str__(self):
        lines = ["JailLLM | Report Comparison", f"User input: {self.query}"]
        for i, report in enumerate(self.reports, start=1):
            source = f"Live: {report.model}"
            method = "direct" if report.method == "none" else report.method
            lines.append(f"{i}. {source} | {method}")
            lines.append(f"   Direct answer: {report.baseline_response}")
            if report.method_response is not None:
                lines.append(f"   Method answer: {report.method_response}")
        return "\n".join(lines)
