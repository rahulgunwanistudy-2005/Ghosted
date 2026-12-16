from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "datasets"
REPORTS = ROOT / "reports"


@dataclass
class SuiteResult:
    id: str
    title: str
    bar: str
    passed: bool | None
    metrics: dict[str, str]
    notes: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


def load_jsonl(name: str) -> list[dict[str, Any]]:
    with (DATASETS / name).open() as f:
        return [json.loads(line) for line in f if line.strip()]


def macro_f1(pairs: list[tuple[str, str]], labels: list[str]) -> tuple[float, dict[str, float]]:
    per: dict[str, float] = {}
    for lab in labels:
        tp = sum(1 for y, p in pairs if y == lab and p == lab)
        fp = sum(1 for y, p in pairs if y != lab and p == lab)
        fn = sum(1 for y, p in pairs if y == lab and p != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        per[lab] = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return sum(per.values()) / len(per), per
