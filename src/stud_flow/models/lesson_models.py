"""Materi satu konsep: rangkaian kartu pendek, satu ide per layar.

LLM memilih `type` dan mengisi datanya; tampilan dan interaksinya sudah jadi di viewer.
`stud_flow.checks` membuang kartu yang datanya tidak lengkap.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CardType = Literal["say", "choice", "order", "match", "cells", "flow", "code", "chart", "compare", "image"]
INTERACTIVE = ("choice", "order", "match")
SHOWING = ("cells", "flow", "code", "chart", "compare", "image")


class Pair(BaseModel):
    left: str
    right: str


class Node(BaseModel):
    id: str
    label: str


class Edge(BaseModel):
    source: str
    target: str
    label: str = ""


class Frame(BaseModel):
    """Satu langkah animasi pada kartu cells, flow, atau code."""
    note: str
    values: list[str] = Field(default_factory=list)  # cells: isi kotak pada langkah ini
    active: list[str] = Field(default_factory=list)  # cells: indeks (0-based); flow: id simpul; code: nomor baris (1-based)


class Stop(BaseModel):
    """Satu posisi geser pada kartu chart."""
    label: str
    values: list[float]  # satu angka per `series`


class Card(BaseModel):
    type: CardType
    title: str
    text: str = ""
    options: list[str] = Field(default_factory=list)   # choice
    answer_index: int = 0                              # choice, 0-based
    why: str = ""                                      # choice, order: penjelasan setelah menjawab
    items: list[str] = Field(default_factory=list)     # order: dalam urutan yang BENAR
    pairs: list[Pair] = Field(default_factory=list)    # match
    frames: list[Frame] = Field(default_factory=list)  # cells, flow, code
    numbered: bool = False                             # cells: tampilkan indeks 0, 1, 2, … di bawah kotak
    nodes: list[Node] = Field(default_factory=list)    # flow
    edges: list[Edge] = Field(default_factory=list)    # flow
    code: str = ""                                     # code
    series: list[str] = Field(default_factory=list)    # chart
    unit: str = ""                                     # chart
    stops: list[Stop] = Field(default_factory=list)    # chart
    columns: list[str] = Field(default_factory=list)   # compare
    rows: list[list[str]] = Field(default_factory=list)
    image_url: str = ""
    image_credit: str = ""                             # diisi kode
    sources: list[str] = Field(default_factory=list)   # mis. ["S1"]


class CardCheck(BaseModel):
    card: int  # 1-based
    working: str = ""  # ditulis sebelum putusan, supaya model menghitung dulu
    correct_options: list[str] = Field(default_factory=list)  # choice: semua huruf yang bisa dibela sebagai jawaban
    mistake: str = ""


class LessonReview(BaseModel):
    """Output of: check_lesson"""
    checks: list[CardCheck] = Field(default_factory=list)


class SourceRef(BaseModel):
    """Sumber nyata yang diberikan ke penulis (diisi kode, bukan LLM)."""
    id: str
    title: str
    locator: str = ""  # mis. "hal. 63, Linked Lists"
    url: str = ""


class Term(BaseModel):
    """Satu istilah di glosarium materi."""
    term: str
    meaning: str
    also: list[str] = Field(default_factory=list)  # tulisan lain yang dipakai di kartu


class Lesson(BaseModel):
    """Output of: write_lesson"""
    concept_id: str = ""
    concept_name: str = ""
    cards: list[Card]
    summary: list[str] = Field(default_factory=list)  # 3 kalimat yang layak diingat
    terms: list[Term] = Field(default_factory=list)  # glosarium
    references: list[SourceRef] = Field(default_factory=list)  # diisi kode
