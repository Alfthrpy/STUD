"""Menjalankan crew dan menjamin hasilnya model Pydantic yang diminta."""
from __future__ import annotations

import json
import re
from typing import Callable, Type, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def parse_json_as(text: str, model: Type[T]) -> T | None:
    """Objek JSON pertama di `text` yang cocok dengan `model` (tahan pagar ``` dan prosa)."""
    decoder = json.JSONDecoder(strict=False)
    for m in list(re.finditer(r"\{", text or ""))[:50]:
        try:
            obj, _ = decoder.raw_decode(text, m.start())
            return model.model_validate(obj)
        except (ValueError, ValidationError):
            continue
    return None


def run_crew(make_crew: Callable[[], object], inputs: dict, model: Type[T], attempts: int = 2) -> T:
    """Kickoff; bila keluaran akhir tidak sesuai skema atau error, ulang dari awal sampai `attempts` kali."""
    last: Exception | None = None
    for n in range(1, attempts + 1):
        try:
            result = make_crew().kickoff(inputs=inputs)
            out = result.pydantic if isinstance(result.pydantic, model) else parse_json_as(result.raw, model)
            if out is not None:
                return out
            last = ValueError(f"keluaran bukan {model.__name__}: {(result.raw or '')[:200]!r}")
        except Exception as e:  # noqa: BLE001 - galat LLM/jaringan bermacam-macam
            last = e
        print(f"  ⚠ Percobaan {n}/{attempts} gagal: {str(last)[:300]}")
    raise RuntimeError(f"Crew gagal menghasilkan {model.__name__} setelah {attempts} percobaan") from last
