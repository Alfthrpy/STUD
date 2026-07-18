"""
A/B test generator diagram Mermaid pada deskripsi diagram ASLI dari sebuah run
(default: run penuh mercury) — meniru beban kerja run sungguhan.

Untuk tiap model: generate DSL tiap deskripsi via GenerateMermaidDiagramTool,
lalu RENDER via Mermaid CLI (mmdc) untuk membuktikan benar-benar bisa dirender.

Jalankan:
    uv run python scripts/test_mermaid_ab.py
"""
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

def _parse_models() -> dict[str, str]:
    """Model list. Override via AB_MODELS="label=modelid;label=modelid"."""
    raw = os.environ.get("AB_MODELS")
    if raw:
        out: dict[str, str] = {}
        for pair in raw.split(";"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                out[k.strip()] = v.strip()
        return out
    return {
        "mimo-v2.5": "openrouter/xiaomi/mimo-v2.5",
    }


MODELS = _parse_models()
RESULT = os.environ.get(
    "AB_RESULT_JSON",
    "output/evaluation/third_run/algoritma_dan_struktur_data_run3_result.json",
)
# Batasi jumlah diagram yang diuji (0 = semua). Berguna untuk uji cepat.
LIMIT = int(os.environ.get("AB_LIMIT", "0"))


def load_cases(path: str) -> list[tuple[str, str]]:
    d = json.load(open(path, encoding="utf-8"))
    decks = ([d["gateway_deck"]] if d.get("gateway_deck") else []) + d.get("slide_decks", [])
    cases: list[tuple[str, str]] = []
    for deck in decks:
        for s in deck.get("slides", []):
            desc = (
                s.get("mermaid_diagram_description")
                or s.get("visual_description")
                or " ".join(s.get("body", []))
            ).strip()
            wants = (s.get("mermaid_diagram") or "").strip() or (
                s.get("mermaid_diagram_description") or ""
            ).strip()
            if wants and desc:
                cases.append((s.get("mermaid_diagram_type", "auto"), desc))
    return cases


def main() -> None:
    from stud_flow.mermaid_evaluation import render_one, resolve_mmdc_command
    from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool

    # Model reasoning (mimo/hy3) menghabiskan jatah token untuk reasoning sebelum
    # DSL keluar. Naikkan lewat MERMAID_MAX_TOKENS agar pengujiannya adil.
    GenerateMermaidDiagramTool._max_tokens = int(os.environ.get("MERMAID_MAX_TOKENS", "1024"))
    print(f"max_tokens diagram: {GenerateMermaidDiagramTool._max_tokens}")

    cases = load_cases(RESULT)
    if LIMIT > 0:
        cases = cases[:LIMIT]
    print(f"Sumber: {RESULT}")
    print(f"Jumlah diagram diuji: {len(cases)}  (model: {', '.join(MODELS)})\n")

    mmdc = resolve_mmdc_command(None, use_npx=True)
    tool = GenerateMermaidDiagramTool()
    base_out = Path(__file__).resolve().parent / "mermaid_renders"
    summary: dict[str, tuple[int, int, int, float]] = {}

    for label, model in MODELS.items():
        os.environ["DIAGRAM_AGENT_MODEL"] = model
        out_dir = base_out / label
        out_dir.mkdir(parents=True, exist_ok=True)
        ok_dsl = ok_render = 0
        fails: list[str] = []
        t0 = time.time()
        print(f"===== {label}  ({model}) =====")
        print(f"  simpan ke: {out_dir}")
        for i, (dtype, desc) in enumerate(cases, 1):
            stem = f"{i:02d}_{dtype}"
            dsl = tool._run(desc, dtype)
            if not dsl:
                fails.append(f"#{i} [{dtype}] DSL KOSONG — {desc[:45]}")
                (out_dir / f"{stem}.empty.txt").write_text(desc, encoding="utf-8")
                print(f"  {i:>2}. DSL kosong")
                continue
            ok_dsl += 1
            # render_one menulis .mmd sendiri, lalu menghasilkan .svg
            rok, err = render_one(dsl, out_dir / f"{stem}.mmd", out_dir / f"{stem}.svg", mmdc, 60)
            if rok:
                ok_render += 1
                print(f"  {i:>2}. OK render -> {stem}.svg")
            else:
                fails.append(f"#{i} [{dtype}] RENDER GAGAL — {err[:70]}")
                (out_dir / f"{stem}.error.txt").write_text(err, encoding="utf-8")
                print(f"  {i:>2}. render GAGAL: {err[:60]}")
        dt = time.time() - t0
        summary[label] = (ok_dsl, ok_render, len(cases), dt)
        print(f"  -> DSL {ok_dsl}/{len(cases)} | RENDER {ok_render}/{len(cases)} | {dt:.0f}s")
        if fails:
            print("  Kegagalan:")
            for f in fails:
                print("    -", f)
        print()

    print("=" * 60)
    print(f"{'MODEL':14} {'DSL':>8} {'RENDER':>9}  {'WAKTU':>7}")
    for label, (od, orn, n, dt) in summary.items():
        print(f"{label:14} {od:>4}/{n:<3} {orn:>5}/{n:<3}  {dt:>5.0f}s")
    print(f"\nHasil render (.svg) + DSL (.mmd) tersimpan di: {base_out}")


if __name__ == "__main__":
    main()
