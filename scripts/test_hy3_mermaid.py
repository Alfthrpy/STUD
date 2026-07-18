"""
Uji model kandidat (default: openrouter/tencent/hy3-preview) pada tugas
generate diagram Mermaid (yang dipakai callback populate_mermaid_diagrams).

Menyetel DIAGRAM_AGENT_MODEL lalu memanggil GenerateMermaidDiagramTool._run()
untuk beberapa deskripsi, dan mengecek DSL yang dihasilkan valid.

Jalankan:
    uv run python scripts/test_hy3_mermaid.py
Override model:
    HY3_MODEL=openrouter/xxx uv run python scripts/test_hy3_mermaid.py
"""
import os

from dotenv import load_dotenv

load_dotenv()

MODEL = os.environ.get("HY3_MODEL", "openrouter/tencent/hy3-preview")
# Tool membaca model dari env DIAGRAM_AGENT_MODEL.
os.environ["DIAGRAM_AGENT_MODEL"] = MODEL

from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool

CASES: list[tuple[str, str]] = [
    (
        "Alur algoritma quicksort: pilih pivot, partisi array menjadi elemen lebih "
        "kecil dan lebih besar dari pivot, rekursi pada kedua sisi, lalu gabungkan.",
        "flowchart",
    ),
    (
        "Struktur singly linked list: setiap node menyimpan value dan pointer next; "
        "head menunjuk node pertama; node terakhir memiliki next bernilai null.",
        "flowchart",
    ),
    (
        "Perbandingan biaya akses: array mendukung random access O(1), sedangkan "
        "linked list memerlukan penelusuran sekuensial O(n).",
        "auto",
    ),
]


def main() -> None:
    print(f"=== TEST MERMAID | model = {MODEL} ===\n")
    tool = GenerateMermaidDiagramTool()

    passed = 0
    for i, (desc, dtype) in enumerate(CASES, 1):
        print(f"\n{'='*70}\nCASE {i}  (type={dtype})\n{'='*70}")
        print(f"Deskripsi: {desc}\n")
        dsl = tool._run(desc, dtype)
        if dsl:
            first = next((l.strip() for l in dsl.splitlines() if l.strip()), "")
            n_lines = len([l for l in dsl.splitlines() if l.strip()])
            print("DSL:\n" + dsl)
            print(f"\n[OK] non-empty · {n_lines} baris · mulai dgn: '{first.split()[0] if first.split() else '?'}'")
            passed += 1
        else:
            print("[FAIL] DSL kosong (semua retry gagal).")

    print(f"\n{'='*70}\nRINGKASAN: {passed}/{len(CASES)} case menghasilkan DSL valid.")
    print("Catatan: valid = lolos pembersihan tool (mulai keyword benar, >=2 baris).")
    print("Untuk yakin render-nya benar, tempel DSL ke https://mermaid.live")


if __name__ == "__main__":
    main()
