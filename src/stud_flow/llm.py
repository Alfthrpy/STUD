"""Satu-satunya tempat memilih model LLM.

Urutan: env per peran (mis. GENERATOR_AGENT_MODEL) -> STUD_MODEL -> DEFAULT_MODEL.
Model di OpenRouter rutin dipensiunkan, jadi `preflight()` mengeceknya sebelum pipeline jalan.
"""
from __future__ import annotations

import os

import requests
from crewai import LLM

DEFAULT_MODEL = "openrouter/deepseek/deepseek-v4-flash"

ROLE_ENVS = (
    "DECOMPOSITION_AGENT_MODEL",
    "ROUTING_AGENT_MODEL",
    "VERIFICATION_CONTENT_MODEL",
    "GENERATOR_AGENT_MODEL",
    "VERIFICATION_PEDAGOGY_MODEL",
    "DIAGRAM_AGENT_MODEL",
)


def model_for(role_env: str) -> str:
    return os.environ.get(role_env) or os.environ.get("STUD_MODEL") or DEFAULT_MODEL


def get_llm(role_env: str, max_tokens: int = 16000) -> LLM:
    return LLM(model=model_for(role_env), max_tokens=max_tokens, timeout=300)


def missing_models(models: set[str], available: set[str]) -> list[str]:
    prefix = "openrouter/"
    return sorted(m for m in models if m.startswith(prefix) and m[len(prefix):] not in available)


def preflight() -> None:
    """Gagal cepat dengan pesan jelas bila ada model OpenRouter yang sudah tidak tersedia."""
    models = {model_for(r) for r in ROLE_ENVS}
    try:
        resp = requests.get("https://openrouter.ai/api/v1/models", timeout=20)
        resp.raise_for_status()
        available = {m["id"] for m in resp.json()["data"]}
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  ⚠ Tidak bisa mengecek daftar model OpenRouter ({e}); lanjut tanpa pengecekan.")
        return
    gone = missing_models(models, available)
    if gone:
        raise RuntimeError(
            f"Model tidak tersedia di OpenRouter: {', '.join(gone)}. "
            "Ganti lewat STUD_MODEL atau env per peran (lihat .env.example)."
        )
