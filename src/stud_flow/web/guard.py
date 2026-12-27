"""Pembatas untuk server publik: siapa boleh memakai saldo LLM, dan seberapa banyak.

Tiga lapis, semuanya disimpan di output/usage.json supaya tidak hilang saat server dimulai ulang:
  - tiap pengunjung (cookie bertanda tangan)  STUD_PUBLIC_QUOTA kali, sekali untuk seterusnya
  - tiap alamat IP                            3 x STUD_PUBLIC_QUOTA per hari (cookie bisa dihapus)
  - seluruh pengunjung                        STUD_PUBLIC_DAILY kali per hari
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

COOKIE = "stud_visitor"


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


class QuotaExceeded(Exception):
    pass


class Guard:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "usage.json"
        self._lock = threading.Lock()
        self.quota = _env_int("STUD_PUBLIC_QUOTA", 0)
        self.daily = _env_int("STUD_PUBLIC_DAILY", 15)
        self._secret = (os.environ.get("STUD_SECRET") or self._stored_secret(folder)).encode()

    @staticmethod
    def _stored_secret(folder: Path) -> str:
        path = folder / ".secret"
        try:
            return path.read_text().strip()
        except OSError:
            folder.mkdir(parents=True, exist_ok=True)
            value = secrets.token_hex(32)
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                f.write(value)
            return value

    def _mac(self, text: str) -> str:
        return hmac.new(self._secret, text.encode(), hashlib.sha256).hexdigest()[:32]

    # ── Pengunjung ──
    def new_cookie(self) -> str:
        visitor = secrets.token_hex(12)
        return f"{visitor}.{self._mac('visitor:' + visitor)}"

    def visitor(self, cookie: str) -> str | None:
        """ID pengunjung, atau None bila cookie tidak ada / dipalsukan."""
        visitor, _, mac = (cookie or "").partition(".")
        ok = visitor.isalnum() and visitor.isascii() and hmac.compare_digest(mac.encode(), self._mac("visitor:" + visitor).encode())
        return visitor if ok else None

    # ── Hitungan ──
    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        today = datetime.now(timezone.utc).date().isoformat()
        if data.get("day") != today:
            data.update(day=today, total=0, ips={})
        data.setdefault("visitors", {})
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, self.path)

    def left(self, visitor: str | None) -> int:
        with self._lock:
            data = self._read()
        if data["total"] >= self.daily:
            return 0
        return max(0, self.quota - data["visitors"].get(visitor or "", 0))

    def take(self, visitor: str | None, ip: str) -> None:
        """Pakai satu jatah, atau QuotaExceeded. Hash IP hanya bertahan satu hari."""
        address = self._mac("ip:" + ip)
        with self._lock:
            data = self._read()
            if data["total"] >= self.daily:
                raise QuotaExceeded("Jatah semua pengunjung untuk hari ini sudah habis. Coba lagi besok.")
            if not visitor:
                raise QuotaExceeded("Cookie diblokir atau halaman belum dimuat ulang. Muat ulang halaman, lalu coba lagi.")
            if data["visitors"].get(visitor, 0) >= self.quota:
                raise QuotaExceeded(f"Jatahmu ({self.quota} peta) sudah terpakai.")
            if data["ips"].get(address, 0) >= 3 * self.quota:
                raise QuotaExceeded("Terlalu banyak peta dibuat dari jaringan ini hari ini. Coba lagi besok.")
            data["total"] += 1
            data["visitors"][visitor] = data["visitors"].get(visitor, 0) + 1
            data["ips"][address] = data["ips"].get(address, 0) + 1
            self._write(data)

    def refund(self, visitor: str) -> None:
        """Kembalikan jatah pengunjung bila kegagalannya bukan salah dia. Hitungan harian tetap."""
        with self._lock:
            data = self._read()
            if data["visitors"].get(visitor, 0) > 0:
                data["visitors"][visitor] -= 1
                self._write(data)
