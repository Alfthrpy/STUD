"""Generate two split validator forms (Informatika & Keguruan)."""
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

OUT_DIR = Path("output/evaluation")
OUT_DIR.mkdir(parents=True, exist_ok=True)

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
SECTION_FILL = PatternFill("solid", fgColor="D9E1F2")
LABEL_FILL = PatternFill("solid", fgColor="F2F2F2")
WHITE = Font(color="FFFFFF", bold=True, size=12)
BOLD = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
THIN = Side(border_style="thin", color="BFBFBF")
BORDER = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)


def style_title(ws, text, subtitle, span=7):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=span)
    ws.cell(1, 1, text).font = WHITE
    ws.cell(1, 1).fill = HEADER_FILL
    ws.cell(1, 1).alignment = CENTER
    ws.row_dimensions[1].height = 28
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=span)
    ws.cell(2, 1, subtitle).font = Font(italic=True, color="404040")
    ws.cell(2, 1).alignment = CENTER


def build_petunjuk(ws, validator_label, expertise_focus, aspect_count, est_minutes):
    style_title(ws, "Form Evaluasi Validator",
                f"Diisi oleh validator dengan ekspertis bidang {validator_label}")
    ws["A4"] = "Skor"; ws["B4"] = "Keterangan"
    ws["A4"].font = BOLD; ws["B4"].font = BOLD
    ws["A4"].fill = LABEL_FILL; ws["B4"].fill = LABEL_FILL
    for i, (skor, ket) in enumerate([
        (1, "Sangat tidak sesuai"),
        (2, "Kurang sesuai"),
        (3, "Cukup sesuai"),
        (4, "Sesuai"),
        (5, "Sangat sesuai"),
    ], start=5):
        ws.cell(i, 1, skor).alignment = CENTER
        ws.cell(i, 2, ket)

    ws["D4"] = "Cara Pengisian"; ws["D4"].font = BOLD; ws["D4"].fill = LABEL_FILL
    ws.merge_cells("D5:G12")
    ws["D5"] = (
        f"1. Lengkapi identitas pada sheet 'Profil Validator'.\n"
        f"2. Fokus penilaian: {expertise_focus}.\n"
        f"3. Total aspek penilaian: {aspect_count} aspek. Estimasi waktu: {est_minutes} menit.\n"
        f"4. Berikan skor 1–5 untuk setiap aspek pada sheet evaluasi.\n"
        f"5. Isi kolom 'Catatan Validator' bila ada hal yang ingin ditegaskan.\n"
        f"6. Isi kolom 'Rekomendasi Revisi' bila skor < 4 untuk membantu peneliti memperbaiki sistem.\n"
        f"7. Sheet 'Ringkasan' akan menghitung skor akhir secara otomatis.\n"
        f"8. Bubuhkan tanda tangan pada sheet 'Profil Validator' sebagai bukti formal."
    )
    ws["D5"].alignment = WRAP

    ws.merge_cells("A14:G14")
    ws["A14"] = (
        "Catatan metodologis: evaluasi dekomposisi mengacu pada rubrik concept map "
        "assessment (Novak & Gowin); evaluasi diagram mengadaptasi DiagramEval (node "
        "alignment & path alignment); aspek pedagogis mengacu pada Cognitive Load Theory "
        "dan Dual Coding Theory."
    )
    ws["A14"].alignment = WRAP
    ws["A14"].font = Font(italic=True, color="595959")
    ws.row_dimensions[14].height = 45

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 4
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 18
    ws.column_dimensions["F"].width = 18
    ws.column_dimensions["G"].width = 18


def build_profil(ws):
    style_title(ws, "Profil Validator",
                "Identitas validator dan bukti formal pengisian", span=4)
    fields = [
        ("Nama Lengkap", ""),
        ("NIP / NIDN", ""),
        ("Institusi", ""),
        ("Program Studi / Departemen", ""),
        ("Bidang Keahlian", ""),
        ("Jabatan Fungsional", ""),
        ("Mata Kuliah yang Diampu (relevan)", ""),
        ("Email / Kontak", ""),
        ("Tanggal Validasi", ""),
        ("ID Output Sistem yang Dinilai", ""),
        ("Materi / Topik Mata Kuliah", ""),
        ("Tanda Tangan", ""),
    ]
    for i, (label, val) in enumerate(fields, start=4):
        ws.cell(i, 1, label).font = BOLD
        ws.cell(i, 1).fill = LABEL_FILL
        ws.cell(i, 1).alignment = Alignment(vertical="center", wrap_text=True)
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=4)
        ws.cell(i, 2, val).alignment = WRAP
        ws.cell(i, 2).border = BORDER
        ws.row_dimensions[i].height = 22

    ws.row_dimensions[len(fields) + 3].height = 80  # tanda tangan area
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 24
    ws.column_dimensions["C"].width = 24
    ws.column_dimensions["D"].width = 24


