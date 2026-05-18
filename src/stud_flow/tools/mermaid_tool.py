"""
mermaid_tool.py — Mermaid Diagram Generator Tool
=================================================
Accepts a natural-language description and returns valid Mermaid DSL.

Design decisions:
- Tool is the single source of truth for Mermaid syntax — content agents
  never write raw DSL themselves.
- Scope is intentionally broad: formal diagrams (flowchart, sequence, class)
  AND informal ones (analogy illustrations, data structure visualisations,
  mental models).
- Retry logic: up to MAX_RETRIES attempts. On failure the previous error is
  fed back to the LLM so it can self-correct.
- No CDN fallback concern here — validation only checks structural correctness
  of the DSL string.
"""

from __future__ import annotations

import os
import re
from typing import ClassVar

from crewai import LLM
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# ── Constants ──────────────────────────────────────────────────────────────────

MAX_RETRIES: int = 3

# All Mermaid diagram type keywords that a valid diagram may start with.
# Includes both formal (UML-style) and informal/creative types.
_VALID_STARTS: tuple[str, ...] = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "classDiagram",
    "erDiagram",
    "stateDiagram",
    "stateDiagram-v2",
    "gantt",
    "mindmap",
    "journey",
    "quadrantChart",
    "xychart-beta",
    "block-beta",
    "packet-beta",
    "timeline",
    "pie",
    "sankey-beta",
    "requirementDiagram",
    "gitGraph",
    "C4Context",
)

_DIAGRAM_TYPE_GUIDE = """
Choose the MOST APPROPRIATE type for the content:

FORMAL / STRUCTURAL:
  flowchart LR / TD     → process flows, algorithm steps, decision trees
  sequenceDiagram       → API calls, protocol handshakes, message passing
  classDiagram          → OOP relationships, inheritance, composition
  erDiagram             → database schemas, entity relationships
  stateDiagram-v2       → lifecycle states, FSMs, transitions

INFORMAL / CREATIVE (preferred for analogies and visual explanations):
  mindmap               → concept maps, idea hierarchies, mental models
  flowchart LR / TD     → analogy structures, cause-and-effect chains
  quadrantChart         → 2×2 comparisons, risk matrices, trade-offs
  timeline              → chronological events, evolution of a technology
  pie                   → proportional breakdowns, ratio illustrations
  xychart-beta          → trend illustrations, performance comparisons

DATA STRUCTURE ILLUSTRATIONS (use flowchart or classDiagram):
  flowchart TD          → linked list, tree traversal, heap, stack, queue
  classDiagram          → struct layout, interface hierarchy
"""


# ── Input schema ───────────────────────────────────────────────────────────────

class MermaidInput(BaseModel):
    diagram_description: str = Field(
        ...,
        description=(
            "Natural language description of what the diagram should show. "
            "Be specific: include what concept is illustrated, what nodes/steps exist, "
            "their relationships, and any important labels. "
            "Examples:\n"
            "- 'A flowchart of the TCP three-way handshake: Client→SYN→Server, "
            "Server→SYN-ACK→Client, Client→ACK→Server'\n"
            "- 'A mindmap showing why caching matters: root=Caching, "
            "branches=Speed/Cost/Scalability, each with 2 leaf examples'\n"
            "- 'A flowchart illustrating a stack (analogy: plate stack): "
            "Push adds plate on top, Pop removes from top, Peek looks at top'"
        ),
    )
    diagram_type: str = Field(
        default="auto",
        description=(
            "Preferred Mermaid diagram type. Use 'auto' to let the tool decide "
            "based on the description. Options: flowchart | sequenceDiagram | "
            "classDiagram | erDiagram | stateDiagram-v2 | mindmap | gantt | "
            "timeline | pie | quadrantChart | xychart-beta | auto"
        ),
    )


# ── Tool ──────────────────────────────────────────────────────────────────────

