"""Drop unsafe Mermaid diagrams from generated output files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool


def _clean_slide(slide: dict[str, Any], tool: GenerateMermaidDiagramTool) -> bool:
    dsl = slide.get("mermaid_diagram") or ""
    if not dsl.strip():
        return False
    try:
        cleaned = tool._clean_and_validate(dsl)
    except Exception:
        slide["mermaid_diagram"] = ""
        slide["mermaid_caption"] = ""
        return True
    if cleaned != dsl:
        slide["mermaid_diagram"] = cleaned
        return True
    return False


def _clean_deck(deck: dict[str, Any], tool: GenerateMermaidDiagramTool) -> int:
    changed = 0
    for slide in deck.get("slides", []):
        if _clean_slide(slide, tool):
            changed += 1
    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "result_json",
        nargs="?",
        default="output/algoritma_dan_struktur_data_result.json",
    )
    args = parser.parse_args()

    result_path = Path(args.result_json)
    output_root = result_path.parent
    data = json.loads(result_path.read_text(encoding="utf-8"))
    tool = GenerateMermaidDiagramTool()

    changed = 0
    for deck in data.get("slide_decks", []):
        changed += _clean_deck(deck, tool)
    if data.get("gateway_deck"):
        changed += _clean_deck(data["gateway_deck"], tool)

    result_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    slide_dir = output_root / "slides"
    for slide_path in slide_dir.glob("*.json"):
        deck = json.loads(slide_path.read_text(encoding="utf-8"))
        _clean_deck(deck, tool)
        slide_path.write_text(
            json.dumps(deck, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    print(f"Cleaned Mermaid diagrams: {changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
