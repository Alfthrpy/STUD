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
    Card, ComplianceScores, Lesson, LessonReview, PedagogyAuditResult, SlideOutline, SlideSection, ValidatedConcept, VerifiedConceptTree,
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


def test_cycle_keeps_link_to_the_more_basic_concept():
    tree = VerifiedConceptTree(integrity_score=1, verified_concept_tree=[concept("array", ["stack"]), concept("stack", ["array"])])
    checks.sanitize_tree(tree)
    assert [c.depends_on for c in tree.verified_concept_tree] == [[], ["array"]]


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


# ── lesson ────────────────────────────────────────────────────────────────────
SAY = {"type": "say", "title": "t"}
CHOICE = {"type": "choice", "title": "t", "options": ["a", "b"], "answer_index": 1}
CELLS = {"type": "cells", "title": "t", "frames": [{"note": "n", "values": ["1", "2"], "active": ["1"]}]}
FLOW = {"type": "flow", "title": "t", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
        "edges": [{"source": "a", "target": "b"}]}


@pytest.mark.parametrize("card", [
    SAY, CHOICE, CELLS, FLOW,
    {"type": "order", "title": "t", "items": ["a", "b", "c"]},
    {"type": "match", "title": "t", "pairs": [{"left": x, "right": x * 2} for x in "abc"]},
    {"type": "code", "title": "t", "code": "a\nb", "frames": [{"note": "n", "active": ["2"]}]},
    {"type": "chart", "title": "t", "series": ["a"], "stops": [{"label": "x", "values": [1]}, {"label": "y", "values": [2]}]},
    {"type": "compare", "title": "t", "columns": ["a", "b"], "rows": [["1", "2"]]},
])
def test_complete_cards_pass(card):
    assert checks.card_problem(Card(**card)) == ""


@pytest.mark.parametrize("card", [
    CHOICE | {"answer_index": 2}, CHOICE | {"options": ["a", "a"]},
    {"type": "order", "title": "t", "items": ["a", "a", "b"]},
    {"type": "match", "title": "t", "pairs": [{"left": x, "right": "sama"} for x in "abc"]},
    CELLS | {"frames": [{"note": "n", "values": ["1"], "active": ["1"]}]},
    FLOW | {"edges": [{"source": "a", "target": "hilang"}]},
    {"type": "code", "title": "t", "code": "a", "frames": [{"note": "n", "active": ["0"]}]},
    {"type": "chart", "title": "t", "series": ["a", "b"], "stops": [{"label": "x", "values": [1]}] * 2},
    {"type": "compare", "title": "t", "columns": ["a", "b"], "rows": [["1"]]},
    {"type": "image", "title": "t"},
])
def test_broken_cards_are_caught(card):
    assert checks.card_problem(Card(**card))


def test_finalize_lesson_drops_the_invented_and_reports_it():
    lesson = Lesson(cards=[
        Card(**CHOICE | {"title": "Array — kotak", "sources": ["[S1]", "S9"]}), Card(**CHOICE | {"answer_index": 7}),
        Card(type="image", title="t", image_url="https://karangan/x.png"),
        Card(type="image", title="t", image_url="https://asli/y.png")])
    notes = checks.finalize_lesson(lesson, "x", "X", {"S1"}, {"https://asli/y.png": "Ani, CC BY"})
    quiz, image = lesson.cards
    assert quiz.options[quiz.answer_index] == "b" and quiz.sources == ["S1"] and quiz.title == "Array, kotak"
    assert image.image_credit == "Ani, CC BY" and lesson.concept_id == "x"
    assert any("card 2" in n for n in notes) and any("card 3" in n for n in notes) and any("usable" in n for n in notes)


def test_good_lesson_has_no_notes():
    cards = [Card(**c) for c in (CHOICE, CELLS, SAY, CHOICE, FLOW, CHOICE)]
    assert checks.finalize_lesson(Lesson(cards=cards), "x", "X", set(), {}) == []


