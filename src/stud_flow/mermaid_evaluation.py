"""Evaluate Mermaid diagrams in a STUD result file with Mermaid CLI."""

from __future__ import annotations

import argparse
import csv
import json
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class MermaidRenderRow:
    deck_type: str
    concept_id: str
    concept_name: str
    slide_number: int
    slide_title: str
    diagram_type: str
    success: bool
    error: str
    input_path: str
    output_svg_path: str


def extract_mermaid_diagrams(data: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any], str]]:
    items: list[tuple[dict[str, Any], dict[str, Any], str]] = []

    gateway = data.get("gateway_deck")
    if isinstance(gateway, dict):
        for slide in gateway.get("slides", []) or []:
            if (slide.get("mermaid_diagram") or "").strip():
                items.append((gateway, slide, "gateway"))

    for deck in data.get("slide_decks", []) or []:
        if not isinstance(deck, dict):
            continue
        for slide in deck.get("slides", []) or []:
            if (slide.get("mermaid_diagram") or "").strip():
                items.append((deck, slide, "concept"))

    return items


def diagram_type(dsl: str) -> str:
    first = next((line.strip() for line in dsl.splitlines() if line.strip()), "")
    return first.split()[0] if first else ""


def resolve_mmdc_command(command: str | None, use_npx: bool) -> list[str]:
    if command:
        return shlex.split(command)

    found = shutil.which("mmdc")
    if found:
        return [found]

    local_bin = Path("node_modules") / ".bin"
    for candidate in (local_bin / "mmdc.cmd", local_bin / "mmdc.ps1", local_bin / "mmdc"):
        if candidate.exists():
            return [str(candidate)]

    if use_npx:
        npx = shutil.which("npx")
        if not npx:
            raise RuntimeError("npx was requested, but it was not found on PATH.")
        return [npx, "-y", "-p", "@mermaid-js/mermaid-cli", "mmdc"]

    raise RuntimeError(
        "Mermaid CLI was not found. Install it with `npm install @mermaid-js/mermaid-cli` "
        "or rerun with `--use-npx` to let npx download and execute it."
    )


def safe_name(*parts: Any) -> str:
    raw = "-".join(str(part) for part in parts if str(part).strip())
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in raw.lower())
    safe = "-".join(piece for piece in safe.split("-") if piece)
    return safe[:120] or "diagram"


