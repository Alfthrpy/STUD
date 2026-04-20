import os
import sys
import zipfile
import requests
from dotenv import load_dotenv

load_dotenv()

def zip_file(source_path: str, zip_path: str) -> None:
    # Perbaikan: Harus diletakkan di dalam folder rekaan "site/"
    # supaya Netlify bisa mengekstraknya dengan benar dan mem-parsing
    # Content-Type-nya sebagai 'text/html', bukan 'text/plain' (bocor script mentah).
    with zipfile.ZipFile(zip_path, "w") as z:
        z.write(source_path, arcname="site/index.html")

def upload_to_netlify(zip_path: str) -> bool:
    token = os.getenv('NETLIFY_ACCESS_TOKEN')
    if not token:
        print("[Error] NETLIFY_ACCESS_TOKEN tidak ditemukan di file .env")
        return False
        
    print("[Proses] Mengunggah ke Netlify Server...")
    
    # Netlify meminta upload format ZIP dikirim dalam bentuk binary stream
    # dengan tipe konten application/zip
    with open(zip_path, "rb") as f:
        res = requests.post(
            "https://api.netlify.com/api/v1/sites",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/zip"
            },
            data=f
        )
        
    if res.status_code in [200, 201]:
        data = res.json()
        print(f"[Sukses] File berhasil di-hosting.")
        print(f"  Live URL  : {data.get('url')}")
        print(f"  Admin URL : {data.get('admin_url')}")
        return True
    else:
        print(f"[Gagal] Upload gagal! (Status Code: {res.status_code})")
        print(res.text)
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Penggunaan: python -m stud_flow.uploader <path_ke_file_html>")
        sys.exit(1)

    html_path = sys.argv[1]
    zip_path_temp = "site.zip"
    
    if not os.path.exists(html_path):
        print(f"[Error] File tidak ditemukan: {html_path}")
        sys.exit(1)

    print(f"[Proses] Mengompres file {html_path} menjadi folder site/...")
    zip_file(html_path, zip_path_temp)
    
    is_success = upload_to_netlify(zip_path_temp)
    
    if is_success:
        print("[Proses] Membersihkan file ZIP sementara...")
        os.remove(zip_path_temp)
        print("[Selesai] Deployment berhasil!")
    else:
        print("[Peringatan] File ZIP (site.zip) tidak dihapus agar bisa dicek mengapa gagal.")