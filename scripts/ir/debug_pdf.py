"""
Script untuk membedah (debug) hasil ekstraksi PDF dari PyMuPDF.
Gunakan script ini untuk mencari tahu kenapa suatu halaman gagal diekstrak
atau dibuang oleh filter di embed.py.

Cara Penggunaan:
  uv run python scripts/ir/debug_pdf.py --pdf references/IntroductiontoAlgorithms.pdf --page 170
"""

import argparse
import fitz  # PyMuPDF
from pathlib import Path

def debug_page(pdf_path: Path, page_num: int):
    doc = fitz.open(str(pdf_path))
    
    if page_num < 1 or page_num > len(doc):
        print(f"Halaman {page_num} di luar jangkauan (Total: {len(doc)} halaman)")
        return
        
    # PyMuPDF adalah 0-indexed
    page = doc[page_num - 1]
    
    print(f"\n{'='*60}")
    print(f"  Bedah Halaman {page_num} dari {pdf_path.name}")
    print(f"{'='*60}\n")
    
    # 1. Metode Cepat (Standar get_text)
    print("--- 1. HASIL GET_TEXT STANDAR ('text') ---")
    raw_text = page.get_text("text")
    print(f"Total Karakter: {len(raw_text)}")
    print(raw_text[:1000] + ("\n... [terpotong]" if len(raw_text) > 1000 else ""))
    print("-" * 60)
    
    # 2. Metode Dict (Yang dipakai di embed.py)
    print("\n--- 2. HASIL GET_TEXT DICT (Blok & Font Size) ---")
    blocks = page.get_text("dict")["blocks"]
    
    text_blocks = 0
    image_blocks = 0
    reconstructed_text = []
    headings = []
    
    for block in blocks:
        if block["type"] == 1:  # Image block
            image_blocks += 1
            continue
            
        text_blocks += 1
        for line in block["lines"]:
            for span in line["spans"]:
                text = span["text"].strip()
                font_size = span["size"]
                font_name = span["font"]
                
                if not text:
                    continue
                
                # Coba cetak detail per potongan teks
                print(f"[{font_size:4.1f}pt | {font_name[:15]:<15}] {text}")
                
                # Logika dari embed.py
                if font_size > 14 and len(text) < 100:
                    headings.append(text)
                else:
                    reconstructed_text.append(text)
                    
    full_text = " ".join(reconstructed_text).strip()
    
    print(f"\n--- 3. RINGKASAN HALAMAN {page_num} ---")
    print(f"Total Blok Teks   : {text_blocks}")
    print(f"Total Blok Gambar : {image_blocks}")
    print(f"Deteksi Headings  : {headings}")
    print(f"Karakter Dict Text: {len(full_text)}")
    
    if len(full_text) <= 100:
        print("\n⚠️ PERINGATAN: Halaman ini akan DIBUANG oleh embed.py")
        print("   karena total karakter teks (tanpa heading) <= 100.")
    else:
        print("\n✅ Halaman ini Lolos Filter embed.py")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Debug ekstraksi PyMuPDF per halaman")
    parser.add_argument("--pdf", required=True, help="Path ke PDF")
    parser.add_argument("--page", type=int, required=True, help="Nomor halaman yang ingin dibedah (mulai dari 1)")
    
    args = parser.parse_args()
    pdf_path = Path(args.pdf)
    
    if not pdf_path.exists():
        print(f"File {pdf_path} tidak ditemukan.")
    else:
        debug_page(pdf_path, args.page)