def build_evaluation(ws, title, subtitle, aspects):
    """aspects: list of dict {aspek, fokus, referensi, pertanyaan}"""
    style_title(ws, title, subtitle, span=7)

    # header table
    headers = ["No", "Aspek", "Fokus Penilaian", "Referensi",
               "Pertanyaan Penilaian", "Skor 1–5", "Catatan & Rekomendasi"]
    hrow = 4
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(hrow, c, h)
        cell.font = WHITE
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = BORDER
    ws.row_dimensions[hrow].height = 32

    start = hrow + 1
    for i, a in enumerate(aspects):
        r = start + i
        ws.cell(r, 1, i + 1).alignment = CENTER
        ws.cell(r, 2, a["aspek"]).font = BOLD
        ws.cell(r, 3, a["fokus"])
        ws.cell(r, 4, a["referensi"])
        ws.cell(r, 5, a["pertanyaan"])
        ws.cell(r, 6, None).alignment = CENTER
        ws.cell(r, 7, "")
        for c in range(1, 8):
            ws.cell(r, c).alignment = WRAP if c != 1 and c != 6 else CENTER
            ws.cell(r, c).border = BORDER
        ws.row_dimensions[r].height = 70

    end = start + len(aspects) - 1
    score_col = get_column_letter(6)
    summary_row = end + 2

    ws.cell(summary_row, 1, "Rata-rata Skor").font = BOLD
    ws.merge_cells(start_row=summary_row, start_column=1,
                   end_row=summary_row, end_column=5)
    ws.cell(summary_row, 1).fill = SECTION_FILL
    ws.cell(summary_row, 1).alignment = Alignment(horizontal="right", vertical="center")
    ws.cell(summary_row, 6,
            f'=IF(COUNT({score_col}{start}:{score_col}{end})=0,"",'
            f'AVERAGE({score_col}{start}:{score_col}{end}))').alignment = CENTER
    ws.cell(summary_row, 6).font = BOLD
    ws.cell(summary_row, 7,
            f'=IF({score_col}{summary_row}="","",'
            f'IF({score_col}{summary_row}>=4.2,"Sangat Layak",'
            f'IF({score_col}{summary_row}>=3.4,"Layak",'
            f'IF({score_col}{summary_row}>=2.6,"Cukup",'
            f'IF({score_col}{summary_row}>=1.8,"Kurang","Tidak Layak")))))').font = BOLD
    ws.cell(summary_row, 7).alignment = CENTER
    for c in range(1, 8):
        ws.cell(summary_row, c).border = BORDER

    note_row = summary_row + 2
    ws.cell(note_row, 1, "Catatan Umum Validator").font = BOLD
    ws.cell(note_row, 1).fill = LABEL_FILL
    ws.merge_cells(start_row=note_row, start_column=2,
                   end_row=note_row + 2, end_column=7)
    ws.cell(note_row, 2).alignment = WRAP
    ws.cell(note_row, 2).border = BORDER
    ws.row_dimensions[note_row].height = 30
    ws.row_dimensions[note_row + 1].height = 30
    ws.row_dimensions[note_row + 2].height = 30

    prio_row = note_row + 4
    ws.cell(prio_row, 1, "Perbaikan Paling Penting").font = BOLD
    ws.cell(prio_row, 1).fill = LABEL_FILL
    ws.merge_cells(start_row=prio_row, start_column=2,
                   end_row=prio_row + 2, end_column=7)
    ws.cell(prio_row, 2).alignment = WRAP
    ws.cell(prio_row, 2).border = BORDER
    ws.row_dimensions[prio_row].height = 30
    ws.row_dimensions[prio_row + 1].height = 30
    ws.row_dimensions[prio_row + 2].height = 30

    widths = [6, 28, 30, 28, 38, 12, 36]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def build_ringkasan(ws, dekom_sheet, diag_sheet, dekom_rows, diag_rows,
                    title="Ringkasan Evaluasi Validator"):
    style_title(ws, title, "Skor otomatis ditarik dari sheet evaluasi", span=5)
    headers = ["Aspek Evaluasi", "Rata-rata Skor", "Kategori",
               "Jumlah Aspek", "Catatan"]
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(4, c, h)
        cell.font = WHITE
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = BORDER
    ws.row_dimensions[4].height = 28

    dekom_score_cell = f"'{dekom_sheet}'!F{dekom_rows['summary']}"
    diag_score_cell = f"'{diag_sheet}'!F{diag_rows['summary']}"
    dekom_cat_cell = f"'{dekom_sheet}'!G{dekom_rows['summary']}"
    diag_cat_cell = f"'{diag_sheet}'!G{diag_rows['summary']}"

    rows = [
        (dekom_sheet, dekom_score_cell, dekom_cat_cell, dekom_rows["count"]),
        (diag_sheet, diag_score_cell, diag_cat_cell, diag_rows["count"]),
    ]
    for i, (name, score_ref, cat_ref, n) in enumerate(rows, start=5):
        ws.cell(i, 1, name).font = BOLD
        ws.cell(i, 2, f'=IF({score_ref}="","",{score_ref})').alignment = CENTER
        ws.cell(i, 3, f'=IF({cat_ref}="","",{cat_ref})').alignment = CENTER
        ws.cell(i, 4, n).alignment = CENTER
        ws.cell(i, 5, "")
        for c in range(1, 6):
            ws.cell(i, c).border = BORDER
        ws.row_dimensions[i].height = 22

    overall_row = 7
    ws.cell(overall_row, 1, "Rata-rata Keseluruhan").font = BOLD
    ws.cell(overall_row, 1).fill = SECTION_FILL
    avg_formula = (
        f'=IFERROR(IF(AND(ISNUMBER(B5),ISNUMBER(B6)),AVERAGE(B5,B6),'
        f'IF(ISNUMBER(B5),B5,IF(ISNUMBER(B6),B6,""))),"")'
    )
    ws.cell(overall_row, 2, avg_formula).alignment = CENTER
    ws.cell(overall_row, 2).font = BOLD
    ws.cell(overall_row, 3,
            f'=IF(B{overall_row}="","",'
            f'IF(B{overall_row}>=4.2,"Sangat Layak",'
            f'IF(B{overall_row}>=3.4,"Layak",'
            f'IF(B{overall_row}>=2.6,"Cukup",'
            f'IF(B{overall_row}>=1.8,"Kurang","Tidak Layak")))))').font = BOLD
    ws.cell(overall_row, 3).alignment = CENTER
    for c in range(1, 6):
        ws.cell(overall_row, c).border = BORDER
    ws.row_dimensions[overall_row].height = 24

    ws.cell(9, 1, "Sumber Acuan Evaluasi").font = BOLD
    refs = [
        ("Dekomposisi konsep",
         "Concept Map Assessment (Novak & Gowin, 1984): node/konsep, "
         "proposisi/relasi, hierarchy, breadth/depth, cross-links."),
        ("Visualisasi diagram",
         "DiagramEval: node alignment & path alignment. "
         "Aspek pedagogis: Cognitive Load Theory (Sweller) & Dual Coding Theory (Paivio; Mayer)."),
        ("Pemetaan ambang",
         "≥4,2 Sangat Layak | ≥3,4 Layak | ≥2,6 Cukup | ≥1,8 Kurang | <1,8 Tidak Layak."),
    ]
    for i, (k, v) in enumerate(refs, start=10):
        ws.cell(i, 1, k).font = BOLD
        ws.cell(i, 1).fill = LABEL_FILL
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=5)
        ws.cell(i, 2, v).alignment = WRAP
        ws.cell(i, 2).border = BORDER
        ws.row_dimensions[i].height = 40

    widths = [30, 18, 18, 14, 30]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ============ ASPEK DEFINITIONS ============