def test_checker_answers_blind_and_code_compares():
    cards = [Card(**c) for c in (CHOICE, CHOICE, CHOICE, CELLS)]
    assert "answer" not in checks.card_without_answer(cards[0]) and "why" not in checks.card_without_answer(cards[0])
    review = LessonReview(checks=[
        {"card": 1, "correct_options": ["B"], "mistake": "gaya"}, {"card": 2, "correct_options": ["a"]},
        {"card": 3, "correct_options": ["A", "B"]}, {"card": 4, "mistake": ""}, {"card": 9, "mistake": "x"}])
    assert list(checks.wrong_cards(cards, review)) == [2, 3]


def test_lesson_is_rewritten_with_notes(monkeypatch):
    import stud_flow.main as m
    seen = []

    def fake(make, inputs, model):
        if model is LessonReview:
            return LessonReview(checks=[{"card": 2, "mistake": "kotaknya keliru"}] if len(seen) == 1 else [])
        seen.append(inputs["revision_context"])
        return Lesson(cards=[Card(**c) for c in ((CHOICE, CELLS, SAY, CHOICE) if len(seen) == 1 else
                                                (CHOICE, CELLS, SAY, CHOICE, FLOW, CHOICE))])

    monkeypatch.setattr(m, "run_crew", fake)
    monkeypatch.setattr(m.sources, "gather", lambda terms: [])
    lesson = m.StudFlow()._generate_content(concept("x"), audit(outline()), "")
    assert len(lesson.cards) == 6 and len(seen) == 2 and "usable cards" in seen[1] and "kotaknya keliru" in seen[1]


# ── runner & llm ──────────────────────────────────────────────────────────────
def test_parse_json_tolerates_prose():
    raw = 'Berikut {hasil}:\n```json\n{"concept_id":"x","cards":[]}\n```'
    assert parse_json_as(raw, Lesson).concept_id == "x"
    assert parse_json_as("bukan json", Lesson) is None


def test_run_crew_retries_then_fails():
    calls = []

    def crew():
        calls.append(1)
        raise ConnectionError("putus")

    with pytest.raises(RuntimeError, match="2 percobaan"):
        run_crew(crew, {}, Lesson)
    assert len(calls) == 2


def test_missing_models():
    assert missing_models({"openrouter/a/b", "openrouter/c/d", "gemini/x"}, {"a/b"}) == ["openrouter/c/d"]


def test_crews_build():
    from stud_flow.crews.decomposition_crew.decomposition_crew import DecompositionCrew
    from stud_flow.crews.slide_content_crew.slide_content_crew import LessonCheckCrew, SlideContentCrew
    from stud_flow.crews.slide_framing_crew.slide_framing_crew import SlideFramingCrew

    sizes = [len(c().crew().tasks) for c in (DecompositionCrew, SlideFramingCrew, SlideContentCrew, LessonCheckCrew)]
    assert sizes == [4, 2, 1, 1]


# ── viewer ────────────────────────────────────────────────────────────────────
CONCEPTS = [{"id": "tree", "name": "Tree"}, {"id": "binary-tree", "name": "Binary Tree"}]


def make_course(**extra):
    lesson = Lesson(concept_id="tree", concept_name="Tree", cards=[
        Card(type="say", title="</script>Tree"), Card(type="image", title="t", image_url="javascript:alert(1)")])
    return {"course_name": "A & B", "course_description": "", "concept_tree": {
        "verified_concept_tree": [c | {"depends_on": []} for c in CONCEPTS]}, "lessons": [lesson.model_dump()], **extra}


def test_view_marks_unwritten_concepts_and_drops_unsafe_images():
    a, b = view.build_view(make_course(slug="a-b"))["concepts"]
    assert a["ready"] and not b["ready"] and [c["type"] for c in a["cards"]] == ["say"]


def test_old_slide_results_still_open():
    slide = {"title": "Kenapa", "body": ["Satu.", "Dua.", "Tiga."], "sources": []}
    quiz = {"question": "q", "options": ["a", "b"], "answer_index": 0, "explanation": "e"}
    old = {"concept_id": "nama lain", "concept_name": "Tree", "slides": [slide], "quiz": [quiz]}
    a, _ = view.build_view(make_course(slug="a-b", lessons=None, slide_decks=[old]))["concepts"]
    assert [c["type"] for c in a["cards"]] == ["say", "choice"]


