"""Pemeriksaan pasti (tanpa LLM): hal yang bisa dihitung tidak diserahkan ke penilaian model."""
from __future__ import annotations

import random

from stud_flow.models.decomposition_models import VerifiedConceptTree
from stud_flow.models.slide_models import PedagogyAuditResult, SlideDeck, SlideOutline
from stud_flow.store import slugify

PASS_THRESHOLD = 0.8
MAX_KEY_POINTS = 4
MAX_SLIDES = 10
REQUIRED_SECTIONS = ("why", "core", "visual_hook", "disasters", "opportunities")
_GENERIC_VISUALS = {"", "none", "null", "n/a", "-", "image", "picture", "gambar", "visual", "foto"}


# ── Graf konsep ───────────────────────────────────────────────────────────────
def sanitize_tree(tree: VerifiedConceptTree) -> list[str]:
    """Buang ID ganda, dependensi ke konsep yang tidak ada / diri sendiri, dan siklus.

    Mengubah `tree` di tempat; mengembalikan daftar perbaikan untuk ditampilkan.
    """
    fixes: list[str] = []
    unique = {}
    for i, c in enumerate(tree.verified_concept_tree):  # ID dipakai di nama file & HTML: harus aman
        c.id = slugify(c.id) or slugify(c.name) or f"konsep-{i + 1}"
        c.depends_on = [slugify(d) for d in c.depends_on]
    for c in tree.verified_concept_tree:
        if c.id in unique:
            fixes.append(f"konsep ganda dibuang: {c.id}")
            continue
        unique[c.id] = c
    tree.verified_concept_tree = list(unique.values())

    for c in unique.values():
        kept = []
        for dep in dict.fromkeys(c.depends_on):
            if dep == c.id or dep not in unique:
                fixes.append(f"dependensi tidak sah dibuang: {c.id} -> {dep}")
            else:
                kept.append(dep)
        c.depends_on = kept

    def reaches(start: str, target: str) -> bool:
        stack, seen = [start], set()
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node not in seen:
                seen.add(node)
                stack.extend(accepted[node])
        return False

    # Terima sisi satu per satu; sisi yang menutup siklus dibuang.
    accepted: dict[str, list[str]] = {cid: [] for cid in unique}
    for c in unique.values():
        for dep in c.depends_on:
            if reaches(dep, c.id):
                fixes.append(f"siklus diputus: {c.id} -> {dep}")
            else:
                accepted[c.id].append(dep)
    for cid, deps in accepted.items():
        unique[cid].depends_on = deps
    return fixes


# ── Outline ───────────────────────────────────────────────────────────────────
def outline_issues(outline: SlideOutline) -> tuple[float, float, list[str]]:
    """(skor cognitive_load, skor dual_coding, catatan revisi) sesuai aturan di tasks.yaml."""
    cognitive = dual = 1.0
    notes: list[str] = []
    types = [s.section_type for s in outline.sections]
    if types != list(REQUIRED_SECTIONS):
        cognitive = 0.0
        notes.append(f"Bagian harus persis {list(REQUIRED_SECTIONS)} sesuai urutan, bukan {types}.")
    for s in outline.sections:
        if len(s.key_points) > MAX_KEY_POINTS:
            cognitive -= 0.2
            notes.append(f"Bagian '{s.section_type}' punya {len(s.key_points)} key_points; maksimal {MAX_KEY_POINTS}.")
        if s.visual_type.strip().lower() in _GENERIC_VISUALS:
            dual -= 0.2
            notes.append(f"Bagian '{s.section_type}' butuh visual_type spesifik, bukan '{s.visual_type}'.")
    total = sum(s.estimated_slides for s in outline.sections)
    if total > MAX_SLIDES:
        cognitive -= 0.3
        notes.append(f"Total {total} slide; maksimal {MAX_SLIDES}.")
    return round(max(cognitive, 0.0), 2), round(max(dual, 0.0), 2), notes


def finalize_audit(audit: PedagogyAuditResult) -> None:
    """Timpa skor yang bisa dihitung, lalu hitung ulang overall/passed (di tempat)."""
    scores = audit.compliance_scores
    scores.cognitive_load, scores.dual_coding, notes = outline_issues(audit.slide_outline)
    values = [scores.cognitive_load, scores.dual_coding, scores.pareto_focus, scores.self_contained]
    audit.overall_score = round(sum(values) / len(values), 2)
    audit.passed = all(v >= PASS_THRESHOLD for v in values)
    audit.revision_notes = [] if audit.passed else notes + audit.revision_notes


# ── Deck ──────────────────────────────────────────────────────────────────────
def finalize_deck(
    deck: SlideDeck, concept_id: str, concept_name: str, source_ids: set[str], image_urls: dict[str, str]
) -> list[str]:
    """Pasang ID yang benar dan buang sitasi / URL gambar yang tidak pernah diberikan ke model."""
    fixes: list[str] = []
    deck.concept_id, deck.concept_name = concept_id, concept_name
    deck.total_slides = len(deck.slides)
    for i, s in enumerate(deck.slides, 1):
        s.slide_number = i
        cited = list(dict.fromkeys(x.strip().strip("[]") for x in s.sources))
        unknown = [x for x in cited if x not in source_ids]
        if unknown:
            fixes.append(f"slide {i}: sitasi tak dikenal dibuang {unknown}")
        s.sources = [x for x in cited if x in source_ids]
        if s.comparison and any(len(r) != len(s.comparison.columns) for r in s.comparison.rows):
            fixes.append(f"slide {i}: tabel perbandingan tidak rapi dibuang")
            s.comparison = None
        if s.illustration_url:
            if s.mermaid_diagram.strip() or s.illustration_url not in image_urls:
                if not s.mermaid_diagram.strip():
                    fixes.append(f"slide {i}: URL gambar karangan dibuang")
                s.illustration_url = s.illustration_caption = s.illustration_attribution = ""
            else:
                s.illustration_attribution = image_urls[s.illustration_url]
    valid = [q for q in deck.quiz if len(q.options) >= 2 and 0 <= q.answer_index < len(q.options)]
    if len(valid) != len(deck.quiz):
        fixes.append(f"{len(deck.quiz) - len(valid)} soal kuis tanpa jawaban sah dibuang")
    # LLM hampir selalu menaruh jawaban di posisi yang sama
    rng = random.Random(concept_id)
    for q in valid:
        right = q.options[q.answer_index]
        rng.shuffle(q.options)
        q.answer_index = q.options.index(right)
    deck.quiz = valid
    return fixes
