import json

from stud_flow.demo_support import (
    DEFAULT_COURSE_DESCRIPTION,
    DEFAULT_COURSE_NAME,
    build_run_env,
    clean_log_lines,
    current_activity,
    discover_results,
    interactive_html_for,
    pdf_export_for,
    FeedRow,
    LogEvent,
    feed_sections,
    group_log_events,
    load_run_metrics,
    log_path_for,
    next_run_dir,
    parse_events,
    resolve_course_inputs,
)


# ── resolve_course_inputs ──────────────────────────────────────────────

def test_resolve_course_inputs_uses_env_when_present():
    env = {"COURSE_NAME": "Basis Data", "COURSE_DESCRIPTION": "Tentang SQL"}
    name, desc = resolve_course_inputs(env)
    assert name == "Basis Data"
    assert desc == "Tentang SQL"


def test_resolve_course_inputs_falls_back_to_defaults():
    name, desc = resolve_course_inputs({})
    assert name == DEFAULT_COURSE_NAME
    assert desc == DEFAULT_COURSE_DESCRIPTION


def test_resolve_course_inputs_treats_blank_as_missing():
    name, desc = resolve_course_inputs({"COURSE_NAME": "   ", "COURSE_DESCRIPTION": ""})
    assert name == DEFAULT_COURSE_NAME
    assert desc == DEFAULT_COURSE_DESCRIPTION


# ── build_run_env ──────────────────────────────────────────────────────

def test_build_run_env_inherits_base_and_injects_course():
    base = {"PATH": "/usr/bin", "GEMINI_API_KEY": "secret"}
    env = build_run_env(base, "Jaringan Komputer", "Deskripsi jaringan")
    assert env["PATH"] == "/usr/bin"
    assert env["GEMINI_API_KEY"] == "secret"
    assert env["COURSE_NAME"] == "Jaringan Komputer"
    assert env["COURSE_DESCRIPTION"] == "Deskripsi jaringan"
    assert "MAX_CONCEPTS" not in env


def test_build_run_env_sets_max_concepts_when_given():
    env = build_run_env({}, "X", "Y", max_concepts=1)
    assert env["MAX_CONCEPTS"] == "1"


def test_build_run_env_forces_utf8_and_unbuffered():
    env = build_run_env({}, "X", "Y")
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert env["PYTHONUTF8"] == "1"
    assert env["PYTHONUNBUFFERED"] == "1"


def test_build_run_env_sets_run_output_dir_when_given():
    env = build_run_env({}, "X", "Y", run_output_dir="runs/run-3")
    assert env["RUN_OUTPUT_DIR"] == "runs/run-3"
    assert "RUN_OUTPUT_DIR" not in build_run_env({}, "X", "Y")


# ── next_run_dir ───────────────────────────────────────────────────────

def test_next_run_dir_on_empty(tmp_path):
    assert next_run_dir(tmp_path / "runs") == tmp_path / "runs" / "run-1"


def test_next_run_dir_increments_past_highest(tmp_path):
    runs = tmp_path / "runs"
    (runs / "run-1").mkdir(parents=True)
    (runs / "run-2").mkdir()
    (runs / "run-5").mkdir()
    (runs / "notarun").mkdir()  # ignored
    assert next_run_dir(runs) == runs / "run-6"


def test_build_run_env_does_not_mutate_base():
    base = {"A": "1"}
    build_run_env(base, "X", "Y", max_concepts=3)
    assert base == {"A": "1"}


# ── log_path_for ───────────────────────────────────────────────────────

def test_log_path_for_pattern(tmp_path):
    p = log_path_for("20260717_120000", output_dir=tmp_path)
    assert p.parent == tmp_path / "log"
    assert p.name == "pipeline_run_20260717_120000.log"


# ── interactive_html_for ───────────────────────────────────────────────

def test_interactive_html_for_maps_and_requires_existence(tmp_path):
    result = tmp_path / "algoritma_mercury_result.json"
    result.write_text("{}", encoding="utf-8")
    # HTML not present yet → None
    assert interactive_html_for(result) is None
    # Create the sibling HTML → returned
    html = tmp_path / "algoritma_mercury_interactive.html"
    html.write_text("<html></html>", encoding="utf-8")
    assert interactive_html_for(result) == html


def test_interactive_html_for_rejects_non_result_path(tmp_path):
    assert interactive_html_for(tmp_path / "something.txt") is None


# ── pdf_export_for ───────────────────────────────────────────────────