ASPEK_DEKOM_IF = [
    {
        "aspek": "Ketepatan Konsep",
        "fokus": "Akurasi node konsep terhadap materi acuan",
        "referensi": "Concept Map Assessment (Novak & Gowin)",
        "pertanyaan": "Apakah konsep dan subkonsep yang dihasilkan sesuai dengan "
                      "materi acuan dan tidak mengandung kesalahan konsep informatika?",
    },
    {
        "aspek": "Kelengkapan Konsep Inti",
        "fokus": "Coverage konsep penting (acuan: TOC buku referensi)",
        "referensi": "Concept map breadth/depth",
        "pertanyaan": "Apakah konsep-konsep penting dari TOC buku referensi yang "
                      "dipakai sistem sudah tercakup secara memadai dalam graph?",
    },
    {
        "aspek": "Granularitas / First Principles",
        "fokus": "Pemecahan konsep kompleks menjadi konsep dasar",
        "referensi": "First Principles Thinking",
        "pertanyaan": "Apakah konsep kompleks berhasil dipecah menjadi subkonsep yang "
                      "lebih sederhana, atomik, dan fundamental?",
    },
    {
        "aspek": "Ketepatan Relasi Antar Konsep",
        "fokus": "Validitas edge dan arah dependensi pada graph",
        "referensi": "Concept map propositions / cross-links",
        "pertanyaan": "Apakah relasi antar node benar secara teknis, jelas, dan "
                      "membantu memahami hubungan antar konsep informatika?",
    },
]

