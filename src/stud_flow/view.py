"""Bentuk data untuk viewer (web maupun ekspor satu berkas).

Teks materi berasal dari LLM. Di sini teks itu di-escape, lalu diberi tautan konsep dan markdown
ringan (`kode`, **tebal**). Semua field di dalam `sections` dan `quiz` sudah aman dipakai sebagai HTML,
kecuali `code`, `mermaid`, dan `image` yang tetap teks biasa. Field lain juga teks biasa.
"""
from __future__ import annotations

import html
import re


def linkify_text(text: str, all_concepts: list[dict], own_id: str = "") -> str:
    """Escape `text`, lalu tautkan nama konsep dalam SATU lintasan (nama terpanjang menang)."""
    text = html.escape(text or "", quote=False)
    text = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)

    by_name = {html.escape(c["name"], quote=False).lower(): c["id"] for c in all_concepts if c["name"].strip()}
    if not by_name:
        return text
    names = "|".join(re.escape(n) for n in sorted(by_name, key=len, reverse=True))
    # Lewati kode, tag, dan entity; hanya nama utuh yang ditautkan
    pattern = re.compile(rf"<code>.*?</code>|<[^>]+>|&\w+;|(?<!\w)(?P<name>{names})(?!\w)", re.IGNORECASE)

    def link(m: re.Match) -> str:
        cid = by_name.get((m["name"] or "").lower())
        if cid is None or cid == own_id:
            return m[0]
        return f'<a class="concept-link" data-concept="{html.escape(cid)}">{m[0]}</a>'

    return pattern.sub(link, text)


def _section(slide: dict, concepts: list[dict], own: str) -> dict:
    def t(value: str) -> str:
        return linkify_text(value, concepts, own)

    table = slide.get("comparison") or {}
    columns = table.get("columns") or []
    rows = [r for r in table.get("rows") or [] if len(r) == len(columns)]
    return {
        "type": slide.get("section_type", ""),
        "title": linkify_text(slide.get("title", ""), []),
        "body": [t(b) for b in slide.get("body", [])],
        "explanation": t(slide.get("explanation", "")),
        "example": t(slide.get("example", "")),
        "note": t(slide.get("speaker_note", "")),
        "steps": [t(s) for s in slide.get("steps") or []],
        "comparison": {"columns": [t(c) for c in columns], "rows": [[t(c) for c in r] for r in rows]} if rows else None,
        "code": slide.get("code", ""),
        "code_language": slide.get("code_language", ""),
        "mermaid": slide.get("mermaid_diagram", ""),
        "mermaid_caption": slide.get("mermaid_caption", ""),
        "image": {
            "url": slide["illustration_url"],
            "caption": slide.get("illustration_caption", ""),
            "credit": slide.get("illustration_attribution", ""),
        } if re.match(r"https://", slide.get("illustration_url") or "") else None,
        "sources": slide.get("sources", []),
    }


def build_view(course: dict) -> dict:
    concepts = (course.get("concept_tree") or {}).get("verified_concept_tree", [])
    decks = course.get("slide_decks") or []
    by_id = {d["concept_id"]: d for d in decks}
    # Hasil versi lama: deck.concept_id kadang berasal dari nama konsep, bukan ID-nya
    by_name = {d.get("concept_name", "").strip().lower(): d for d in decks}

    out = []
    for c in concepts:
        deck = by_id.get(c["id"]) or by_name.get(c["name"].strip().lower()) or {}
        out.append({
            **{k: c.get(k, "") for k in ("id", "name", "description", "core_truth", "why", "opportunities", "disasters")},
            "is_core": bool(c.get("is_core")),
            "depends_on": c.get("depends_on", []),
            "ready": bool(deck),
            "sections": [_section(s, concepts, c["id"]) for s in deck.get("slides", [])],
            "references": [r for r in deck.get("references", [])],
            "quiz": [
                {
                    "question": linkify_text(q["question"], []),
                    "options": [linkify_text(o, []) for o in q["options"]],
                    "answer": q["answer_index"],
                    "explanation": linkify_text(q["explanation"], []),
                }
                for q in deck.get("quiz", [])
            ],
        })
    intro = (course.get("gateway_deck") or {}).get("slides", [])
    return {
        "slug": course["slug"],
        "name": course["course_name"],
        "description": course.get("course_description", ""),
        "status": course.get("status", "done"),
        "message": course.get("message", ""),
        "updated_at": course.get("updated_at", ""),
        "intro": [_section(s, concepts, "") for s in intro],
        "concepts": out,
    }
