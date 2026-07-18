"""
Uji model kandidat (default: openrouter/tencent/hy3-preview) pada tugas
"retrieve_decomposition_evidence" — apakah model mampu memakai IRSearchTool
dengan benar dan merangkum bukti dari textbook.

Jalankan:
    uv run python scripts/test_hy3_ir.py
Override model:
    HY3_MODEL=openrouter/xxx uv run python scripts/test_hy3_ir.py
"""
import os

from dotenv import load_dotenv

load_dotenv()

from crewai import LLM, Agent, Crew, Process, Task

from stud_flow.ir.store import warm_up_ir
from stud_flow.tools.ir_search_tool import IRSearchTool

MODEL = os.environ.get("HY3_MODEL", "openrouter/tencent/hy3-preview")
COURSE = "Algoritma dan Struktur Data"

# Tag log IR biar kelihatan di output/log/ir_search_log.jsonl
os.environ.setdefault("IR_CREW_NAME", "HY3Test")
os.environ.setdefault("IR_TASK_NAME", "retrieve_decomposition_evidence")

CONCEPTS = """
- [algorithm-definition] Definisi Algoritma (CORE): koleksi instruksi finit yang
  secara deterministik mengubah input menjadi output.
- [complexity-function] Fungsi Kompleksitas (CORE): biaya total algoritma sebagai
  fungsi matematis dari ukuran input n.
- [data-structure-storage] Penyimpanan pada Struktur Data (CORE): cara mengorganisasi
  elemen di memori menentukan biaya akses dan manipulasi.
""".strip()


def main() -> None:
    print(f"=== TEST IR EVIDENCE | model = {MODEL} ===\n")
    print("Menyiapkan IR index (ChromaDB)...")
    warm_up_ir()
    print("IR index siap.\n")

    agent = Agent(
        role=f"Textbook Evidence Retriever for {COURSE}",
        goal=(
            "Retrieve concise, relevant textbook evidence for the validated concepts "
            "using the Search Textbook Reference (IR) tool. Gather evidence only — do "
            "not invent citations. Wait for each tool call to finish before the next."
        ),
        backstory=(
            "You are a focused retrieval specialist. You verify concepts by asking "
            "precise question-style queries against the reference index, then summarize "
            "what the evidence supports, contradicts, or leaves uncertain."
        ),
        tools=[IRSearchTool()],
        llm=LLM(model=MODEL, max_tokens=16384),
        verbose=True,
    )

    task = Task(
        description=(
            f'Retrieve textbook evidence for these validated concepts of "{COURSE}".\n\n'
            "Your ONLY job: call the 'Search Textbook Reference (IR)' tool with focused, "
            "concrete, English question-queries (ONE claim per query, 10-20 words), then "
            "summarize what each concept's evidence supports.\n\n"
            f"Concepts:\n{CONCEPTS}\n\n"
            "Rules: one focused query per CORE concept; use technical textbook terms; "
            "if a query scores < 55%, rephrase once with a narrower angle; never invent "
            "citations."
        ),
        expected_output=(
            "A concise evidence report. For each concept: the query used, the best chunk "
            "score (%), the source page, and a one-line summary of what it supports."
        ),
        agent=agent,
    )

    crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=True)
    result = crew.kickoff(inputs={"course_name": COURSE})

    print("\n\n" + "=" * 70)
    print("HASIL AKHIR (evidence report):")
    print("=" * 70)
    print(getattr(result, "raw", result))

    m = getattr(crew, "usage_metrics", None)
    if m is not None:
        print(f"\nToken: total={getattr(m,'total_tokens',0)} "
              f"prompt={getattr(m,'prompt_tokens',0)} "
              f"completion={getattr(m,'completion_tokens',0)}")


if __name__ == "__main__":
    main()