def test_pdf_export_for_maps_and_requires_existence(tmp_path):
    result = tmp_path / "algoritma_mercury_result.json"
    result.write_text("{}", encoding="utf-8")
    # PDF not present yet → None
    assert pdf_export_for(result) is None
    # Create the sibling PDF → returned
    pdf = tmp_path / "algoritma_mercury_report.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    assert pdf_export_for(result) == pdf


def test_pdf_export_for_rejects_non_result_path(tmp_path):
    assert pdf_export_for(tmp_path / "something.txt") is None


# ── discover_results ───────────────────────────────────────────────────

def _write_result(path, course_name="Algoritma", arch="mercury", extra=None):
    payload = {"course_name": course_name, "ablation_metadata": {"architecture_name": arch}}
    if extra:
        payload.update(extra)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_discover_results_empty_dir(tmp_path):
    assert discover_results(tmp_path) == []


def test_discover_results_missing_dir(tmp_path):
    assert discover_results(tmp_path / "nope") == []


def test_discover_results_finds_and_labels(tmp_path):
    _write_result(tmp_path / "algoritma_mercury_result.json", "Algoritma", "mercury")
    (tmp_path / "algoritma_mercury_interactive.html").write_text("<html>", encoding="utf-8")
    _write_result(tmp_path / "basisdata_omnibus_result.json", "Basis Data", "omnibus")

    runs = discover_results(tmp_path)
    assert len(runs) == 2

    by_course = {r.course_name: r for r in runs}
    assert by_course["Algoritma"].architecture_name == "mercury"
    assert by_course["Algoritma"].html_path is not None
    assert by_course["Algoritma"].label == "algoritma_mercury_result.json"
    # No sibling HTML for the second run
    assert by_course["Basis Data"].html_path is None


def test_discover_results_finds_nested_run_folders(tmp_path):
    run_dir = tmp_path / "run-2"
    run_dir.mkdir()
    _write_result(run_dir / "algoritma_mercury_result.json", "Algoritma", "mercury")
    runs = discover_results(tmp_path)
    assert len(runs) == 1
    assert runs[0].run_name == "run-2"
    assert runs[0].label == "run-2/algoritma_mercury_result.json"


def test_discover_results_survives_corrupt_json(tmp_path):
    (tmp_path / "broken_x_result.json").write_text("{ not json", encoding="utf-8")
    runs = discover_results(tmp_path)
    assert len(runs) == 1
    # Falls back to filename stem for the label
    assert runs[0].course_name == "broken_x"


# ── load_run_metrics ───────────────────────────────────────────────────

def test_load_run_metrics_from_ablation_metadata(tmp_path):
    result = tmp_path / "algoritma_mercury_result.json"
    _write_result(
        result,
        "Algoritma",
        "mercury",
        extra={
            "ablation_metadata": {
                "architecture_name": "mercury",
                "agent_count": 8,
                "task_count": 11,
                "concepts_processed": 23,
                "slides_generated": 140,
                "glossary_terms": 55,
                "total_tokens": 1_200_000,
                "latency_total_seconds": 812.4,
            }
        },
    )
    m = load_run_metrics(result)
    assert m["course_name"] == "Algoritma"
    assert m["architecture_name"] == "mercury"
    assert m["concepts"] == 23
    assert m["slides"] == 140
    assert m["glossary_terms"] == 55
    assert m["total_tokens"] == 1_200_000
    assert m["latency_total_seconds"] == 812.4


def test_load_run_metrics_computes_from_payload_when_metadata_absent(tmp_path):
    result = tmp_path / "x_y_result.json"
    payload = {
        "course_name": "X",
        "concept_tree": {"verified_concept_tree": [{"id": "c1"}, {"id": "c2"}]},
        "slide_decks": [{"total_slides": 5}, {"total_slides": 3}],
        "glossary": {"entries": [{"term": "a"}, {"term": "b"}, {"term": "c"}]},
    }
    result.write_text(json.dumps(payload), encoding="utf-8")

    m = load_run_metrics(result)
    assert m["concepts"] == 2
    assert m["slides"] == 8
    assert m["glossary_terms"] == 3
    assert m["total_tokens"] == 0
    assert m["latency_total_seconds"] == 0.0


def test_load_run_metrics_on_missing_file_is_safe(tmp_path):
    m = load_run_metrics(tmp_path / "does_not_exist_result.json")
    assert m["concepts"] == 0
    assert m["slides"] == 0
    assert m["total_tokens"] == 0


