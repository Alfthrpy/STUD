from unittest.mock import patch

from crewai.tasks.task_output import TaskOutput

from stud_flow.crews.slide_content_crew.slide_content_crew import populate_mermaid_diagrams
from stud_flow.models.slide_models import SlideDeck, SlideItem


def test_mermaid_callback_populates_only_flagged_slides():
    deck = SlideDeck(
        concept_id="stack",
        concept_name="Stack",
        total_slides=2,
        slides=[
            SlideItem(
                slide_number=1,
                section_type="core",
                title="Stack Mengalir Satu Arah",
                body=[
                    "Push menambah data pada bagian atas stack",
                    "Pop mengambil data paling atas terlebih dahulu",
                    "Urutan akses mengikuti prinsip terakhir masuk pertama keluar",
                ],
                explanation="Stack menyimpan data dengan satu titik akses.",
                visual_description="Diagram push dan pop pada stack.",
                example="Undo editor menggunakan stack.",
                should_generate_mermaid=True,
                mermaid_diagram_description="Flow push menuju top lalu pop dari top.",
                mermaid_diagram_type="flowchart",
                mermaid_caption="Alur push dan pop",
            ),
            SlideItem(
                slide_number=2,
                section_type="why",
                title="Stack Membatasi Pilihan",
                body=[
                    "Pembatasan akses membuat operasi menjadi sederhana",
                    "Satu titik akses mengurangi kemungkinan ambiguitas",
                    "Struktur ini cocok untuk riwayat tindakan",
                ],
                explanation="Tidak semua ide butuh diagram.",
                visual_description="Layout teks dengan penekanan pada batasan akses.",
                example="Riwayat browser kembali satu langkah.",
                should_generate_mermaid=False,
                mermaid_caption="Harus dibersihkan",
            ),
        ],
    )
    output = TaskOutput(
        description="generate slide content",
        expected_output="slide deck",
        raw="",
        pydantic=deck,
        agent="slide_content_generator",
    )

    with patch(
        "stud_flow.crews.slide_content_crew.slide_content_crew.GenerateMermaidDiagramTool"
    ) as tool_class:
        tool_class.return_value._run.return_value = "flowchart LR\nA[Push] --> B[Top]"
        populate_mermaid_diagrams(output)

    assert output.pydantic.slides[0].mermaid_diagram == "flowchart LR\nA[Push] --> B[Top]"
    assert output.pydantic.slides[0].mermaid_caption == "Alur push dan pop"
    assert output.pydantic.slides[1].mermaid_diagram == ""
    assert output.pydantic.slides[1].mermaid_caption == ""
    assert output.json_dict["slides"][0]["mermaid_diagram"].startswith("flowchart")
    assert '"mermaid_diagram": "flowchart LR\\nA[Push] --> B[Top]"' in output.raw


if __name__ == "__main__":
    test_mermaid_callback_populates_only_flagged_slides()
    print("Slide Mermaid callback test passed successfully!")
