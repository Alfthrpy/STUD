"""Netlify uploader.

Modes
-----
1. Buat site baru (default): hanya path HTML.
       python -m stud_flow.uploader <path_html>

2. Redeploy ke site existing: tambahkan site_id (subdomain ATAU UUID).
   Tautan publik tetap sama setelah deploy ini.
       python -m stud_flow.uploader <path_html> <site_id>

   site_id dapat berupa subdomain, contoh "peppy-mermaid-aaac6c"
   (bagian setelah "--" pada URL draft), atau UUID dari Netlify Admin.
"""
import os
import sys
import zipfile
import requests
from dotenv import load_dotenv

load_dotenv()


def zip_file(source_path: str, zip_path: str) -> None:
    # Letakkan dalam folder rekaan "site/" supaya Netlify mem-parsing
    # Content-Type-nya sebagai 'text/html', bukan 'text/plain'.
    with zipfile.ZipFile(zip_path, "w") as z:
        z.write(source_path, arcname="site/index.html")


def _resolve_site_id(token: str, site_id: str) -> str | None:
    """Terima subdomain (mis. "peppy-mermaid-aaac6c") atau UUID, kembalikan
    UUID site yang aktual. Netlify API menerima keduanya pada path /sites/{id},
    tetapi kita resolve untuk pesan yang lebih informatif.
    """
    # Terima: subdomain saja, URL lengkap (dengan/tanpa deploy prefix), atau UUID.
    raw = site_id.strip()
    if "netlify.app" in raw:
        # contoh: http://<deploy_id>--<subdomain>.netlify.app
        host = raw.split("//", 1)[-1].rstrip("/")
        host = host.split(".netlify.app", 1)[0]
        if "--" in host:
            host = host.split("--", 1)[-1]
        raw = host
    # UUID Netlify selalu mengandung "-" tetapi panjang 36 chars. Subdomain kita anggap
    # adalah string apapun yang BUKAN UUID (sederhana: jika tidak diawali huruf/angka
    # gabungan 8-4-4-4-12, treat as subdomain). Praktiknya, kita lampirkan ".netlify.app"
    # ke nilai yang jelas-jelas subdomain (mengandung "--" atau kata-pendek).
    if "." not in raw and not _looks_like_uuid(raw):
        raw = f"{raw}.netlify.app"
    return raw


def _looks_like_uuid(s: str) -> bool:
    import re
    return bool(re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", s))


def upload_to_netlify(zip_path: str, site_id: str | None = None) -> bool:
    token = os.getenv('NETLIFY_ACCESS_TOKEN')
    if not token:
        print("[Error] NETLIFY_ACCESS_TOKEN tidak ditemukan di file .env")
        return False

    if site_id:
        resolved = _resolve_site_id(token, site_id)
        url = f"https://api.netlify.com/api/v1/sites/{resolved}/deploys"
        print(f"[Proses] Redeploy ke site existing: {resolved}")
    else:
        url = "https://api.netlify.com/api/v1/sites"
        print("[Proses] Membuat site baru di Netlify ...")

    with open(zip_path, "rb") as f:
        res = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/zip",
            },
            data=f,
        )

    if res.status_code in (200, 201):
        data = res.json()
        print("[Sukses] File berhasil di-hosting.")
        # Pada respons deploy, key utamanya adalah deploy_ssl_url / ssl_url / url.
        live = data.get("ssl_url") or data.get("url") or data.get("deploy_ssl_url")
        admin = data.get("admin_url")
        site_url = data.get("url")
        print(f"  Live URL  : {live}")
        if site_url and site_url != live:
            print(f"  Site URL  : {site_url}")
        if admin:
            print(f"  Admin URL : {admin}")
        return True

    print(f"[Gagal] Upload gagal! (Status Code: {res.status_code})")
    print(res.text)
    return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Penggunaan:")
        print("  python -m stud_flow.uploader <path_html>            # buat site baru")
        print("  python -m stud_flow.uploader <path_html> <site_id>  # redeploy ke site existing")
        sys.exit(1)

    html_path = sys.argv[1]
    site_id_arg = sys.argv[2] if len(sys.argv) > 2 else None
    zip_path_temp = "site.zip"

    if not os.path.exists(html_path):
        print(f"[Error] File tidak ditemukan: {html_path}")
        sys.exit(1)

    print(f"[Proses] Mengompres file {html_path} menjadi folder site/...")
    zip_file(html_path, zip_path_temp)

    is_success = upload_to_netlify(zip_path_temp, site_id=site_id_arg)

    if is_success:
        print("[Proses] Membersihkan file ZIP sementara...")
        os.remove(zip_path_temp)
        print("[Selesai] Deployment berhasil!")
    else:
        print("[Peringatan] File ZIP (site.zip) tidak dihapus agar bisa dicek mengapa gagal.")