# ── clean_log_lines ────────────────────────────────────────────────────

def test_clean_log_lines_drops_noise():
    raw = [
        "[CrewAIEventsBus] Sync handler error in on_flow_started: 'charmap' ...",
        "Warning: You are sending unauthenticated requests to the HF Hub. Please set a HF_TOKEN",
        "Loading weights: 100%|##########| 110/110 [00:00<00:00, 293.61it/s]",
        "Fetching 8 files: 100%|##########| 8/8 [00:00<00:00, 8002.49it/s]",
        "  warnings.warn(DEPRECATION_MESSAGE, FutureWarning)",
        "  PHASE 1 — Decomposing: 'Algoritma dan Struktur Data'",
        "  IR index ready",
    ]
    out = clean_log_lines(raw)
    assert out == [
        "  PHASE 1 — Decomposing: 'Algoritma dan Struktur Data'",
        "  IR index ready",
    ]


def test_clean_log_lines_collapses_separators_and_trailing_blanks():
    raw = ["============", "PHASE 1", "============", "", "----", ""]
    out = clean_log_lines(raw)
    # Leading separator dropped; internal run collapsed to one blank; trailing trimmed.
    assert out == ["PHASE 1"]


def test_clean_log_lines_condenses_crewai_box():
    raw = [
        "┌──────────── 📋 Task Started ────────────┐",
        "│                                        │",
        "│  Task Started                          │",
        "│  Name: analyze_course_assumptions      │",
        "│  ID: 390ca1e7-4d03                     │",
        "│  Task: Perform a complete autopsy ...  │",
        "└────────────────────────────────────────┘",
    ]
    # Title kept; Name kept (indented); Task Started/ID/Task-dump dropped; emoji stripped.
    assert clean_log_lines(raw) == ["Task Started", "  Name: analyze_course_assumptions"]


def test_clean_log_lines_drops_update_available_box():
    raw = [
        "┌──── ✨ Update Available ✨ ────┐",
        "│  A new version of CrewAI      │",
        "│  Current version: 1.12.2      │",
        "└───────────────────────────────┘",
    ]
    assert clean_log_lines(raw) == []


def test_clean_log_lines_condenses_concept_separator():
    assert clean_log_lines(["  ── [3/23] Sorting ──────────"]) == ["[3/23] Sorting"]


def test_clean_log_lines_strips_emoji_but_keeps_arrows():
    out = clean_log_lines([
        "  ✅ Concept tree ready — 23 concepts",
        "OUTPUT SAVED → output/x.json",
        "↪ Skipping DecompositionCrew",
    ])
    assert out == [
        "  Concept tree ready — 23 concepts",
        "OUTPUT SAVED → output/x.json",
        "↪ Skipping DecompositionCrew",
    ]


def test_clean_log_lines_keeps_last_state_of_tqdm_line():
    # A tqdm-style line carries carriage returns; only the noise-matching final
    # segment matters, so the whole line is dropped.
    raw = ["Loading weights:   0%|\rLoading weights: 100%|##| 2/2 [00:00, 5it/s]"]
    assert clean_log_lines(raw) == []


# ── current_activity ───────────────────────────────────────────────────

def test_current_activity_reports_concept_progress():
    lines = ["PHASE 2 — Framing", "  ── [3/23] Sorting ──────"]
    assert "3/23" in current_activity(lines)


def test_current_activity_phases():
    assert "Fase 1" in current_activity(["  PHASE 1 — Decomposing: 'X'"])
    assert "Selesai" in current_activity(["OUTPUT SAVED → output/x.json"])
    assert current_activity([]) == "Memulai…"


# ── parse_events ───────────────────────────────────────────────────────

def test_parse_events_task_and_agent_from_boxes_no_detail():
    raw = [
        "┌──── 📋 Task Started ────┐",
        "│  Name: analyze_course_assumptions  │",
        "│  Task: perform a huge prompt dump   │",
        "└─────────────────────────────────────┘",
        "┌──── 🤖 Agent Started ────┐",
        "│  Agent: First Principles Deconstructor │",
        "└──────────────────────────────────────┘",
    ]
    events = parse_events(raw)
    assert events == [
        LogEvent("task", "analyze_course_assumptions"),
        LogEvent("agent", "First Principles Deconstructor"),
    ]


