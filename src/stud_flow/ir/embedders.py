"""
stud_flow.ir.embedders — Embedding Functions untuk Information Retrieval
=========================================================================
Menyediakan embedding function yang dipakai di seluruh pipeline IR:
  - embed.py (indexing)
  - query.py (retrieval testing)
  - ir_search_tool.py (agent tool)

Pilihan embedder:
  "local"       → LocalJinaEmbeddingFunction  (SentenceTransformer, GPU/CPU)
  "openrouter"  → NemotronEmbeddingFunction   (via OpenRouter API, butuh API key)

Gunakan get_embedding_function() sebagai factory — jangan instansiasi langsung
kecuali untuk testing/debugging.
"""

import time
from typing import Literal

import requests
from chromadb import EmbeddingFunction, Documents, Embeddings

# ─── Konstanta model ──────────────────────────────────────────────────────────
OPENROUTER_EMBED_MODEL = "nvidia/llama-nemotron-embed-vl-1b-v2:free"
LOCAL_JINA_MODEL       = "jinaai/jina-embeddings-v5-text-nano"

EmbedderType = Literal["openrouter", "local"]


# ─── OpenRouter Nemotron (cloud) ──────────────────────────────────────────────
class NemotronEmbeddingFunction(EmbeddingFunction):
    """
    Embed via OpenRouter API menggunakan model Nemotron.
    Dimensi output: 2048.
    Memerlukan OPENROUTER_API_KEY di environment.
    """
    def __init__(self, api_key: str, model: str = OPENROUTER_EMBED_MODEL):
        self.api_key = api_key
        self.model   = model
        self.url     = "https://openrouter.ai/api/v1/embeddings"

    def __call__(self, input: Documents) -> Embeddings:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type":  "application/json",
            "X-Title":       "STUD-Flow-IR",
        }
        payload = {"model": self.model, "input": input}

        for attempt in range(3):
            try:
                resp = requests.post(self.url, headers=headers, json=payload, timeout=90)
                resp.raise_for_status()
                data = resp.json()["data"]
                return [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
            except requests.HTTPError as e:
                if resp.status_code == 429:
                    wait = 2 ** attempt * 10
                    print(f"  ⏳ Rate limit, retry dalam {wait}s...")
                    time.sleep(wait)
                else:
                    raise RuntimeError(f"Embedding API error {resp.status_code}: {e}") from e
        raise RuntimeError("Gagal embed setelah 3 kali retry.")


# ─── Local Jina (SentenceTransformer, CUDA/CPU) ───────────────────────────────
class LocalJinaEmbeddingFunction(EmbeddingFunction):
    """
    Embed lokal via SentenceTransformer (jinaai/jina-embeddings-v5-text-nano).
    Dimensi output: 768.
    Otomatis pakai CUDA jika tersedia, fallback ke CPU.
    """
    def __init__(self, model_name: str = LOCAL_JINA_MODEL, batch_size: int = 16):
        import torch
        from sentence_transformers import SentenceTransformer

        self.batch_size = batch_size
        self.device     = "cuda" if torch.cuda.is_available() else "cpu"
        self.model      = SentenceTransformer(
            model_name,
            trust_remote_code=True,
            device=self.device,
            model_kwargs={"torch_dtype": torch.float16},
        )
        print(f"  📦 Embedder: {model_name} | device: {self.device.upper()}")

    def __call__(self, input: Documents) -> Embeddings:
        embeddings = self.model.encode(
            input,
            task="retrieval",
            normalize_embeddings=True,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )
        return embeddings.tolist()


# ─── Factory ──────────────────────────────────────────────────────────────────
def get_embedding_function(
    embedder_type: EmbedderType,
    api_key: str | None = None,
) -> EmbeddingFunction:
    """
    Buat embedding function berdasarkan tipe yang dipilih.

    Args:
        embedder_type : "openrouter" atau "local"
        api_key       : OPENROUTER_API_KEY, wajib jika embedder_type == "openrouter"

    Returns:
        Instance EmbeddingFunction siap pakai.
    """
    if embedder_type == "openrouter":
        if not api_key:
            raise ValueError("api_key wajib diisi untuk embedder 'openrouter'")
        return NemotronEmbeddingFunction(api_key=api_key)
    if embedder_type == "local":
        return LocalJinaEmbeddingFunction()
    raise ValueError(f"Embedder tidak dikenal: '{embedder_type}'. Pilih 'openrouter' atau 'local'.")
