"""Pemeriksaan pasti (tanpa LLM): hal yang bisa dihitung tidak diserahkan ke penilaian model."""
from __future__ import annotations

import json
import random
import re

from stud_flow.models.decomposition_models import VerifiedConceptTree
from stud_flow.models.lesson_models import INTERACTIVE, SHOWING, Card, Lesson, LessonReview, Term
from stud_flow.models.slide_models import PedagogyAuditResult, SlideOutline
from stud_flow.store import slugify

PASS_THRESHOLD = 0.8
MAX_KEY_POINTS = 4
MAX_SLIDES = 10
MAX_CARD_WORDS = 35
SUBJECTS = ("Komputer", "Matematika", "Sains", "Kesehatan", "Ekonomi dan bisnis", "Sosial dan sejarah",
            "Bahasa dan seni", "Lainnya")
REQUIRED_SECTIONS = ("why", "core", "visual_hook", "disasters", "opportunities")
_GENERIC_VISUALS = {"", "none", "null", "n/a", "-", "image", "picture", "gambar", "visual", "foto"}


# ── Graf konsep ───────────────────────────────────────────────────────────────
def sanitize_tree(tree: VerifiedConceptTree) -> list[str]:
    """Buang ID ganda, dependensi ke konsep yang tidak ada / diri sendiri, dan siklus.

    Mengubah `tree` di tempat; mengembalikan daftar perbaikan untuk ditampilkan.
    """
    fixes: list[str] = []
    tree.subject = next((s for s in SUBJECTS if s.lower() == tree.subject.strip().lower()), "Lainnya")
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

    for fix in tree.corrections_log:  # pemeriksa kadang mencatat koreksi tanpa mengubah konsepnya
        c, field = unique.get(slugify(fix.concept_id)), fix.field_corrected
        if (c and field in ("name", "description", "core_truth", "why", "opportunities", "disasters")
                and fix.corrected.strip() and getattr(c, field).strip() == fix.original.strip()):
            setattr(c, field, fix.corrected.strip())
            fixes.append(f"koreksi diterapkan: {c.id}.{field}")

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

    # Terima sisi satu per satu; sisi yang menutup siklus dibuang. Daftar diurutkan dari yang paling
    # dasar, jadi sisi ke konsep yang lebih awal didahulukan.
    rank = {cid: i for i, cid in enumerate(unique)}
    accepted: dict[str, list[str]] = {cid: [] for cid in unique}
    links = [(c.id, dep) for c in unique.values() for dep in c.depends_on]
    for cid, dep in sorted(links, key=lambda x: rank[x[1]] > rank[x[0]]):
        if reaches(dep, cid):
            fixes.append(f"siklus diputus: {cid} -> {dep}")
        else:
            accepted[cid].append(dep)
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
def _tidy(value):
    """Tanda pisah panjang jadi koma; model tetap memakainya walau sudah dilarang."""
    if isinstance(value, str):
        return re.sub(r"(?<=\w)\s*—\s*(?=\w)|(?<=\S)\s+[—–]\s+(?=\S)", ", ", value)
    if isinstance(value, list):
        return [_tidy(v) for v in value]
    if isinstance(value, dict):
        return {k: v if k in ("code", "image_url") else _tidy(v) for k, v in value.items()}
    return value


_FIELD = re.compile(r"\s*\b(?:answer_index|image_url|image_credit|numbered|sources)\s*[:=]\s*[\w\[\]\"',-]*\.?")
_ENGLISH = {"the", "then", "we", "is", "are", "and", "of", "first", "this", "that", "you", "what", "with", "it"}


def _english(text: str) -> set[str]:
    return _ENGLISH & set(re.findall(r"[a-z]+", text.lower()))


def strip_leaks(lesson: Lesson) -> None:
    """Buang nama field dan catatan kerja berbahasa Inggris yang ikut tertulis di teks kartu berbahasa lain."""
    foreign = sum(len(_english(f"{c.title} {c.text}")) >= 2 for c in lesson.cards) * 2 < len(lesson.cards)

    def clean(text: str) -> str:
        text = _FIELD.sub("", text)
        if foreign:
            parts = re.split(r"(?<=[.!?])(\s+)", text)
            text = "".join(x for x in parts if len(_english(x)) < 3)
        return text.strip()

    for c in lesson.cards:
        c.text, c.why = clean(c.text), clean(c.why)
        for f in c.frames:
            f.note = clean(f.note)


def _words(text: str) -> int:
    return len(text.split())