def test_export_is_one_file(tmp_path):
    page = exporter.write_viewer(make_course(slug="a-b"), tmp_path / "v.html").read_text()
    assert "<title>A &amp; B</title>" in page and "/static/" not in page
    data = re.search(r"window\.STUD_DATA = (.*);</script>", page)[1]
    assert "<" not in data and json.loads(data)["name"] == "A & B"


def test_whole_catalog_is_one_file(client, tmp_path):
    slug = store.create(make_course(), status="done")["slug"]
    store.create(make_course())  # belum selesai: tidak ikut
    page = exporter.write_catalog(tmp_path / "k.html").read_text()
    data = json.loads(re.search(r"window\.STUD_DATA = (.*);</script>", page)[1])
    assert [r["slug"] for r in data["rows"]] == [c["slug"] for c in data["courses"]] == [slug]


# ── store & web ───────────────────────────────────────────────────────────────
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUD_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("STUD_ADMIN_TOKEN", "rahasia")
    monkeypatch.setattr(web.Worker, "submit", lambda self, slug: None)
    monkeypatch.setattr(store, "CATALOG", tmp_path / "katalog")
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


def test_catalog_is_served_read_only_and_keeps_its_slug(client):
    slug = store.create(make_course(), status="done")["slug"]
    store.add_to_catalog(slug)
    (store.courses_dir() / f"{slug}.json").unlink()
    assert client.get("/c/a-b/tree").status_code == 200
    assert [(c["slug"], c["subject"], c["names"][0]) for c in client.get("/api/courses").json()] == [("a-b", "Lainnya", "Tree")]
    assert store.create(make_course())["slug"] == "a-b-2"
    with pytest.raises(ValueError):
        store.add_to_catalog("a-b-2")


def test_shipped_catalog_is_complete():
    for path in store.CATALOG.glob("*.json"):
        course = json.loads(path.read_text(encoding="utf-8"))
        shown = view.build_view(course)["concepts"]
        assert all(c["why"] and c["uses"] and c["pitfall"] for c in shown), path.name
        assert all(len(c["terms"]) >= 3 for c in shown), path.name
        assert course["slug"] == path.stem and course["status"] == "done" and all(c["ready"] for c in shown), path.name
        assert course["concept_tree"]["subject"] in checks.SUBJECTS
        for lesson in course["lessons"]:
            assert not [p for c in lesson["cards"] if (p := checks.card_problem(Card(**c)))], path.name


def test_create_needs_token_and_respects_queue(client):
    body, auth = {"course_name": "Struktur Data"}, {"X-Admin-Token": "rahasia"}
    assert client.post("/api/courses", json=body).status_code == 403
    assert client.post("/api/courses", json=body, headers={"X-Admin-Token": "salah"}).status_code == 401
    assert client.post("/api/courses", json={"course_name": ""}, headers=auth).status_code == 422
    for _ in range(web.MAX_QUEUE):
        assert client.post("/api/courses", json=body, headers=auth).status_code == 202
    assert client.post("/api/courses", json=body, headers=auth).status_code == 429
    assert client.post("/api/courses/struktur-data/resume", json={}, headers=auth).status_code == 409


@pytest.fixture
def public(client, monkeypatch):
    monkeypatch.setenv("STUD_PUBLIC_QUOTA", "3")
    monkeypatch.setenv("STUD_IP_HEADER", "x-forwarded-for")
    monkeypatch.setattr(web, "MAX_QUEUE", 99)

    def visitor(ip="1.1.1.1"):
        c = TestClient(web.create_app(), base_url="https://testserver", headers={"x-forwarded-for": f"9.9.9.9, {ip}"})
        assert c.get("/api/config").json()["left"] == 3
        return c
    return visitor


ASK = {"course_name": "Fotosintesis", "max_concepts": 40}


