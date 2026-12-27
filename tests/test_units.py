"""Tes tanpa jaringan dan tanpa LLM."""
import json
import re

import fitz
import pytest
from fastapi.testclient import TestClient

from stud_flow import checks, exporter, sources, store, view, web
from stud_flow.language import detect_language
from stud_flow.llm import missing_models
from stud_flow.models import (
    Comparison, ComplianceScores, PedagogyAuditResult, QuizItem, SlideDeck, SlideItem, SlideOutline,
    SlideSection, ValidatedConcept, VerifiedConceptTree,
)
from stud_flow.runner import parse_json_as, run_crew


def concept(cid, deps=(), name=None):
    return ValidatedConcept(id=cid, name=name or cid, description="d", core_truth="c", is_core=True, why="w",
                            opportunities="o", disasters="d", depends_on=list(deps))


def outline(key_points=2, visual="flowchart", slides=1):
    return SlideOutline(concept_id="x", concept_name="x", total_estimated_slides=5, visual_density_score=1, sections=[
        SlideSection(section_type=t, key_points=["a"] * key_points, estimated_slides=slides, visual_type=visual,
                     cognitive_load="low") for t in checks.REQUIRED_SECTIONS])


def audit(out, llm=1.0, notes=()):
    return PedagogyAuditResult(overall_score=0.1, passed=False, revision_notes=list(notes), slide_outline=out,
                               compliance_scores=ComplianceScores(cognitive_load=llm, dual_coding=llm,
                                                                  pareto_focus=llm, self_contained=llm))


# ── bahasa ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,lang", [
    ("Introduction to abundance and guidance systems", "English"),
    ("A redundancy course in networks", "English"),
    ("Kursus dasar jaringan komputer", "Bahasa Indonesia"),
    ("Mata kuliah yang membahas struktur data", "Bahasa Indonesia"),
])
def test_language(text, lang):
    assert detect_language(text) == lang


# ── graf ──────────────────────────────────────────────────────────────────────
def test_sanitize_tree_fixes_graph():
    tree = VerifiedConceptTree(integrity_score=1, verified_concept_tree=[
        concept("a", ["c", "a", "ghost"]), concept("b", ["a"]), concept("c", ["b"]), concept("b"), concept("X'); y")])
    fixes = checks.sanitize_tree(tree)
    graph = {c.id: c.depends_on for c in tree.verified_concept_tree}
    assert list(graph) == ["a", "b", "c", "x-y"]
    assert fixes and "ghost" not in graph["a"]

    def depth(n, path=()):
        assert n not in path, "masih ada siklus"
        for d in graph[n]:
            depth(d, path + (n,))
    for n in graph:
        depth(n)


# ── audit ─────────────────────────────────────────────────────────────────────
def test_countable_rules_override_llm():
    good = audit(outline(), llm=1.0)
    checks.finalize_audit(good)
    assert good.passed and good.overall_score == 1.0

    bad = audit(outline(key_points=6), llm=1.0)  # LLM bilang sempurna, padahal 5 bagian melanggar
    checks.finalize_audit(bad)
    assert not bad.passed and bad.compliance_scores.cognitive_load == 0 and "6 key_points" in bad.revision_notes[0]


def test_retry_feeds_notes_back_and_keeps_best(monkeypatch):
    import stud_flow.main as m

    seen, scores = [], iter([0.7, 0.2, 0.1, 0.1])

    def fake(make_crew, inputs, model, attempts=2):
        seen.append(dict(inputs))
        s = next(scores)
        return audit(outline(), llm=s, notes=[f"catatan {len(seen)}"])

    monkeypatch.setattr(m, "run_crew", fake)
    monkeypatch.setattr(m, "MAX_FRAMING_RETRIES", 3)
    best = m.StudFlow()._frame_and_audit(concept("x"))
    assert len(seen) == 4
    assert "catatan 1" in seen[1]["revision_context"] and "Previous outline" in seen[1]["revision_context"]
    assert best.compliance_scores.pareto_focus == 0.7


# ── deck ──────────────────────────────────────────────────────────────────────
def test_finalize_deck_drops_invented_sources_and_images():
    deck = SlideDeck(concept_id="salah", concept_name="salah", total_slides=99, slides=[
        SlideItem(slide_number=7, section_type="why", title="t", body=[], sources=["[S1]", "S9"],
                  illustration_url="https://karangan/x.png"),
        SlideItem(slide_number=8, section_type="core", title="t", body=[], illustration_url="https://asli/y.png"),
    ])
    deck.quiz = [QuizItem(question="q", options=["a", "b"], answer_index=i, explanation="e") for i in (1, 2)]
    a = deck.slides[0]
    a.comparison = Comparison(columns=["a", "b"], rows=[["1"]])
    checks.finalize_deck(deck, "x", "X", {"S1"}, {"https://asli/y.png": "Ani, CC BY"})
    a, b = deck.slides
    assert a.comparison is None and [q.options[q.answer_index] for q in deck.quiz] == ["b"]
    assert (deck.concept_id, deck.total_slides, a.slide_number) == ("x", 2, 1)
    assert a.sources == ["S1"] and a.illustration_url == ""
    assert b.illustration_url and b.illustration_attribution == "Ani, CC BY"


