"""Ablation study metrics for Evaluasi 11 (Internal Architecture Comparison).

Captures operational metrics for each architecture variant:
  - Architecture metadata: agent_count, task_count, crew_count
  - Latency: wall-clock time per phase and total
  - Structural quality: framing retry rate
  - Output volume: concepts processed, slides generated

These metrics complement the existing content quality metrics
(FKGL, ROUGE, MTLD) in evaluation_metrics.py.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ArchitectureMetadata:
    """Static description of an architecture variant."""
    architecture_name: str
    agent_count: int
    task_count: int
    crew_count: int
    description: str = ""


ARCHITECTURES: dict[str, ArchitectureMetadata] = {
    "extreme_left": ArchitectureMetadata(
        architecture_name="extreme_left",
        agent_count=8,
        task_count=11,
        crew_count=4,
        description=(
            "Multiple specialized crews with role-specific agents. "
            "DecompositionCrew (4 agents) + SlideFramingCrew (2 agents) + "
            "SlideContentCrew (2 agents) + CourseIntroCrew (2 agents shared)."
        ),
    ),
    "middle": ArchitectureMetadata(
        architecture_name="middle",
        agent_count=3,
        task_count=11,
        crew_count=4,
        description=(
            "Three consolidated agents, one per major pipeline phase. "
            "tri_decomposition_agent (5 tasks) + tri_framing_agent (2 tasks) + "
            "tri_generator_agent (4 tasks including gateway)."
        ),
    ),
    "extreme_right": ArchitectureMetadata(
        architecture_name="extreme_right",
        agent_count=1,
        task_count=11,
        crew_count=4,
        description=(
            "Single omnibus agent handles all 11 tasks across all four crews. "
            "Maximum consolidation — one role, all tools, every task."
        ),
    ),
}


@dataclass
class OperationalMetrics:
    """Runtime metrics captured during a pipeline run."""
    latency_phase1_seconds: float = 0.0
    latency_gateway_seconds: float = 0.0
    latency_phase2_seconds: float = 0.0
    latency_total_seconds: float = 0.0
    framing_retries_total: int = 0
    framing_retry_rate: float = 0.0   # retries / concepts_processed
    concepts_processed: int = 0
    slides_generated: int = 0
    glossary_terms: int = 0


@dataclass
class AblationRecord:
    """Full ablation record combining architecture metadata + operational metrics."""
    architecture: ArchitectureMetadata
    operational: OperationalMetrics
    course_name: str = ""
    result_json_path: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "architecture": asdict(self.architecture),
            "operational": asdict(self.operational),
            "course_name": self.course_name,
            "result_json_path": self.result_json_path,
            **self.extra,
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def load_record(path: Path) -> AblationRecord:
    data = json.loads(path.read_text(encoding="utf-8"))
    arch = ArchitectureMetadata(**data["architecture"])
    ops = OperationalMetrics(**data["operational"])
    return AblationRecord(
        architecture=arch,
        operational=ops,
        course_name=data.get("course_name", ""),
        result_json_path=data.get("result_json_path", ""),
        extra={k: v for k, v in data.items()
               if k not in {"architecture", "operational", "course_name", "result_json_path"}},
    )


def compare_records(records: list[AblationRecord]) -> dict[str, Any]:
    """Build a side-by-side comparison table from multiple AblationRecords."""
    rows = []
    for rec in records:
        rows.append({
            "architecture": rec.architecture.architecture_name,
            "agent_count": rec.architecture.agent_count,
            "task_count": rec.architecture.task_count,
            "latency_total_s": round(rec.operational.latency_total_seconds, 1),
            "latency_phase1_s": round(rec.operational.latency_phase1_seconds, 1),
            "latency_phase2_s": round(rec.operational.latency_phase2_seconds, 1),
            "framing_retries_total": rec.operational.framing_retries_total,
            "framing_retry_rate": round(rec.operational.framing_retry_rate, 3),
            "concepts_processed": rec.operational.concepts_processed,
            "slides_generated": rec.operational.slides_generated,
            "glossary_terms": rec.operational.glossary_terms,
        })
    return {"comparison": rows}


def print_comparison(records: list[AblationRecord]) -> None:
    """Print a human-readable comparison table to stdout."""
    table = compare_records(records)
    rows = table["comparison"]
    if not rows:
        print("No records to compare.")
        return

    headers = list(rows[0].keys())
    col_w = {h: max(len(h), max(len(str(r[h])) for r in rows)) for h in headers}

    header_line = " | ".join(h.ljust(col_w[h]) for h in headers)
    sep_line = "-+-".join("-" * col_w[h] for h in headers)
    print(header_line)
    print(sep_line)
    for row in rows:
        print(" | ".join(str(row[h]).ljust(col_w[h]) for h in headers))
