"""Bentuk data untuk viewer (web maupun ekspor satu berkas).

Semua teks dikirim apa adanya; `app.js` yang meng-escape sebelum menampilkannya.
"""
from __future__ import annotations

import re


def _cards_from_slides(deck: dict) -> list[dict]:
    """Hasil versi lama (slide + kuis) ditampilkan sebagai kartu, tanpa diagram Mermaid-nya."""
    cards: list[dict] = []
    for s in deck.get("slides", []):
        table = s.get("comparison") or {}
        card = {"type": "say", "title": s.get("title", ""), "text": " ".join(s.get("body", [])[:2])}
        if s.get("code"):
            card |= {"type": "code", "code": s["code"], "frames": []}
        elif table.get("rows"):
            card |= {"type": "compare", "text": "", "columns": table["columns"], "rows": table["rows"]}
        cards.append(card | {"sources": s.get("sources", [])})
    for q in deck.get("quiz", []):
        cards.append({"type": "choice", "title": q["question"], "options": q["options"],
                      "answer_index": q["answer_index"], "why": q["explanation"]})
    return cards


def _lessons(course: dict) -> dict[str, dict]:
    lessons = {d["concept_id"]: d for d in course.get("lessons") or []}
    if lessons:
        return lessons
    tree = (course.get("concept_tree") or {}).get("verified_concept_tree", [])
    # Hasil versi lama: deck.concept_id kadang berasal dari nama konsep, bukan ID-nya
    ids = {c["name"].strip().lower(): c["id"] for c in tree}
    known = {c["id"] for c in tree}
    for d in course.get("slide_decks") or []:
        cid = d["concept_id"] if d["concept_id"] in known else ids.get(d.get("concept_name", "").strip().lower())
        if cid:
            lessons[cid] = {"cards": _cards_from_slides(d), "references": d.get("references", [])}
    return lessons


def ready_ids(course: dict) -> list[str]:
    return list(_lessons(course))


def build_view(course: dict) -> dict:
    lessons = _lessons(course)
    concepts = []
    for c in (course.get("concept_tree") or {}).get("verified_concept_tree", []):
        lesson = lessons.get(c["id"], {})
        cards = [k for k in lesson.get("cards", [])
                 if k["type"] != "image" or re.match(r"https://", k.get("image_url") or "")]
        concepts.append({
            "id": c["id"], "name": c["name"], "is_core": bool(c.get("is_core")),
            "description": c.get("description", ""), "why": c.get("why", ""),
            "uses": c.get("opportunities", ""), "pitfall": c.get("disasters", ""), "depends_on": c.get("depends_on", []),
            "ready": bool(cards), "cards": cards,
            "summary": lesson.get("summary", []), "terms": lesson.get("terms", []), "references": lesson.get("references", []),
        })
    return {
        "slug": course["slug"],
        "name": course["course_name"],
        "description": course.get("course_description", ""),
        "status": course.get("status", "done"),
        "message": course.get("message", ""),
        "updated_at": course.get("updated_at", ""),
        "concepts": concepts,
    }


def catalog_row(course: dict) -> dict:
    """Ringkasan satu mata kuliah untuk halaman utama."""
    tree = course.get("concept_tree") or {}
    concepts = tree.get("verified_concept_tree", [])
    ready = ready_ids(course)
    return {
        "slug": course["slug"], "name": course["course_name"], "description": course.get("course_description", ""),
        "subject": tree.get("subject") or "Lainnya", "by_visitor": bool(course.get("public")),
        "status": course.get("status", "done"), "message": course.get("message", ""),
        "total": len(concepts), "ready": len(ready), "ready_ids": ready, "names": [c["name"] for c in concepts],
        "edges": [[c["id"], c.get("depends_on", [])] for c in concepts],
    }