def test_public_gets_three_maps_then_stops(public):
    c = public()
    slugs = [c.post("/api/courses", json=ASK).json()["slug"] for _ in range(3)]
    refused = c.post("/api/courses", json=ASK)
    assert refused.status_code == 429 and "3 peta" in refused.json()["detail"]
    assert c.get("/api/config").json()["left"] == 0
    saved = store.load(slugs[0])
    assert saved["max_concepts"] == 6 and saved["public"] and saved["owner"] not in c.get(f"/api/courses/{slugs[0]}").text


def test_clearing_or_forging_the_cookie_does_not_help(public):
    c = public()
    c.cookies.clear()
    assert c.post("/api/courses", json=ASK).status_code == 429
    c.cookies.set("stud_visitor", "a" * 24 + "." + "b" * 32)
    assert c.post("/api/courses", json=ASK).status_code == 429
    made = 0
    for _ in range(5):  # cookie baru terus, IP sama
        fresh = public()
        made += sum(fresh.post("/api/courses", json=ASK).status_code == 202 for _ in range(3))
    assert made == 9
    assert public(ip="2.2.2.2").post("/api/courses", json=ASK).status_code == 202


def test_daily_cap_covers_everyone(public, monkeypatch):
    monkeypatch.setenv("STUD_PUBLIC_DAILY", "4")
    codes = [public(ip=f"1.1.1.{i}").post("/api/courses", json=ASK).status_code for i in range(3)]
    c = public(ip="5.5.5.5")
    codes += [c.post("/api/courses", json=ASK).status_code for _ in range(2)]
    assert codes == [202, 202, 202, 202, 429] and c.get("/api/config").json()["left"] == 0


def test_failed_run_gives_the_quota_back_and_hides_secrets(public, monkeypatch):
    c = public()
    slug = c.post("/api/courses", json=ASK).json()["slug"]
    seen = []
    monkeypatch.setattr(web.subprocess, "call", lambda *a, **k: seen.append(k["env"]) or 1)
    c.app.state.worker.run(slug)
    assert c.get("/api/config").json()["left"] == 3 and len(seen) == 2 and "STUD_ADMIN_TOKEN" not in seen[0]
    assert slug not in [r["slug"] for r in c.get("/api/courses").json()]
    from stud_flow.main import public_message
    assert "sk-or" not in public_message(RuntimeError("401 key sk-or-v1-abc salah"))


def test_public_cannot_do_admin_things(public):
    c = public()
    slug = store.create(make_course(), status="done")["slug"]
    assert c.post(f"/api/courses/{slug}/hide", json={}).status_code == 401
    assert c.post(f"/api/courses/{slug}/resume", json={}).status_code == 401
    assert c.post(f"/api/courses/{slug}/hide", json={}, headers={"X-Admin-Token": "rahasia"}).status_code == 200
    assert c.get(f"/c/{slug}").status_code == 404 and c.get("/api/courses").json() == []
    assert c.get("/api/docs").status_code == 404
    assert c.post("/api/courses", content="x" * 20_000).status_code == 413
    assert "script-src 'self';" in c.get("/").headers["content-security-policy"]


def test_screening_blocks_and_fails_closed(monkeypatch):
    from stud_flow import screening
    answers = iter(['{"allow": true, "reason": ""}', '```json\n{"allow": false, "reason": "Bukan topik belajar."}\n```', "boleh", "boleh"])
    monkeypatch.setattr(screening, "get_llm", lambda *a, **k: type("L", (), {"call": lambda self, p: next(answers)})())
    screening.screen("Fotosintesis", "")
    with pytest.raises(screening.TopicRejected, match="Bukan topik"):
        screening.screen("x", "")
    with pytest.raises(RuntimeError):
        screening.screen("x", "")


def test_backup_uploads_only_changes_and_retries(tmp_path):
    from stud_flow.web import backup
    calls = []

    class Api:
        def upload_folder(self, **k):
            calls.append(k)
            if len(calls) == 1:
                raise OSError("putus")
    (tmp_path / "courses").mkdir()
    saved = backup.stamp(tmp_path)
    (tmp_path / "courses" / "a.json").write_text("{}")
    (tmp_path / ".secret").write_text("x")
    assert backup.push(Api(), "a/b", tmp_path, saved) == saved
    saved = backup.push(Api(), "a/b", tmp_path, saved)
    assert len(saved) == 1 and backup.push(Api(), "a/b", tmp_path, saved) == saved and len(calls) == 2