class GenerateMermaidDiagramTool(BaseTool):
    """
    Generates valid Mermaid DSL from a natural-language diagram description.

    The tool uses an internal LLM call (configurable via DIAGRAM_AGENT_MODEL)
    and retries up to MAX_RETRIES times if the output fails structural
    validation, feeding the previous error back to the model each iteration.
    """

    name: str = "generate_mermaid_diagram"
    description: str = (
        "Generates a valid Mermaid diagram from a natural language description. "
        "Use this for any slide that would benefit from a visual diagram — including "
        "process flows, concept maps, analogies, data structure illustrations, "
        "comparisons, timelines, and state machines. "
        "Returns ready-to-embed Mermaid DSL. "
        "Do NOT call this for slides that use a real photo (illustration_url)."
    )
    args_schema: type[BaseModel] = MermaidInput

    # Class-level constants (not instance fields — avoids Pydantic field issues)
    _model_env_key: ClassVar[str] = "DIAGRAM_AGENT_MODEL"
    _default_model: ClassVar[str] = "gemini/gemini-2.0-flash"
    _max_tokens: ClassVar[int] = 1024

    # ── Public entry point ─────────────────────────────────────────────────

    def _run(self, diagram_description: str, diagram_type: str = "auto") -> str:
        """
        Runs the Mermaid generation loop with retry on validation failure.

        Returns:
            Clean, validated Mermaid DSL string (no fences, no commentary).

        Raises:
            RuntimeError: If all retries are exhausted without valid output.
        """
        llm = LLM(
            model=os.environ.get(self._model_env_key, self._default_model),
            max_tokens=self._max_tokens,
        )

        last_error: str | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            raw = self._call_llm(llm, diagram_description, diagram_type, last_error)
            try:
                dsl = self._clean_and_validate(raw)
                return dsl
            except ValueError as exc:
                last_error = str(exc)
                if attempt < MAX_RETRIES:
                    continue  # retry with error feedback

        raise RuntimeError(
            f"[GenerateMermaidDiagramTool] Failed to generate valid Mermaid DSL "
            f"after {MAX_RETRIES} attempts. Last error: {last_error}\n"
            f"Description: {diagram_description}"
        )

    # ── Internal helpers ───────────────────────────────────────────────────

    def _call_llm(
        self,
        llm: LLM,
        description: str,
        diagram_type: str,
        previous_error: str | None,
    ) -> str:
        type_instruction = (
            f"Preferred diagram type: {diagram_type}"
            if diagram_type != "auto"
            else "Choose the most appropriate diagram type from the guide below."
        )

        error_section = ""
        if previous_error:
            error_section = (
                f"\n\nPREVIOUS ATTEMPT FAILED — fix this error:\n{previous_error}\n"
                "Do not repeat the same mistake.\n"
            )

        prompt = f"""You are a Mermaid diagram expert. Generate ONLY valid Mermaid DSL.

{type_instruction}

{_DIAGRAM_TYPE_GUIDE}

Diagram description:
{description}
{error_section}
STRICT RULES:
1. Output ONLY raw Mermaid DSL — no markdown fences (``` or ~~~), no explanation, no commentary.
2. Start directly with the diagram type keyword (e.g. "flowchart LR", "sequenceDiagram", "mindmap").
3. Node IDs: use short ASCII identifiers only (A, B, C, or CamelCase words). No spaces in IDs.
4. Labels: keep concise (max 6 words). Wrap multi-word labels in double quotes.
5. No HTML tags inside the diagram.
6. The diagram MUST be syntactically correct and renderable by mermaid.js v11.
7. PARETO PRINCIPLE (80/20): Strip away minor details, edge cases, and noise. Draw ONLY the absolute core components that deliver 80% of the fundamental understanding.
8. FIRST PRINCIPLES / COGNITIVE LOAD: Keep the structure minimalistic. Aim for a maximum of 5-9 primary nodes. If the description is too complex, abstract it into higher-level groupings instead of creating a spaghetti diagram.
9. VISUAL CLARITY: In UML/Sequence diagrams, omit variable types, return types, or explicit activation boxes unless strictly requested. Focus purely on the *flow of logic* or *analogy*.

Output now:"""

        messages = [{"role": "user", "content": prompt}]
        return llm.call(messages)

    def _clean_and_validate(self, raw: str) -> str:
        """
        Strips markdown fences and validates basic structural correctness.

        Raises:
            ValueError: With a descriptive message that will be fed back to the LLM.
        """
        if not raw or not raw.strip():
            raise ValueError("Empty output received from LLM.")

        # Strip markdown code fences (```mermaid ... ``` or ``` ... ```)
        cleaned = re.sub(r"^```(?:mermaid)?\s*\n?", "", raw.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned.strip())
        cleaned = cleaned.strip()

        if not cleaned:
            raise ValueError("Output was only markdown fences with no content.")

        # Validate: must start with a recognised Mermaid keyword
        first_token = cleaned.split()[0] if cleaned.split() else ""
        if not any(cleaned.startswith(kw) for kw in _VALID_STARTS):
            raise ValueError(
                f"Output does not start with a valid Mermaid diagram keyword. "
                f"Got first token: '{first_token}'. "
                f"Must start with one of: {', '.join(_VALID_STARTS[:8])}..."
            )

        # Validate: must have at least 2 lines (type declaration + at least one node)
        lines = [ln for ln in cleaned.splitlines() if ln.strip()]
        if len(lines) < 2:
            raise ValueError(
                "Diagram has only one line — too short to be a valid diagram. "
                "Add at least one node or relationship."
            )

        # Heuristic: detect if LLM accidentally included prose after the diagram
        # (common when it adds "This diagram shows..." after the DSL)
        cleaned = self._trim_trailing_prose(cleaned)

        return cleaned

    @staticmethod
    def _trim_trailing_prose(dsl: str) -> str:
        """
        Removes any non-Mermaid prose lines that the LLM appended after the DSL.
        Stops at the first line that looks like natural language (sentence with spaces
        but no Mermaid-specific tokens).
        """
        mermaid_tokens = re.compile(r'[->\[\]{}()|:.]|-->|---|==>')
        lines = dsl.splitlines()
        result = []
        for line in lines:
            stripped = line.strip()
            # Blank lines are fine inside diagrams
            if not stripped:
                result.append(line)
                continue
            # If the line has Mermaid-specific tokens → keep it
            if mermaid_tokens.search(stripped):
                result.append(line)
                continue
            # If it looks like normal prose (all lowercase words, no tokens) → stop
            if re.match(r'^[A-Za-z][a-z ,]+\.$', stripped):
                break
            result.append(line)
        return "\n".join(result).strip()