ASPEK_DIAGRAM_IF = [
    {
        "aspek": "Kesesuaian Node Visual",
        "fokus": "Label dan komponen utama diagram",
        "referensi": "DiagramEval — node alignment",
        "pertanyaan": "Apakah label dan komponen utama diagram secara teknis benar "
                      "sesuai konsep informatika yang dijelaskan?",
    },
    {
        "aspek": "Ketepatan Relasi / Alur",
        "fokus": "Edge, panah, arah hubungan, alur proses",
        "referensi": "DiagramEval — path alignment",
        "pertanyaan": "Apakah arah panah, hubungan, atau alur diagram "
                      "merepresentasikan proses atau struktur informatika dengan tepat?",
    },
    {
        "aspek": "Kesesuaian Tipe Diagram",
        "fokus": "Pemilihan jenis diagram (flowchart / sequence / state / dll.)",
        "referensi": "Diagram representation appropriateness",
        "pertanyaan": "Apakah jenis diagram yang dipilih sesuai dengan karakter "
                      "konsep informatika atau proses yang divisualisasikan?",
    },
    {
        "aspek": "Koherensi Teks–Diagram",
        "fokus": "Kesesuaian isi diagram dengan teks penjelasan pada slide yang sama "
                 "(bukan hanya relevan secara topik, tetapi mewakili informasi yang identik)",
        "referensi": "DiagramEval — cross-modal consistency; Dual Coding Theory (Paivio)",
        "pertanyaan": "Apakah diagram yang ditampilkan pada tiap slide "
                      "merepresentasikan informasi yang sama dengan yang dijelaskan "
                      "pada teks penjelasan slide tersebut — bukan sekadar ilustrasi "
                      "tematik yang berkaitan secara umum?",
    },
]

ASPEK_DEKOM_KEG = [
    {
        "aspek": "Progresivitas Penyajian Konsep",
        "fokus": "Struktur graph, label tingkatan, alur penyajian "
                 "(BUKAN kebenaran prasyarat antar konsep)",
        "referensi": "Concept map hierarchy; Pedagogical sequencing",
        "pertanyaan": "Apakah pengaturan dan penyajian konsep pada media "
                      "menunjukkan progresivitas pembelajaran yang baik (mis. "
                      "konsep diperkenalkan dari pengenalan ke lanjutan, dengan "
                      "struktur visual yang mencerminkan hierarki)?",
    },
]

