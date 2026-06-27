"""Concept Grounding Score — cross-lingual semantic similarity against reference TOC.

grounding_score      = mean top-1 cosine similarity (Indonesian concepts vs English TOC)
groundedness_ratio   = fraction of concepts with top-1 similarity >= threshold

Uses BAAI/bge-m3, a multilingual dense encoder designed for cross-lingual retrieval.
Model is downloaded to project-local models/ dir on first use.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_MODELS_DIR = _PROJECT_ROOT / "models"
(_MODELS_DIR / "hf_cache" / "hub").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HOME", str(_MODELS_DIR / "hf_cache"))
os.environ.setdefault("HF_HUB_CACHE", str(_MODELS_DIR / "hf_cache" / "hub"))
os.environ.setdefault("TRANSFORMERS_CACHE", str(_MODELS_DIR / "hf_cache"))
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(_MODELS_DIR / "st_cache"))

_TOC_LINE_RE = re.compile(
    r"^(?P<indent>\s*)-\s+"
    r"(?:★\s+)?"
    r"(?:(?P<number>[IVXLCDM]+|\d+(?:\.\d+){0,2})\s+)?"
    r"(?P<title>.+?)"
    r"(?:\s+\(page\s+(?P<page>\d+)\))?$"
)
_CONCEPT_HEADER_RE = re.compile(r"^##\s+Konsep\s+\d+:\s+(.+)$", re.MULTILINE)


def parse_toc(toc_path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for line in toc_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("["):
            continue
        m = _TOC_LINE_RE.match(line)
        if not m:
            continue
        title = m.group("title").strip()
        if title.lower() == "introduction":
            continue
        entries.append({
            "level": len(m.group("indent")) // 2,
            "number": m.group("number"),
            "title": title,
            "page": int(m.group("page")) if m.group("page") else None,
        })
    return entries


def load_concepts_from_json(result_json_path: Path) -> list[dict[str, Any]]:
    data = json.loads(result_json_path.read_text(encoding="utf-8"))
    tree = data.get("concept_tree") or {}
    concepts = tree.get("verified_concept_tree") or tree.get("concepts") or []
    return [c for c in concepts if c.get("id")]


def extract_concepts_from_md(md_path: Path) -> list[dict[str, Any]]:
    """Extract concept list from '## Konsep N: <name>' headers in a Markdown file."""
    names = _CONCEPT_HEADER_RE.findall(md_path.read_text(encoding="utf-8"))
    if not names:
        raise RuntimeError(f"No '## Konsep N: <name>' headers found in {md_path}")
    return [{"id": f"c{i+1}", "name": name.strip()} for i, name in enumerate(names)]


def _build_toc_query(entry: dict[str, Any]) -> str:
    num = entry.get("number")
    return f"{num} {entry['title']}".strip() if num else entry["title"]


def _build_concept_query(concept: dict[str, Any]) -> str:
    name = (concept.get("name") or "").strip()
    desc = (concept.get("description") or "").strip()
    return f"{name}. {desc[:400]}" if desc else name


def compute_grounding(
    concepts: list[dict[str, Any]],
    toc_path: Path,
    out_path: Path,
    model_name: str = "BAAI/bge-m3",
    threshold: float = 0.55,
    top_k: int = 3,
    result_source: str = "",
) -> dict[str, Any]:
    import numpy as np
    from sentence_transformers import SentenceTransformer

    print(f"[ground] Loading model {model_name} ...")
    model = SentenceTransformer(model_name)

    print(f"[ground] Parsing TOC: {toc_path}")
    toc_entries = parse_toc(toc_path)
    if not toc_entries:
        raise RuntimeError(f"No TOC entries parsed from {toc_path}")
    print(f"[ground] {len(toc_entries)} TOC entries, {len(concepts)} concepts")

    toc_emb = model.encode(
        [_build_toc_query(e) for e in toc_entries],
        batch_size=32, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=True,
    )
    concept_emb = model.encode(
        [_build_concept_query(c) for c in concepts],
        batch_size=32, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=True,
    )

    sims = concept_emb @ toc_emb.T

    per_concept: list[dict[str, Any]] = []
    for i, concept in enumerate(concepts):
        scores = sims[i]
        top_idx = list(map(int, np.argsort(-scores)[:top_k]))
        matches = [{
            "toc_title": toc_entries[ix]["title"],
            "toc_number": toc_entries[ix].get("number"),
            "toc_page": toc_entries[ix].get("page"),
            "similarity": round(float(scores[ix]), 4),
        } for ix in top_idx]
        top1 = matches[0]["similarity"]
        per_concept.append({
            "concept_id": concept["id"],
            "concept_name": concept.get("name", ""),
            "top1_similarity": top1,
            "grounded": top1 >= threshold,
            "top_matches": matches,
        })

    top1_scores = [r["top1_similarity"] for r in per_concept]
    grounded_count = sum(1 for r in per_concept if r["grounded"])

    summary: dict[str, Any] = {
        "grounding_score": round(sum(top1_scores) / len(top1_scores), 4),
        "groundedness_ratio": round(grounded_count / len(per_concept), 4),
        "n_concepts": len(per_concept),
        "n_grounded": grounded_count,
        "n_ungrounded": len(per_concept) - grounded_count,
        "min_top1": round(min(top1_scores), 4),
        "max_top1": round(max(top1_scores), 4),
        "median_top1": round(float(np.median(top1_scores)), 4),
        "threshold": threshold,
    }

    payload: dict[str, Any] = {
        "metadata": {
            "source": result_source,
            "toc": str(toc_path),
            "model": model_name,
            "threshold": threshold,
            "top_k": top_k,
            "note": (
                "Cross-lingual semantic similarity (Indonesian concepts vs English TOC) "
                "via BAAI/bge-m3. grounding_score = mean top-1 cosine similarity; "
                "groundedness_ratio = fraction of concepts whose top-1 >= threshold."
            ),
        },
        "summary": summary,
        "per_concept": per_concept,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[ground] grounding_score    : {summary['grounding_score']}")
    print(f"[ground] groundedness_ratio : {summary['groundedness_ratio']}  ({grounded_count}/{len(per_concept)} grounded)")
    if summary["n_ungrounded"]:
        for r in per_concept:
            if not r["grounded"]:
                best = r["top_matches"][0]
                print(f"  ungrounded: {r['concept_name']:<40} top1={r['top1_similarity']} ({best['toc_title'][:50]})")
    print(f"[ground] Saved {out_path}")
    return payload