def render_one(
    dsl: str,
    input_path: Path,
    output_path: Path,
    mmdc_command: list[str],
    timeout: int,
) -> tuple[bool, str]:
    input_path.write_text(dsl, encoding="utf-8")
    cmd = [
        *mmdc_command,
        "-i",
        str(input_path),
        "-o",
        str(output_path),
        "-t",
        "dark",
        "-b",
        "transparent",
    ]
    try:
        completed = subprocess.run(
            cmd,
            cwd=Path.cwd(),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, f"Timed out after {timeout}s"
    except Exception as exc:
        return False, str(exc)

    if completed.returncode == 0 and output_path.exists():
        return True, ""

    error = (completed.stderr or completed.stdout or "Mermaid CLI returned a non-zero exit code").strip()
    first_line = next((line.strip() for line in error.splitlines() if line.strip()), error)
    return False, first_line[:500]


def write_csv(path: Path, rows: list[MermaidRenderRow]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def evaluate_mermaid(
    result_json: Path,
    out_dir: Path,
    mmdc_command: list[str],
    timeout: int,
    keep_artifacts: bool,
) -> dict[str, Any]:
    data = json.loads(result_json.read_text(encoding="utf-8"))
    items = extract_mermaid_diagrams(data)
    render_dir = out_dir / "mermaid_rendered"
    render_dir.mkdir(parents=True, exist_ok=True)

    rows: list[MermaidRenderRow] = []
    temp_context = tempfile.TemporaryDirectory() if not keep_artifacts else None
    mmd_dir = render_dir if keep_artifacts else Path(temp_context.name)  # type: ignore[union-attr]

    try:
        for index, (deck, slide, deck_type) in enumerate(items, 1):
            dsl = slide.get("mermaid_diagram") or ""
            concept_id = deck.get("concept_id") or deck.get("id") or "__gateway__"
            concept_name = deck.get("concept_name") or deck.get("name") or ""
            slide_number = int(slide.get("slide_number") or index)
            name = safe_name(index, concept_id, slide_number, slide.get("title", ""))
            input_path = mmd_dir / f"{name}.mmd"
            output_path = render_dir / f"{name}.svg"
            success, error = render_one(dsl, input_path, output_path, mmdc_command, timeout)
            rows.append(
                MermaidRenderRow(
                    deck_type=deck_type,
                    concept_id=concept_id,
                    concept_name=concept_name,
                    slide_number=slide_number,
                    slide_title=slide.get("title", ""),
                    diagram_type=diagram_type(dsl),
                    success=success,
                    error=error,
                    input_path=str(input_path if keep_artifacts else ""),
                    output_svg_path=str(output_path if success else ""),
                )
            )
    finally:
        if temp_context is not None:
            temp_context.cleanup()

    total = len(rows)
    successes = sum(1 for row in rows if row.success)
    failures = total - successes
    success_rate = round(successes / total, 4) if total else 0.0
    by_type: dict[str, dict[str, Any]] = {}
    for row in rows:
        item = by_type.setdefault(row.diagram_type, {"total": 0, "success": 0, "failed": 0, "success_rate": 0.0})
        item["total"] += 1
        item["success"] += int(row.success)
        item["failed"] += int(not row.success)
    for item in by_type.values():
        item["success_rate"] = round(item["success"] / item["total"], 4) if item["total"] else 0.0

    summary = {
        "result_json": str(result_json),
        "renderer": "Mermaid CLI",
        "mmdc_command": " ".join(mmdc_command),
        "total_diagrams": total,
        "rendered_successfully": successes,
        "render_failed": failures,
        "success_rate": success_rate,
        "by_diagram_type": by_type,
        "failures": [asdict(row) for row in rows if not row.success],
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "mermaid_render_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_csv(out_dir / "mermaid_render_per_slide.csv", rows)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate Mermaid render success rate with Mermaid CLI.")
    parser.add_argument(
        "result_json",
        nargs="?",
        default="output/algoritma_dan_struktur_data_result.json",
        help="Path to the generated STUD result JSON.",
    )
    parser.add_argument(
        "--out-dir",
        default="output/evaluation",
        help="Directory for Mermaid evaluation JSON/CSV outputs.",
    )
    parser.add_argument(
        "--mmdc-command",
        help='Custom Mermaid CLI command, e.g. "npx -p @mermaid-js/mermaid-cli mmdc".',
    )
    parser.add_argument(
        "--use-npx",
        action="store_true",
        help="Use npx to download and run @mermaid-js/mermaid-cli if mmdc is not installed.",
    )
    parser.add_argument("--timeout", type=int, default=45, help="Render timeout per diagram in seconds.")
    parser.add_argument(
        "--keep-artifacts",
        action="store_true",
        help="Keep intermediate .mmd files in output/evaluation/mermaid_rendered.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    mmdc_command = resolve_mmdc_command(args.mmdc_command, args.use_npx)
    summary = evaluate_mermaid(
        result_json=Path(args.result_json),
        out_dir=Path(args.out_dir),
        mmdc_command=mmdc_command,
        timeout=args.timeout,
        keep_artifacts=args.keep_artifacts,
    )
    print("Mermaid render evaluation complete")
    print(f"- Total diagrams: {summary['total_diagrams']}")
    print(f"- Rendered successfully: {summary['rendered_successfully']}")
    print(f"- Render failed: {summary['render_failed']}")
    print(f"- Success rate: {summary['success_rate']}")
    print(f"- JSON: {Path(args.out_dir) / 'mermaid_render_summary.json'}")
    print(f"- CSV: {Path(args.out_dir) / 'mermaid_render_per_slide.csv'}")
    return 1 if summary["render_failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
