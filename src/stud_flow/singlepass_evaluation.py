"""Evaluate single-pass Markdown baselines with FKGL, ROUGE, and Mermaid render checks."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from stud_flow.evaluation_metrics import ReadabilityStats, RougeScores, fkgl, read_reference, rouge
from stud_flow.mermaid_evaluation import diagram_type, render_one, resolve_mmdc_command, safe_name


MERMAID_FENCE_RE = re.compile(
    r"```(?:mermaid|mmd)\s*\n(?P<dsl>.*?)(?:\n```|```)",
    flags=re.IGNORECASE | re.DOTALL,
)
GENERIC_FENCE_RE = re.compile(r"```.*?```", flags=re.DOTALL)
SECTION_LABEL_RE = re.compile(
    r"^\s*(teks pembelajaran|penjelasan|contoh|visual|mermaid)\s*:\s*$",
    flags=re.IGNORECASE,
)
VISUAL_LINE_RE = re.compile(r"^\s*(visual|mermaid)\s*:\s*(.*)$", flags=re.IGNORECASE)
CONCEPT_HEADING_RE = re.compile(
    r"^##\s+Konsep\s+\d*\s*:?\s*(?P<name>.+?)\s*$",
    flags=re.IGNORECASE | re.MULTILINE,
)
SLIDE_HEADING_RE = re.compile(
    r"^###\s+Slide\s+(?P<number>\d+)\s*:?\s*(?P<title>.+?)\s*$",
    flags=re.IGNORECASE | re.MULTILINE,
)


@dataclass
class MarkdownConceptRow:
    concept_index: int
    concept_name: str
    slide_count: int
    sentences: int
    words: int
    syllables: int
    fkgl: float
    rouge1_precision: float
    rouge1_recall: float
    rouge1_f1: float
    rouge2_precision: float
    rouge2_recall: float
    rouge2_f1: float


@dataclass
class MermaidBlockRow:
    block_index: int
    concept_name: str
    slide_number: int
    slide_title: str
    diagram_type: str
    success: bool
    error: str
    input_path: str
    output_svg_path: str


def _join_nonempty(parts: Iterable[str]) -> str:
    return "\n".join(part.strip() for part in parts if part and part.strip())


def extract_mermaid_blocks(markdown: str) -> list[dict[str, Any]]:
    """Extract fenced Mermaid blocks with best-effort concept and slide metadata."""
    blocks: list[dict[str, Any]] = []
    concept_name = ""
    slide_number = 0
    slide_title = ""
    cursor = 0

    for match in MERMAID_FENCE_RE.finditer(markdown):
        prefix = markdown[cursor : match.start()]
        for line in prefix.splitlines():
            concept_match = CONCEPT_HEADING_RE.match(line.strip())
            if concept_match:
                concept_name = concept_match.group("name").strip()
                slide_number = 0
                slide_title = ""
                continue
            slide_match = SLIDE_HEADING_RE.match(line.strip())
            if slide_match:
                slide_number = int(slide_match.group("number"))
                slide_title = slide_match.group("title").strip()

        dsl = match.group("dsl").strip()
        if dsl and dsl.lower() != "tidak ada":
            blocks.append(
                {
                    "block_index": len(blocks) + 1,
                    "concept_name": concept_name,
                    "slide_number": slide_number,
                    "slide_title": slide_title,
                    "dsl": dsl,
                    "diagram_type": diagram_type(dsl),
                }
            )
        cursor = match.end()

    return blocks


def clean_markdown_for_text_metrics(markdown: str, include_visual_description: bool = False) -> str:
    """Keep learner-facing text and remove Mermaid/code blocks plus technical visual metadata."""
    text = MERMAID_FENCE_RE.sub("", markdown)
    text = GENERIC_FENCE_RE.sub("", text)

    cleaned_lines: list[str] = []
    skip_visual_plain_block = False
    skip_mermaid_plain_block = False
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()

        if not stripped:
            skip_visual_plain_block = False
            skip_mermaid_plain_block = False
            cleaned_lines.append("")
            continue

        if skip_visual_plain_block:
            skip_visual_plain_block = False
            continue

        visual_match = VISUAL_LINE_RE.match(stripped)
        if visual_match:
            label = visual_match.group(1).lower()
            value = visual_match.group(2).strip()
            if label == "mermaid":
                skip_mermaid_plain_block = True
                continue
            if label == "visual" and not include_visual_description:
                if not value:
                    skip_visual_plain_block = True
                continue
            if label == "visual":
                cleaned_lines.append(value)
                continue

        if skip_mermaid_plain_block:
            if stripped.lower() == "tidak ada":
                continue
            if re.match(r"^(flowchart|graph|sequenceDiagram|stateDiagram-v2)\b", stripped):
                continue
            if re.search(r"-->|---|==>|\[.*\]", stripped):
                continue
            skip_mermaid_plain_block = False

        if SECTION_LABEL_RE.match(stripped):
            continue

        if stripped.startswith("#"):
            cleaned_lines.append(stripped.lstrip("#").strip())
        else:
            cleaned_lines.append(stripped)

    return _join_nonempty(cleaned_lines)


def split_concepts(markdown: str) -> list[dict[str, Any]]:
    """Split Markdown into concept sections; returns one section if no concept heading exists."""
    matches = list(CONCEPT_HEADING_RE.finditer(markdown))
    if not matches:
        return [{"concept_index": 1, "concept_name": "Single-pass Output", "markdown": markdown}]

    sections: list[dict[str, Any]] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        sections.append(
            {
                "concept_index": index + 1,
                "concept_name": match.group("name").strip(),
                "markdown": markdown[start:end],
            }
        )
    return sections


def mean(values: Iterable[float]) -> float:
    nums = [value for value in values if not math.isnan(value)]
    return round(sum(nums) / len(nums), 4) if nums else 0.0


def write_csv(path: Path, rows: list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    first = asdict(rows[0]) if not isinstance(rows[0], dict) else rows[0]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(first.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row) if not isinstance(row, dict) else row)


def evaluate_text(
    markdown: str,
    external_reference: str | None = None,
    include_visual_description: bool = False,
) -> dict[str, Any]:
    sections = split_concepts(markdown)
    rows: list[MarkdownConceptRow] = []
    all_text_parts: list[str] = []

    for section in sections:
        clean_text = clean_markdown_for_text_metrics(
            section["markdown"],
            include_visual_description=include_visual_description,
        )
        all_text_parts.append(clean_text)
        readability = fkgl(clean_text)
        scores = rouge(clean_text, external_reference) if external_reference else RougeScores(0, 0, 0, 0, 0, 0)
        rows.append(
            MarkdownConceptRow(
                concept_index=section["concept_index"],
                concept_name=section["concept_name"],
                slide_count=len(SLIDE_HEADING_RE.findall(section["markdown"])),
                **asdict(readability),
                **asdict(scores),
            )
        )

    all_text = _join_nonempty(all_text_parts)
    global_readability = fkgl(all_text)
    result: dict[str, Any] = {
        "metadata": {
            "source_format": "single-pass markdown",
            "concept_count": len(rows),
            "include_visual_description": include_visual_description,
            "note": (
                "Mermaid/code blocks and technical Mermaid metadata are excluded from FKGL/ROUGE. "
                "Mermaid blocks are evaluated separately."
            ),
        },
        "summary": {
            "fkgl": asdict(global_readability),
            "mean_per_concept": {
                "fkgl": mean(row.fkgl for row in rows),
                "rouge1_f1": mean(row.rouge1_f1 for row in rows),
                "rouge2_f1": mean(row.rouge2_f1 for row in rows),
            },
        },
        "per_concept": [asdict(row) for row in rows],
        "clean_text": all_text,
    }

    if external_reference:
        result["summary"]["external_rouge"] = asdict(rouge(all_text, external_reference))

    return result


def evaluate_mermaid_blocks(
    markdown_path: Path,
    markdown: str,
    out_dir: Path,
    mmdc_command: list[str] | None,
    timeout: int,
    keep_artifacts: bool,
) -> dict[str, Any]:
    blocks = extract_mermaid_blocks(markdown)
    render_dir = out_dir / "singlepass_mermaid_rendered"
    render_dir.mkdir(parents=True, exist_ok=True)

    rows: list[MermaidBlockRow] = []
    temp_context = tempfile.TemporaryDirectory() if not keep_artifacts else None
    mmd_dir = render_dir if keep_artifacts else Path(temp_context.name)  # type: ignore[union-attr]

    try:
        for block in blocks:
            name = safe_name(
                block["block_index"],
                block["concept_name"],
                block["slide_number"],
                block["slide_title"],
            )
            input_path = mmd_dir / f"{name}.mmd"
            output_path = render_dir / f"{name}.svg"
            if mmdc_command:
                success, error = render_one(block["dsl"], input_path, output_path, mmdc_command, timeout)
            else:
                success, error = False, "Render skipped because Mermaid CLI was not configured."
            rows.append(
                MermaidBlockRow(
                    block_index=block["block_index"],
                    concept_name=block["concept_name"],
                    slide_number=block["slide_number"],
                    slide_title=block["slide_title"],
                    diagram_type=block["diagram_type"],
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
    summary = {
        "markdown_path": str(markdown_path),
        "renderer": "Mermaid CLI" if mmdc_command else "not rendered",
        "mmdc_command": " ".join(mmdc_command) if mmdc_command else "",
        "total_diagrams": total,
        "rendered_successfully": successes,
        "render_failed": failures,
        "success_rate": round(successes / total, 4) if total else 0.0,
        "failures": [asdict(row) for row in rows if not row.success],
    }

    (out_dir / "singlepass_mermaid_render_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_csv(out_dir / "singlepass_mermaid_render_per_slide.csv", rows)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate single-pass Markdown baseline output.")
    parser.add_argument("markdown_path", help="Path to single-pass Markdown output.")
    parser.add_argument("--reference", help="Optional external reference text/JSON for ROUGE.")
    parser.add_argument(
        "--out-dir",
        default="output/evaluation/singlepass",
        help="Directory for evaluation JSON/CSV outputs.",
    )
    parser.add_argument(
        "--include-visual-description",
        action="store_true",
        help="Include Visual: descriptions in FKGL/ROUGE text extraction.",
    )
    parser.add_argument(
        "--skip-mermaid-render",
        action="store_true",
        help="Only extract Mermaid blocks; do not render with Mermaid CLI.",
    )
    parser.add_argument("--mmdc-command", help='Custom Mermaid CLI command, e.g. "npx -p @mermaid-js/mermaid-cli mmdc".')
    parser.add_argument("--use-npx", action="store_true", help="Use npx to run @mermaid-js/mermaid-cli.")
    parser.add_argument("--timeout", type=int, default=45, help="Render timeout per diagram in seconds.")
    parser.add_argument("--keep-artifacts", action="store_true", help="Keep intermediate .mmd files.")
    parser.add_argument(
        "--toc",
        default="output/decomposition/00_toc.md",
        help="Path to TOC markdown for grounding score computation.",
    )
    parser.add_argument(
        "--skip-grounding",
        action="store_true",
        help="Skip grounding score computation (heavy: loads sentence-transformers model).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    markdown_path = Path(args.markdown_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    external_reference = read_reference(Path(args.reference)) if args.reference else None
    text_result = evaluate_text(
        markdown,
        external_reference=external_reference,
        include_visual_description=args.include_visual_description,
    )

    text_summary_path = out_dir / "singlepass_fkgl_rouge_summary.json"
    text_csv_path = out_dir / "singlepass_fkgl_rouge_per_concept.csv"
    clean_text_path = out_dir / "singlepass_clean_text.txt"
    text_summary_path.write_text(
        json.dumps({k: v for k, v in text_result.items() if k != "clean_text"}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    clean_text_path.write_text(text_result["clean_text"], encoding="utf-8")
    write_csv(text_csv_path, text_result["per_concept"])

    mmdc_command = None
    if not args.skip_mermaid_render:
        mmdc_command = resolve_mmdc_command(args.mmdc_command, args.use_npx)

    mermaid_summary = evaluate_mermaid_blocks(
        markdown_path=markdown_path,
        markdown=markdown,
        out_dir=out_dir,
        mmdc_command=mmdc_command,
        timeout=args.timeout,
        keep_artifacts=args.keep_artifacts,
    )

    summary = text_result["summary"]
    print("Single-pass Markdown evaluation complete")
    print(f"- FKGL: {summary['fkgl']['fkgl']}")
    if "external_rouge" in summary:
        print(f"- External ROUGE-1 F1: {summary['external_rouge']['rouge1_f1']}")
        print(f"- External ROUGE-2 F1: {summary['external_rouge']['rouge2_f1']}")
    print(f"- Mermaid diagrams: {mermaid_summary['total_diagrams']}")
    print(f"- Mermaid success rate: {mermaid_summary['success_rate']}")
    print(f"- Text JSON: {text_summary_path}")
    print(f"- Text CSV: {text_csv_path}")
    print(f"- Clean text: {clean_text_path}")
    print(f"- Mermaid JSON: {out_dir / 'singlepass_mermaid_render_summary.json'}")
    print(f"- Mermaid CSV: {out_dir / 'singlepass_mermaid_render_per_slide.csv'}")

    toc_path = Path(args.toc)
    if not args.skip_grounding and toc_path.exists():
        from stud_flow.grounding_metrics import compute_grounding, extract_concepts_from_md
        print()
        concepts = extract_concepts_from_md(markdown_path)
        grounding = compute_grounding(
            concepts=concepts,
            toc_path=toc_path,
            out_path=out_dir / "singlepass_grounding_score.json",
            result_source=str(markdown_path),
        )
        gs = grounding["summary"]
        print(f"- Grounding Score: {gs['grounding_score']}  (ratio: {gs['groundedness_ratio']})")
    elif not args.skip_grounding:
        print(f"[ground] Skipped — TOC not found at {toc_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