def test_parse_events_keeps_tool_output_as_detail():
    raw = [
        "┌──── ✅ Tool Execution Completed (#1) ────┐",
        "│  Tool Completed                          │",
        "│  Tool: search_textbook_reference_ir      │",
        "│  Output: IR Results for query            │",
        "│  [1] Skor 75% — Hal. 28                   │",
        "└──────────────────────────────────────────┘",
    ]
    events = parse_events(raw)
    assert len(events) == 1
    ev = events[0]
    assert ev.kind == "tool"
    assert ev.text == "search_textbook_reference_ir"
    assert ev.detail == ("IR Results for query", "[1] Skor 75% — Hal. 28")


def test_parse_events_keeps_agent_final_answer_as_detail():
    raw = [
        "┌──── ✅ Agent Final Answer ────┐",
        "│  Agent: Deconstructor          │",
        "│  Final Answer:                 │",
        "│  assumptions=[...]             │",
        "└────────────────────────────────┘",
    ]
    ev = parse_events(raw)[0]
    assert ev.kind == "output"
    assert ev.detail == ("assumptions=[...]",)


def test_parse_events_drops_prompt_and_bookkeeping_boxes():
    raw = [
        "┌──── ✨ Update Available ✨ ────┐",
        "│  A new version                 │",
        "└────────────────────────────────┘",
        "┌──── 🚀 Crew Execution Started ────┐",
        "│  Name: crew                       │",
        "└───────────────────────────────────┘",
        "┌──── 📋 Task Completion ────┐",
        "│  Name: analyze                │",
        "└───────────────────────────────┘",
    ]
    assert parse_events(raw) == []


def test_parse_events_drops_garbled_bookkeeping_line():
    # Reproduces a real race between CrewAI's Rich console (event-bus box titles
    # like "Flow Method Running") and this app's own print() calls landing on
    # the same stdout line. The merged text no longer exactly equals a
    # _LINE_DROP phrase, so it must still be dropped via startswith, not leak
    # through as a bogus "info" event (see runs/run-9/pipeline.log:25).
    raw = [
        " \U0001f504 Flow Method Running   Preparing IR index before decomposition "
        "evidence retrieval...",
    ]
    assert parse_events(raw) == []


def test_parse_events_lines_and_concept_separator():
    raw = [
        "  PHASE 1 — Decomposing: 'X'",
        "  ✅ IR index ready",
        "  ── [1/2] Array ──────",
    ]
    events = parse_events(raw)
    assert [(e.kind, e.text) for e in events] == [
        ("phase", "PHASE 1 — Decomposing: 'X'"),
        ("ok", "IR index ready"),
        ("concept", "[1/2] Array"),
    ]


# ── feed_sections ──────────────────────────────────────────────────────

def test_feed_sections_splits_phases_and_groups():
    raw = [
        "  PHASE 1 — Decomposing: 'X'",
        "  ✅ IR index ready",
        "  PHASE 2 — Framing & generating slides",
        "  ── [1/2] Array ──────",
        "┌──── 📋 Task Started ────┐",
        "│  Name: frame_slide_outline │",
        "└────────────────────────────┘",
        "  OUTPUT SAVED → output/x.json",
    ]
    sections = feed_sections(raw)
    titles = [t for t, _ in sections]
    assert titles == [
        "Fase 1 — Dekomposisi konsep",
        "Fase 2 — Penyusunan slide",
        "Output tersimpan",
    ]
    fase2 = dict(sections)["Fase 2 — Penyusunan slide"]
    assert [(r.kind, r.text, r.indent) for r in fase2] == [
        ("concept", "[1/2] Array", False),
        ("task", "frame_slide_outline", True),
    ]


# ── group_log_events ───────────────────────────────────────────────────

def test_group_log_events_nests_and_collapses():
    events = [
        LogEvent("concept", "[2/23] Sorting"),
        LogEvent("task", "frame_slide_outline"),
        LogEvent("tool", "IR search"),
        LogEvent("tool", "IR search"),
        LogEvent("tool", "IR search"),
        LogEvent("concept", "[3/23] Searching"),
    ]
    rows = group_log_events(events)
    assert [(r.kind, r.text, r.count, r.indent) for r in rows] == [
        ("concept", "[2/23] Sorting", 1, False),
        ("task", "frame_slide_outline", 1, True),
        ("tool", "IR search", 3, True),
        ("concept", "[3/23] Searching", 1, False),
    ]


def test_group_log_events_drops_phase_and_no_indent_without_concept():
    rows = group_log_events([LogEvent("phase", "PHASE 1"), LogEvent("ok", "IR index ready")])
    assert rows == [FeedRow("ok", "IR index ready", 1, False)]