# ── sumber ────────────────────────────────────────────────────────────────────
@pytest.fixture
def books(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "CACHE_DIR", tmp_path / "cache")
    doc = fitz.open()
    for text in ("A linked list stores each element in a node that points to the next node in memory. " * 3,
                 "Quicksort partitions the array around a pivot element and then recurses on both sides. " * 3):
        doc.new_page().insert_textbox((50, 50, 550, 700), text)
    doc.set_toc([[1, "Linked Lists", 1], [1, "Sorting", 2]])
    doc.save(tmp_path / "buku.pdf")
    return tmp_path


def test_library_search_gives_page_and_filters_irrelevant(books):
    lib = sources.Library(books)
    hit = lib.search("linked lists", 1, ["linked list"])[0]
    assert hit.locator == "hal. 1, Linked Lists"
    assert lib.search("photosynthesis", 3, ["photosynthesis"]) == []
    assert lib.search("array photosynthesis", 3, ["photosynthesis array"]) == []
    assert "Sorting (hal. 2)" in lib.outline()
    assert sources.Library(books).search("pivot", 1)  # dari cache


def test_no_books_no_web_is_fine(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "_library", sources.Library(tmp_path))
    monkeypatch.setenv("STUD_WEB_SOURCES", "0")
    assert sources.gather(["linked list"]) == []
    assert "tidak ada sumber" in sources.format_passages([])


# ── runner & llm ──────────────────────────────────────────────────────────────
def test_parse_json_tolerates_prose():
    raw = 'Berikut {hasil}:\n```json\n{"concept_id":"x","concept_name":"X","slides":[],"total_slides":0}\n```'
    assert parse_json_as(raw, SlideDeck).concept_id == "x"
    assert parse_json_as("bukan json", SlideDeck) is None


def test_run_crew_retries_then_fails():
    calls = []

    def crew():
        calls.append(1)
        raise ConnectionError("putus")

    with pytest.raises(RuntimeError, match="2 percobaan"):
        run_crew(crew, {}, SlideDeck)
    assert len(calls) == 2


def test_missing_models():
    assert missing_models({"openrouter/a/b", "openrouter/c/d", "gemini/x"}, {"a/b"}) == ["openrouter/c/d"]


def test_crews_build():
    from stud_flow.crews.decomposition_crew.decomposition_crew import DecompositionCrew
    from stud_flow.crews.slide_content_crew.slide_content_crew import CourseIntroCrew, SlideContentCrew
    from stud_flow.crews.slide_framing_crew.slide_framing_crew import SlideFramingCrew

    sizes = [len(c().crew().tasks) for c in (DecompositionCrew, SlideFramingCrew, SlideContentCrew, CourseIntroCrew)]
    assert sizes == [4, 2, 1, 1]


# ── viewer ────────────────────────────────────────────────────────────────────
CONCEPTS = [{"id": "tree", "name": "Tree"}, {"id": "binary-tree", "name": "Binary Tree"}]


def test_linkify_longest_name_no_nesting():
    out = view.linkify_text("Binary Tree adalah tree; subtree bukan.", CONCEPTS)
    assert re.findall(r'data-concept="([\w-]+)">([^<]+)</a>', out) == [("binary-tree", "Binary Tree"), ("tree", "tree")]
    assert out.count("<a") == out.count("</a>") == 2


def test_linkify_escapes_code_and_skips_self():
    out = view.linkify_text("vector<int> v; if (a<b && c>d) `Tree<T>` <img onerror=x>", CONCEPTS)
    assert "vector&lt;int&gt;" in out and "<code>Tree&lt;T&gt;</code>" in out and "<img" not in out
    assert "<a" not in view.linkify_text("Tree", CONCEPTS, own_id="tree")


def make_course(**extra):
    slide = SlideItem(slide_number=1, section_type="why", title="</script>Tree", body=["Binary Tree <b>"],
                      illustration_url="javascript:alert(1)").model_dump()
    deck = {"concept_id": "tree", "concept_name": "Tree", "slides": [slide], "total_slides": 1, "references": []}
    return {"course_name": "A & B", "course_description": "", "concept_tree": {
        "verified_concept_tree": [c | {"depends_on": []} for c in CONCEPTS]}, "slide_decks": [deck], **extra}


def test_view_is_safe_and_marks_unwritten_concepts():
    a, b = view.build_view(make_course(slug="a-b"))["concepts"]
    assert a["ready"] and not b["ready"]
    s = a["sections"][0]
    assert s["title"] == "&lt;/script&gt;Tree" and s["image"] is None
    assert s["body"] == ['<a class="concept-link" data-concept="binary-tree">Binary Tree</a> &lt;b&gt;']