ASPEK_DIAGRAM_KEG = [
    {
        "aspek": "Kualitas Visual dan Beban Kognitif",
        "fokus": "Kepadatan elemen, ukuran teks, kontras, label, tata letak "
                 "(aspek visual murni, tidak perlu memahami isi konsep)",
        "referensi": "Cognitive Load Theory (Sweller)",
        "pertanyaan": "Dari sudut pandang desain visual, apakah diagram dapat "
                      "dibaca tanpa membebani pemahaman pembelajar?",
    },
    {
        "aspek": "Strategi Penyajian Visual",
        "fokus": "Kesesuaian bentuk visualisasi dengan tipe informasi "
                 "(BUKAN ketepatan isi diagram)",
        "referensi": "Dual Coding Theory (Paivio); Multimedia Learning (Mayer)",
        "pertanyaan": "Apakah pilihan strategi visualisasi (jenis diagram, tata "
                      "letak, pemakaian warna/ikon) berpotensi membantu "
                      "pembelajar memahami informasi terstruktur lebih baik "
                      "dibanding penyajian teks saja?",
    },
]

# ============ BUILD INFORMATIKA FORM ============

def build_informatika():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Petunjuk"
    build_petunjuk(ws,
                   validator_label="Informatika (Content & Domain Accuracy)",
                   expertise_focus="keakuratan konten informatika pada graph konsep dan diagram visual",
                   aspect_count=8, est_minutes="45–60")

    build_profil(wb.create_sheet("Profil Validator"))

    dekom = wb.create_sheet("Evaluasi Dekomposisi")
    build_evaluation(dekom,
        "Evaluasi Dekomposisi Konsep — Konten Informatika",
        "Menilai akurasi dan kelengkapan graph konsep dari sudut keilmuan informatika",
        ASPEK_DEKOM_IF)
    dekom_rows = {"summary": 4 + len(ASPEK_DEKOM_IF) + 2,
                  "count": len(ASPEK_DEKOM_IF)}

    diag = wb.create_sheet("Evaluasi Diagram")
    build_evaluation(diag,
        "Evaluasi Diagram — Konten Informatika",
        "Menilai ketepatan teknis representasi diagram dari sudut informatika",
        ASPEK_DIAGRAM_IF)
    diag_rows = {"summary": 4 + len(ASPEK_DIAGRAM_IF) + 2,
                 "count": len(ASPEK_DIAGRAM_IF)}

    ring = wb.create_sheet("Ringkasan")
    build_ringkasan(ring, "Evaluasi Dekomposisi", "Evaluasi Diagram",
                    dekom_rows, diag_rows,
                    title="Ringkasan Evaluasi — Validator Informatika")

    out = OUT_DIR / "form_validator_informatika.xlsx"
    wb.save(out)
    return out


def build_keguruan():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Petunjuk"
    build_petunjuk(ws,
                   validator_label="Pendidikan / Instructional Design",
                   expertise_focus="kelayakan pedagogis dari struktur konsep dan visualisasi diagram",
                   aspect_count=3, est_minutes="20–30")

    build_profil(wb.create_sheet("Profil Validator"))

    dekom = wb.create_sheet("Evaluasi Dekomposisi")
    build_evaluation(dekom,
        "Evaluasi Dekomposisi Konsep — Kelayakan Pedagogis",
        "Menilai keterurutan dan hierarki pedagogis pada graph konsep",
        ASPEK_DEKOM_KEG)
    dekom_rows = {"summary": 4 + len(ASPEK_DEKOM_KEG) + 2,
                  "count": len(ASPEK_DEKOM_KEG)}

    diag = wb.create_sheet("Evaluasi Diagram")
    build_evaluation(diag,
        "Evaluasi Diagram — Kelayakan Pedagogis",
        "Menilai kejelasan visual dan nilai pedagogis diagram",
        ASPEK_DIAGRAM_KEG)
    diag_rows = {"summary": 4 + len(ASPEK_DIAGRAM_KEG) + 2,
                 "count": len(ASPEK_DIAGRAM_KEG)}

    ring = wb.create_sheet("Ringkasan")
    build_ringkasan(ring, "Evaluasi Dekomposisi", "Evaluasi Diagram",
                    dekom_rows, diag_rows,
                    title="Ringkasan Evaluasi — Validator Keguruan")

    out = OUT_DIR / "form_validator_keguruan.xlsx"
    wb.save(out)
    return out


if __name__ == "__main__":
    p1 = build_informatika()
    p2 = build_keguruan()
    print(f"Saved: {p1}")
    print(f"Saved: {p2}")
