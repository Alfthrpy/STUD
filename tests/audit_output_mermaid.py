"""Audit generated Mermaid diagrams in an output result JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "result_json",
        nargs="?",
        default="output/algoritma_dan_struktur_data_result.json",
    )
    args = parser.parse_args()

    path = Path(args.result_json)
    data = json.loads(path.read_text(encoding="utf-8"))
    tool = GenerateMermaidDiagramTool()

    ok: list[tuple[str, int, str]] = []
    bad: list[tuple[str, int, str, str]] = []

    for deck in data.get("slide_decks", []):
        concept_id = deck.get("concept_id", "")
        for slide in deck.get("slides", []):
            dsl = slide.get("mermaid_diagram") or ""
            if not dsl.strip():
                continue
            item = (
                concept_id,
                slide.get("slide_number", 0),
                slide.get("title", ""),
            )
            try:
                tool._clean_and_validate(dsl)
            except Exception as exc:
                bad.append((*item, str(exc).splitlines()[0]))
            else:
                ok.append(item)

    print(f"Mermaid diagrams: {len(ok) + len(bad)}")
    print(f"Valid by local validator: {len(ok)}")
    print(f"Invalid by local validator: {len(bad)}")
    for concept_id, slide_number, title, error in bad:
        print(f"- {concept_id} slide {slide_number} ({title}): {error}")

    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
