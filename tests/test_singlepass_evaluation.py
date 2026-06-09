from stud_flow.singlepass_evaluation import (
    clean_markdown_for_text_metrics,
    evaluate_text,
    extract_mermaid_blocks,
)


SAMPLE_MARKDOWN = """# Media Pembelajaran: Algoritma dan Struktur Data

## Konsep 1: Representasi Data

Alasan konsep:
Konsep ini menjadi dasar untuk memahami cara komputer menyimpan informasi.

### Slide 1: Apa itu Representasi Data?

Teks Pembelajaran:
- Data perlu diubah menjadi bentuk yang dapat diproses komputer.
- Representasi menentukan cara data disimpan dan dibaca.
- Kesalahan representasi dapat mengubah makna data.

Penjelasan:
Representasi data adalah cara sistem menyatakan informasi dalam bentuk tertentu.

Contoh:
Huruf A dapat direpresentasikan sebagai kode biner.

Visual:
Diagram perubahan data menjadi kode biner.

Mermaid:
```mermaid
flowchart LR
A[Data] --> B[Biner]
```

### Slide 2: Tanpa Diagram

Teks Pembelajaran:
- Tidak semua slide membutuhkan diagram.
- Penjelasan teks kadang sudah cukup.

Penjelasan:
Gunakan visual hanya ketika membantu pemahaman.

Contoh:
Definisi singkat dapat dijelaskan tanpa alur.

Visual:
Tidak ada.

Mermaid:
Tidak ada.
"""


def test_clean_markdown_excludes_mermaid_and_visual_metadata():
    cleaned = clean_markdown_for_text_metrics(SAMPLE_MARKDOWN)

    assert "flowchart" not in cleaned
    assert "A[Data]" not in cleaned
    assert "Diagram perubahan data" not in cleaned
    assert "Representasi data adalah cara sistem" in cleaned
    assert "Apa itu Representasi Data" in cleaned


def test_extract_mermaid_blocks_keeps_slide_metadata():
    blocks = extract_mermaid_blocks(SAMPLE_MARKDOWN)

    assert len(blocks) == 1
    assert blocks[0]["concept_name"] == "Representasi Data"
    assert blocks[0]["slide_number"] == 1
    assert blocks[0]["slide_title"] == "Apa itu Representasi Data?"
    assert blocks[0]["dsl"].startswith("flowchart LR")


def test_evaluate_text_splits_per_concept():
    result = evaluate_text(SAMPLE_MARKDOWN)

    assert result["metadata"]["concept_count"] == 1
    assert result["per_concept"][0]["concept_name"] == "Representasi Data"
    assert result["per_concept"][0]["slide_count"] == 2
    assert result["summary"]["fkgl"]["words"] > 0


if __name__ == "__main__":
    test_clean_markdown_excludes_mermaid_and_visual_metadata()
    test_extract_mermaid_blocks_keeps_slide_metadata()
    test_evaluate_text_splits_per_concept()
    print("Single-pass Markdown evaluation tests passed successfully!")
