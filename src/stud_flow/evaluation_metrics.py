"""Evaluate generated learning media with FKGL, ROUGE, and MTLD.

Metrics:
  - FKGL (Flesch-Kincaid Grade Level): textstat
  - ROUGE-1/2 (internal vs concept metadata; external vs reference text): rouge-score
  - MTLD (Measure of Textual Lexical Diversity): in-house implementation
    per McCarthy & Jarvis (2010), bidirectional, threshold 0.72.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import textstat
from rouge_score import rouge_scorer


TEXT_FIELDS = (
    "title",
    "explanation",
    "example",
    "mermaid_caption",
    "illustration_caption",
)

REFERENCE_FIELDS = (
    "name",
    "description",
    "core_truth",
    "why",
    "opportunities",
    "disasters",
)


@dataclass
class ReadabilityStats:
    sentences: int
    words: int
    syllables: int
    fkgl: float


@dataclass
class RougeScores:
    rouge1_precision: float
    rouge1_recall: float
    rouge1_f1: float
    rouge2_precision: float
    rouge2_recall: float
    rouge2_f1: float


def _flatten_text(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            parts.extend(_flatten_text(item))
        return parts
    if isinstance(value, dict):
        parts = []
        for item in value.values():
            parts.extend(_flatten_text(item))
        return parts
    return [str(value)]


def _join_nonempty(parts: Iterable[str]) -> str:
    return "\n".join(part.strip() for part in parts if part and part.strip())


def slide_text(slide: dict[str, Any], include_visual_description: bool = False) -> str:
    parts: list[str] = []
    for field in TEXT_FIELDS:
        parts.extend(_flatten_text(slide.get(field)))
    if include_visual_description:
        parts.extend(_flatten_text(slide.get("visual_description")))
    parts.extend(_flatten_text(slide.get("body")))
    return _join_nonempty(parts)


def deck_text(deck: dict[str, Any], include_visual_description: bool = False) -> str:
    parts: list[str] = []
    for slide in deck.get("slides", []) or []:
        parts.append(slide_text(slide, include_visual_description=include_visual_description))
    return _join_nonempty(parts)


def concept_reference_text(concept: dict[str, Any]) -> str:
    parts: list[str] = []
    for field in REFERENCE_FIELDS:
        parts.extend(_flatten_text(concept.get(field)))
    return _join_nonempty(parts)


def extract_concepts(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    tree = data.get("concept_tree") or {}
    concepts = tree.get("verified_concept_tree") or tree.get("concepts") or []
    return {concept.get("id", ""): concept for concept in concepts if concept.get("id")}


def extract_decks(data: dict[str, Any]) -> list[dict[str, Any]]:
    decks: list[dict[str, Any]] = []
    gateway = data.get("gateway_deck")
    if isinstance(gateway, dict):
        deck = dict(gateway)
        deck.setdefault("concept_id", "__gateway__")
        deck.setdefault("concept_name", data.get("course_name", "Gateway"))
        decks.append(deck)
    decks.extend(deck for deck in data.get("slide_decks", []) or [] if isinstance(deck, dict))
    return decks


# ── MTLD (Measure of Textual Lexical Diversity) ─────────────────────────
# McCarthy & Jarvis (2010), Behavior Research Methods 42(2): 381–392.
# Higher = more lexically diverse. Academic prose typically 60–100.

_MTLD_WORD_RE = re.compile(
    r"[A-Za-zÀ-ÿĀ-ſƀ-ɏ]+(?:'[A-Za-z]+)?",
    re.UNICODE,
)


def _tokenize_for_mtld(text: str) -> list[str]:
    return [w.lower() for w in _MTLD_WORD_RE.findall(text or "")]


def _mtld_one_direction(tokens: list[str], threshold: float = 0.72) -> float:
    """Walk tokens left to right; when type-token ratio falls to threshold,
    increment factor count and reset. Returns tokens / factor_count, with
    a fractional partial-factor for any trailing window."""
    if not tokens:
        return 0.0

    factors = 0.0
    types: set[str] = set()
    token_count = 0
    for token in tokens:
        token_count += 1
        types.add(token)
        ttr = len(types) / token_count
        if ttr <= threshold:
            factors += 1
            types.clear()
            token_count = 0

    if token_count > 0:
        final_ttr = len(types) / token_count
        if final_ttr < 1.0:
            factors += (1.0 - final_ttr) / (1.0 - threshold)

    return len(tokens) / factors if factors > 0 else float(len(tokens))


def mtld(text: str, threshold: float = 0.72) -> float:
    """Bidirectional MTLD (mean of forward and reverse passes)."""
    tokens = _tokenize_for_mtld(text)
    if not tokens:
        return 0.0
    forward = _mtld_one_direction(tokens, threshold)
    reverse = _mtld_one_direction(list(reversed(tokens)), threshold)
    return round((forward + reverse) / 2.0, 3)


def fkgl(text: str) -> ReadabilityStats:
    words = max(1, int(textstat.lexicon_count(text, removepunct=True)))
    sentences = max(1, int(textstat.sentence_count(text)))
    syllables = int(textstat.syllable_count(text))
    score = float(textstat.flesch_kincaid_grade(text))
    return ReadabilityStats(
        sentences=sentences,
        words=words,
        syllables=syllables,
        fkgl=round(score, 3),
    )


def rouge(prediction: str, reference: str) -> RougeScores:
    scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2"], use_stemmer=False)
    scores = scorer.score(reference, prediction)
    return RougeScores(
        rouge1_precision=round(scores["rouge1"].precision, 4),
        rouge1_recall=round(scores["rouge1"].recall, 4),
        rouge1_f1=round(scores["rouge1"].fmeasure, 4),
        rouge2_precision=round(scores["rouge2"].precision, 4),
        rouge2_recall=round(scores["rouge2"].recall, 4),
        rouge2_f1=round(scores["rouge2"].fmeasure, 4)
    )


def read_reference(path: Path) -> str:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return _join_nonempty(_flatten_text(data))
    return path.read_text(encoding="utf-8")


def mean(values: Iterable[float]) -> float:
    nums = [value for value in values if not math.isnan(value)]
    return round(sum(nums) / len(nums), 4) if nums else 0.0


def evaluate(
    data: dict[str, Any],
    external_reference: str | None = None,
    include_visual_description: bool = False,
) -> dict[str, Any]:
    concepts = extract_concepts(data)
    decks = extract_decks(data)

    rows: list[dict[str, Any]] = []
    all_generated_parts: list[str] = []
    all_internal_reference_parts: list[str] = []

    for deck in decks:
        concept_id = deck.get("concept_id", "")
        generated = deck_text(deck, include_visual_description=include_visual_description)
        all_generated_parts.append(generated)

        concept = concepts.get(concept_id, {})
        internal_reference = concept_reference_text(concept)
        if internal_reference:
            all_internal_reference_parts.append(internal_reference)

        readability = fkgl(generated)
        scores = rouge(generated, internal_reference) if internal_reference else None
        diversity = mtld(generated)

        row: dict[str, Any] = {
            "concept_id": concept_id,
            "concept_name": deck.get("concept_name") or concept.get("name") or "",
            "slide_count": len(deck.get("slides", []) or []),
            **asdict(readability),
            "mtld": diversity,
        }
        if scores:
            row.update(asdict(scores))
        else:
            row.update(asdict(rouge("", "")))
        rows.append(row)

    generated_all = _join_nonempty(all_generated_parts)
    internal_reference_all = _join_nonempty(all_internal_reference_parts)
    global_readability = fkgl(generated_all)
    global_internal_rouge = rouge(generated_all, internal_reference_all)
    global_mtld = mtld(generated_all)

    result: dict[str, Any] = {
        "metadata": {
            "course_name": data.get("course_name", ""),
            "deck_count": len(decks),
            "note": (
                "ROUGE internal compares generated slides against concept-tree "
                "reference text. Use --reference for an external gold/reference "
                "text comparison. MTLD measures lexical diversity of the generated "
                "slides themselves (no reference needed). visual_description is "
                "excluded by default because it is generation metadata, not "
                "learner-facing slide text."
            ),
            "include_visual_description": include_visual_description,
            "metric_libraries": {
                "fkgl": "textstat",
                "rouge": "rouge-score",
                "mtld": "in-house (McCarthy & Jarvis 2010)",
            },
        },
        "summary": {
            "fkgl": asdict(global_readability),
            "mtld": global_mtld,
            "internal_rouge": asdict(global_internal_rouge),
            "mean_per_concept": {
                "fkgl": mean(row["fkgl"] for row in rows),
                "mtld": mean(row["mtld"] for row in rows),
                "rouge1_f1": mean(row["rouge1_f1"] for row in rows),
                "rouge2_f1": mean(row["rouge2_f1"] for row in rows)
            },
        },
        "per_concept": rows,
    }

    if external_reference:
        result["summary"]["external_rouge"] = asdict(rouge(generated_all, external_reference))

    return result


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate STUD output using FKGL, ROUGE, and Grounding Score.")
    parser.add_argument(
        "result_json",
        nargs="?",
        default="output/algoritma_dan_struktur_data_result.json",
        help="Path to generated result JSON.",
    )
    parser.add_argument(
        "--reference",
        help="Optional external reference text/JSON for global ROUGE.",
    )
    parser.add_argument(
        "--out-dir",
        default="output/evaluation",
        help="Directory for evaluation JSON/CSV/Markdown reports.",
    )
    parser.add_argument(
        "--include-visual-description",
        action="store_true",
        help="Include visual_description metadata in FKGL/ROUGE text extraction.",
    )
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
    parser.add_argument("--mmdc-command", help='Custom Mermaid CLI command.')
    parser.add_argument("--use-npx", action="store_true", help="Use npx to run @mermaid-js/mermaid-cli.")
    parser.add_argument("--timeout", type=int, default=45, help="Render timeout per diagram in seconds.")
    parser.add_argument("--keep-artifacts", action="store_true", help="Keep intermediate .mmd files.")
    parser.add_argument("--skip-mermaid-render", action="store_true", help="Skip Mermaid CLI render evaluation.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result_path = Path(args.result_json)
    data = json.loads(result_path.read_text(encoding="utf-8"))
    external_reference = read_reference(Path(args.reference)) if args.reference else None

    result = evaluate(
        data,
        external_reference=external_reference,
        include_visual_description=args.include_visual_description,
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "fkgl_rouge_summary.json"
    csv_path = out_dir / "fkgl_rouge_per_concept.csv"

    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(csv_path, result["per_concept"])

    summary = result["summary"]
    print("FKGL, ROUGE, and MTLD evaluation complete")
    print(f"- FKGL: {summary['fkgl']['fkgl']}")
    print(f"- MTLD: {summary['mtld']}")
    print(f"- Internal ROUGE-1 F1: {summary['internal_rouge']['rouge1_f1']}")
    print(f"- Internal ROUGE-2 F1: {summary['internal_rouge']['rouge2_f1']}")
    if "external_rouge" in summary:
        print(f"- External ROUGE-1 F1: {summary['external_rouge']['rouge1_f1']}")
        print(f"- External ROUGE-2 F1: {summary['external_rouge']['rouge2_f1']}")
    print(f"- JSON: {json_path}")
    print(f"- CSV: {csv_path}")

    if not args.skip_mermaid_render:
        from stud_flow.mermaid_evaluation import evaluate_mermaid, resolve_mmdc_command
        print()
        try:
            mmdc_command = resolve_mmdc_command(args.mmdc_command, args.use_npx)
            mermaid_summary = evaluate_mermaid(
                result_json=result_path,
                out_dir=out_dir,
                mmdc_command=mmdc_command,
                timeout=args.timeout,
                keep_artifacts=args.keep_artifacts,
            )
            print(f"- Mermaid diagrams: {mermaid_summary['total_diagrams']}")
            print(f"- Mermaid success rate: {mermaid_summary['success_rate']}")
        except RuntimeError as e:
            print(f"[mermaid] Skipped — {e}")

    toc_path = Path(args.toc)
    if not args.skip_grounding and toc_path.exists():
        from stud_flow.grounding_metrics import compute_grounding, load_concepts_from_json
        print()
        concepts = load_concepts_from_json(result_path)
        grounding = compute_grounding(
            concepts=concepts,
            toc_path=toc_path,
            out_path=out_dir / "grounding_score.json",
            result_source=str(result_path),
        )
        gs = grounding["summary"]
        print(f"- Grounding Score: {gs['grounding_score']}  (ratio: {gs['groundedness_ratio']})")
    elif not args.skip_grounding:
        print(f"[ground] Skipped — TOC not found at {toc_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