def card_problem(c: Card) -> str:
    """Alasan kartu tidak bisa ditampilkan, atau "" bila lengkap."""
    if not c.title.strip():
        return "title kosong"
    if c.type == "choice":
        if len(c.options) < 2 or len(set(c.options)) != len(c.options):
            return "butuh minimal 2 options yang berbeda"
        if not 0 <= c.answer_index < len(c.options):
            return "answer_index di luar options"
    elif c.type == "order":
        if not 3 <= len(c.items) <= 6 or len(set(c.items)) != len(c.items):
            return "butuh 3 sampai 6 items yang berbeda"
    elif c.type == "match":
        if not 3 <= len(c.pairs) <= 5:
            return "butuh 3 sampai 5 pairs"
        if len({p.left for p in c.pairs}) != len(c.pairs) or len({p.right for p in c.pairs}) != len(c.pairs):
            return "sisi kiri dan kanan pairs tidak boleh ada yang sama"
    elif c.type == "cells":
        if not c.frames or any(not 1 <= len(f.values) <= 10 for f in c.frames):
            return "tiap frame butuh 1 sampai 10 values"
        if any(not a.isdigit() or int(a) >= len(f.values) for f in c.frames for a in f.active):
            return "active harus indeks 0-based yang ada di values"
    elif c.type == "flow":
        ids = {n.id for n in c.nodes}
        if not 2 <= len(ids) <= 9 or len(ids) != len(c.nodes):
            return "butuh 2 sampai 9 nodes dengan id berbeda"
        if not c.edges or any(e.source not in ids or e.target not in ids for e in c.edges):
            return "edges harus menunjuk id di nodes"
        if any(a not in ids for f in c.frames for a in f.active):
            return "active harus id di nodes"
    elif c.type == "code":
        lines = c.code.strip("\n").splitlines()
        if not 1 <= len(lines) <= 16:
            return "code harus 1 sampai 16 baris"
        if any(not a.isdigit() or not 1 <= int(a) <= len(lines) for f in c.frames for a in f.active):
            return "active harus nomor baris 1-based yang ada di code"
    elif c.type == "chart":
        if not 1 <= len(c.series) <= 5 or len(c.stops) < 2:
            return "butuh 1 sampai 5 series dan minimal 2 stops"
        if any(len(s.values) != len(c.series) or min(s.values) < 0 for s in c.stops):
            return "tiap stop butuh satu angka tidak negatif per series"
    elif c.type == "compare":
        if not 2 <= len(c.columns) <= 4 or not c.rows or any(len(r) != len(c.columns) for r in c.rows):
            return "butuh 2 sampai 4 columns dan tiap baris sama panjang"
    elif c.type == "image" and not c.image_url:
        return "image_url kosong"
    return ""


def finalize_lesson(
    lesson: Lesson, concept_id: str, concept_name: str, source_ids: set[str], image_urls: dict[str, str]
) -> list[str]:
    """Buang yang tidak sah, acak jawaban, dan kembalikan catatan untuk penulis (kosong = lolos)."""
    notes: list[str] = []
    lesson.concept_id, lesson.concept_name = concept_id, concept_name
    lesson.cards = [Card.model_validate(_tidy(c.model_dump())) for c in lesson.cards]
    strip_leaks(lesson)
    lesson.summary = _tidy(lesson.summary)
    lesson.terms = [Term.model_validate(_tidy(t.model_dump())) for t in lesson.terms if t.term.strip() and t.meaning.strip()][:7]
    rng = random.Random(concept_id)  # LLM hampir selalu menaruh jawaban di posisi yang sama
    good: list[Card] = []
    for i, c in enumerate(lesson.cards, 1):
        if c.type == "image" and c.image_url not in image_urls:
            notes.append(f"card {i} (image): image_url was not returned by the image tool")
            continue
        if problem := card_problem(c):
            notes.append(f"card {i} ({c.type}): {problem}")
            continue
        if c.type not in ("cells", "flow", "code"):
            c.frames = []  # model kadang mengisi bagian milik jenis kartu lain
        if c.type == "image":
            c.image_credit = image_urls[c.image_url]
        if c.type == "choice":
            right = c.options[c.answer_index]
            rng.shuffle(c.options)
            c.answer_index = c.options.index(right)
        if _words(c.text) > MAX_CARD_WORDS:
            notes.append(f"card {i}: text has {_words(c.text)} words, the limit is {MAX_CARD_WORDS}")
        c.sources = [x for x in dict.fromkeys(x.strip().strip("[]") for x in c.sources) if x in source_ids]
        good.append(c)
    lesson.cards = good
    kinds = [c.type for c in good]
    if len(good) < 6:
        notes.append(f"only {len(good)} usable cards, 7 to 9 are needed")
    if sum(k in INTERACTIVE for k in kinds) < 3:
        notes.append("at least 3 cards must be choice, order or match")
    if len({k for k in kinds if k in SHOWING}) < 2:
        notes.append("at least 2 different showing types are needed (cells, flow, code, chart, compare, image)")
    if kinds.count("say") > 1:
        notes.append("at most 1 say card")
    return notes


def card_without_answer(c: Card) -> str:
    """Kartu untuk pemeriksa; kunci dan penjelasan soal pilihan disembunyikan."""
    data = c.model_dump(exclude_defaults=True, exclude={"sources", "answer_index", "why"} if c.type == "choice" else {"sources"})
    if c.type == "choice":
        data["options"] = {chr(65 + i): o for i, o in enumerate(c.options)}
    return json.dumps(data, ensure_ascii=False)


def wrong_cards(cards: list[Card], review: LessonReview) -> dict[int, str]:
    """Nomor kartu -> alasan. Soal pilihan salah bila jawaban pemeriksa tidak persis sama dengan kuncinya."""
    wrong: dict[int, str] = {}
    for r in review.checks:
        if not 1 <= r.card <= len(cards):
            continue
        c = cards[r.card - 1]
        if c.type != "choice":
            if r.mistake.strip():
                wrong[r.card] = r.mistake.strip()
            continue
        found = {x.strip().upper()[:1] for x in r.correct_options if x.strip()}
        if found != {chr(65 + c.answer_index)}:
            picked = [c.options[ord(x) - 65] for x in sorted(found) if 0 <= ord(x) - 65 < len(c.options)]
            wrong[r.card] = (f"marked answer is {c.options[c.answer_index]!r}, but an expert who solved it blind "
                             f"found {picked or 'no correct option'}. {r.mistake or r.working}")
    return wrong