def test_public_server_without_token_cannot_create(client, monkeypatch):
    monkeypatch.delenv("STUD_ADMIN_TOKEN")
    assert client.post("/api/courses", json={"course_name": "Struktur Data"}).status_code == 403


def test_crash_and_restart_become_resumable(client, monkeypatch):
    slug = store.create({"course_name": "Struktur Data"})["slug"]
    monkeypatch.setattr(web.subprocess, "call", lambda *a, **k: 1)
    client.app.state.worker.run(slug)
    assert store.load(slug)["status"] == "failed"
    auth = {"X-Admin-Token": "rahasia"}
    assert client.post(f"/api/courses/{slug}/resume", json={}, headers=auth).status_code == 202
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
        return Lesson(concept_id=c.id, concept_name=c.name, cards=[])

    monkeypatch.setattr(m.StudFlow, "_frame_and_audit", lambda self, c, label="": audit(outline()))
    monkeypatch.setattr(m.StudFlow, "_generate_content", content)
    tree = VerifiedConceptTree(integrity_score=1, verified_concept_tree=[concept("a"), concept("b"), concept("c")])
    done = Lesson(concept_id="a", concept_name="a", cards=[]).model_dump()
    slug = store.create({"course_name": "Uji", "concept_tree": tree.model_dump(), "lessons": [done]})["slug"]
    monkeypatch.setattr("sys.argv", ["kickoff", "--slug", slug])
    with pytest.raises(Exception, match="c"):
        m.kickoff()
    assert written == ["b"] and store.load(slug)["status"] == "failed"
    broken.clear()
    m.kickoff()
    course = store.load(slug)
    assert written == ["b", "c"] and course["status"] == "done"
    assert [d["concept_id"] for d in course["lessons"]] == ["a", "b", "c"]
    assert (tmp_path / f"{slug}.html").exists()


def test_log_tail_hides_keys(tmp_path, monkeypatch):
    from stud_flow.web import log_tail

    monkeypatch.setenv("OPENROUTER_API_KEY", "rahasia-pendek")
    log = tmp_path / "a.log"
    log.write_text("lama\n" * 20 + "\nError 401 rahasia-pendek sk-or-v1-abcdef123456 hf_abcdef123456\n", encoding="utf-8")
    tail = log_tail(log)
    assert "Error 401" in tail and "rahasia" not in tail and "abcdef" not in tail


def test_strip_leaks_removes_field_names_and_stray_english():
    from stud_flow.checks import strip_leaks
    from stud_flow.models.lesson_models import Card, Lesson

    def lesson(*texts):
        cards = [Card(type="say", title="A", text=t) for t in texts]
        return Lesson(concept_id="a", concept_name="A", cards=cards, summary=[])

    indo = lesson("Gempa juga begitu. Guessed first, then we see the real scale.", "Lebih mematikan. answer_index: 1",
                  "Mainkan The Sims, lalu bandingkan. Data 3.5 km/s.")
    strip_leaks(indo)
    assert [c.text for c in indo.cards] == ["Gempa juga begitu.", "Lebih mematikan.", "Mainkan The Sims, lalu bandingkan. Data 3.5 km/s."]
    english = lesson("This is the first step, and then we wait.", "What is the size of this array?")
    strip_leaks(english)
    assert english.cards[0].text == "This is the first step, and then we wait."


def test_logged_correction_is_applied_to_the_concept():
    c = concept("a").model_copy(update={"disasters": "30.000 kali"})
    log = {"concept_id": "a", "field_corrected": "disasters", "original": "30.000 kali", "corrected": "sejuta kali", "reason": "x"}
    ids = {**log, "field_corrected": "id", "original": "a", "corrected": "b"}
    tree = VerifiedConceptTree(integrity_score=1, verified_concept_tree=[c], corrections_log=[log, ids])
    checks.sanitize_tree(tree)
    assert (tree.verified_concept_tree[0].id, tree.verified_concept_tree[0].disasters) == ("a", "sejuta kali")