def test_export_is_one_file(tmp_path):
    page = exporter.write_viewer(make_course(slug="a-b"), tmp_path / "v.html").read_text()
    assert "<title>A &amp; B</title>" in page and "/static/" not in page
    data = re.search(r"window\.STUD_DATA = (.*);</script>", page)[1]
    assert "<" not in data and json.loads(data)["name"] == "A & B"


# ── store & web ───────────────────────────────────────────────────────────────
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUD_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("STUD_ADMIN_TOKEN", "rahasia")
    monkeypatch.setattr(web.Worker, "submit", lambda self, slug: None)
    return TestClient(web.create_app())


def test_every_result_has_its_own_endpoints(client):
    slug = store.create(make_course(), status="done")["slug"]
    assert slug == "a-b" and store.create(make_course(), status="done")["slug"] == "a-b-2"
    assert "<title>A &amp; B</title>" in client.get("/c/a-b").text
    assert "<title>Tree · A &amp; B</title>" in client.get("/c/a-b/tree").text
    assert client.get("/api/courses/a-b").json()["concepts"][0]["id"] == "tree"
    assert "STUD_DATA" in client.get("/api/courses/a-b/export").text
    assert {c["slug"] for c in client.get("/api/courses").json()} == {"a-b", "a-b-2"}
    for missing in ("/c/x", "/c/a-b/x", "/api/courses/x", "/api/courses/..%2F..%2Fpyproject"):
        assert client.get(missing).status_code == 404


def test_create_needs_token_and_respects_queue(client):
    body, auth = {"course_name": "Struktur Data"}, {"X-Admin-Token": "rahasia"}
    assert client.post("/api/courses", json=body).status_code == 401
    assert client.post("/api/courses", json={"course_name": ""}, headers=auth).status_code == 422
    for _ in range(web.MAX_QUEUE):
        assert client.post("/api/courses", json=body, headers=auth).status_code == 202
    assert client.post("/api/courses", json=body, headers=auth).status_code == 429
    assert client.post("/api/courses/struktur-data/resume", headers=auth).status_code == 409


def test_public_server_without_token_cannot_create(client, monkeypatch):
    monkeypatch.delenv("STUD_ADMIN_TOKEN")
    assert client.post("/api/courses", json={"course_name": "Struktur Data"}).status_code == 403


def test_crash_and_restart_become_resumable(client, monkeypatch):
    slug = store.create({"course_name": "Struktur Data"})["slug"]
    monkeypatch.setattr(web.subprocess, "call", lambda *a, **k: 1)
    client.app.state.worker.run(slug)
    assert store.load(slug)["status"] == "failed"
    auth = {"X-Admin-Token": "rahasia"}
    assert client.post(f"/api/courses/{slug}/resume", headers=auth).status_code == 202
    web.create_app()
    assert store.load(slug)["status"] == "failed" and "dimulai ulang" in store.load(slug)["message"]


def test_resume_only_writes_missing_concepts(tmp_path, monkeypatch):
    import stud_flow.main as m

    monkeypatch.setenv("STUD_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(m, "preflight", lambda: None)
    monkeypatch.setattr(m.sources, "library", lambda: sources.Library(tmp_path))
    written, broken = [], {"c"}

    def content(self, c, audit, label=""):
        if c.id in broken:
            raise RuntimeError("LLM putus")
        written.append(c.id)
        return SlideDeck(concept_id=c.id, concept_name=c.name, slides=[], total_slides=0)

    monkeypatch.setattr(m.StudFlow, "_frame_and_audit", lambda self, c, label="": audit(outline()))
    monkeypatch.setattr(m.StudFlow, "_generate_content", content)
    tree = VerifiedConceptTree(integrity_score=1, verified_concept_tree=[concept("a"), concept("b"), concept("c")])
    done = SlideDeck(concept_id="a", concept_name="a", slides=[], total_slides=0).model_dump()
    gate = SlideDeck(concept_id="g", concept_name="g", slides=[], total_slides=0).model_dump()
    slug = store.create({"course_name": "Uji", "concept_tree": tree.model_dump(), "slide_decks": [done],
                         "gateway_deck": gate})["slug"]
    monkeypatch.setattr("sys.argv", ["kickoff", "--slug", slug])
    with pytest.raises(Exception, match="c"):
        m.kickoff()
    assert written == ["b"] and store.load(slug)["status"] == "failed"
    broken.clear()
    m.kickoff()
    course = store.load(slug)
    assert written == ["b", "c"] and course["status"] == "done"
    assert [d["concept_id"] for d in course["slide_decks"]] == ["a", "b", "c"]
    assert (tmp_path / f"{slug}.html").exists()
