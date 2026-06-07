"""
Mermaid diagram generation tool.

The LLM generates only Mermaid DSL. Real render validation is handled by the
Mermaid CLI evaluation script; this tool focuses on strict prompting and basic
normalization so bad DSL is less likely to reach the viewer.
"""

from __future__ import annotations

import os
import re
import logging
from typing import ClassVar

from crewai import LLM
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# ── Constants ──────────────────────────────────────────────────────────────────

MAX_RETRIES: int = 3
logger = logging.getLogger(__name__)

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
    "block-beta",
    "timeline",
    "pie",
    "sankey-beta",
    "requirementDiagram",
    "gitGraph",
    "C4Context",
)

_DIAGRAM_TYPE_GUIDE = """
Use only these render-stable Mermaid diagram types:

FLOWCHART (preferred for most educational diagrams)
  Header:
    flowchart LR
    flowchart TD
  Node syntax:
    A["Short label"]
    B["Another label"]
  Edge syntax:
    A --> B
    A -->|label| B
    A -.-> B
  Subgraph syntax:
    subgraph G1["Group label"]
      A --> B
    end
  Safe example:
    flowchart LR
      A["Input"] --> B["Process"]
      B --> C["Output"]

SEQUENCE DIAGRAM
  Header:
    sequenceDiagram
  Participant syntax:
    participant Client
    participant Server
  Message syntax:
    Client->>Server: Request
    Server-->>Client: Response

CLASS DIAGRAM
  Header:
    classDiagram
  Class syntax:
    class ArrayList
  Relationship syntax:
    List <|-- ArrayList
    ArrayList : add(item)

STATE DIAGRAM
  Header:
    stateDiagram-v2
  Transition syntax:
    [*] --> Idle
    Idle --> Processing

MINDMAP
  Header:
    mindmap
  Syntax:
    root((Main Concept))
      Branch
        Leaf

PIE
  Header:
    pie title Short Title
  Slice syntax:
    "Label" : 40

QUADRANT
  Header:
    quadrantChart
  Syntax:
    title Short Title
    x-axis Low --> High
    y-axis Low --> High
    quadrant-1 High / High
    Item A: [0.7, 0.8]
  Each plotted item must contain EXACTLY two numeric coordinates.

Do NOT use these diagram types in this project version:
  xychart-beta, timeline, block-beta, packet-beta, sankey-beta, gitGraph,
  gantt, requirementDiagram, C4Context, erDiagram, journey.
"""



class MermaidInput(BaseModel):
    diagram_description: str = Field(
        ...,
        description=(
            "Natural-language description of the educational diagram. Include the "
            "concept, nodes/steps, relationships, edge labels, and intended learning point."
        ),
    )
    diagram_type: str = Field(
        default="auto",
        description=(
            "Preferred Mermaid diagram type. Use 'auto' to let the tool choose. "
            "Allowed: flowchart | sequenceDiagram | classDiagram | stateDiagram-v2 | "
            "mindmap | pie | quadrantChart | auto"
        ),
    )


class GenerateMermaidDiagramTool(BaseTool):
    """Generate Mermaid DSL from a natural-language description."""

    name: str = "generate_mermaid_diagram"
    description: str = (
        "Generates render-safe Mermaid DSL from a natural-language description. "
        "Use only when a slide needs a structural visual: process flow, algorithm "
        "steps, dependency, state transition, hierarchy, class relationship, or "
        "small comparison. Do not use for plain definitions or visuals that merely "
        "repeat the slide text."
    )
    args_schema: type[BaseModel] = MermaidInput

    _model_env_key: ClassVar[str] = "DIAGRAM_AGENT_MODEL"
    _default_model: ClassVar[str] = "openrouter/qwen/qwen3-coder"
    _max_tokens: ClassVar[int] = 1024


    def _run(self, diagram_description: str, diagram_type: str = "auto") -> str:
        """
        Jalankan loop generasi Mermaid dengan retry jika gagal.

        Return:
            String Mermaid DSL yang bersih (tanpa fence, tanpa komentar).
            Mengembalikan string kosong jika semua retry habis.
        """
        model = os.environ.get(self._model_env_key, self._default_model)
        llm = LLM(model=model, max_tokens=self._max_tokens, temperature=0)

        last_error: str | None = None

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                raw = self._call_llm(llm, diagram_description, diagram_type, last_error)
            except Exception as exc:
                last_error = f"LLM call error: {exc}"
                logger.warning("[MermaidTool] Attempt %s/%s — LLM error: %s", attempt, MAX_RETRIES, exc)
                continue

            try:
                dsl = self._clean(raw)
                logger.info("[MermaidTool] Success on attempt %s", attempt)
                return dsl
            except ValueError as exc:
                last_error = str(exc)
                logger.warning("[MermaidTool] Attempt %s/%s — clean error: %s", attempt, MAX_RETRIES, exc)

        logger.warning(
            "[MermaidTool] Failed after %s attempts. Last error: %s | Description: %.200s",
            MAX_RETRIES, last_error, diagram_description,
        )
        return ""

    def _call_llm(
        self,
        llm: LLM,
        description: str,
        diagram_type: str,
        previous_error: str | None,
    ) -> str:
        type_instruction = (
            f"Requested diagram type: {diagram_type}"
            if diagram_type != "auto"
            else "Choose the safest appropriate diagram type from the guide below."
        )

        error_section = (
            f"\n\nPREVIOUS ATTEMPT FAILED. Fix this error:\n{previous_error}\n"
            "Do not repeat the same mistake.\n"
        ) if previous_error else ""

        prompt = f"""You are a Mermaid.js v11 diagram compiler assistant.
Your only job is to emit syntactically valid Mermaid DSL that can render in mermaid.js v11 and Mermaid CLI.

{type_instruction}

{_DIAGRAM_TYPE_GUIDE}

Diagram request:
{description}
{error_section}
STRICT OUTPUT RULES:
1. Output ONLY raw Mermaid DSL. No markdown fences, no explanation, no commentary.
2. The first non-empty line MUST be one of:
   flowchart LR, flowchart TD, sequenceDiagram, classDiagram, stateDiagram-v2,
   mindmap, pie title ..., quadrantChart.
3. Prefer flowchart LR or flowchart TD unless another allowed type is clearly better.
4. Use ASCII node IDs that start with letters: A, B, C, NodeA, Step1. Never use IDs like 1, 2b, 65.
5. Separate node IDs from labels. Use A["Label text"], then refer to A later.
6. Quote every flowchart label with double quotes: A["Input Size"], B["O(n log n)"].
7. Escape or avoid problematic label characters. Prefer plain words over symbols.
8. Do not use emoji, HTML tags, Markdown, comments, styling, click actions, or external links.
9. Do not use xychart-beta, timeline, block-beta, packet-beta, sankey-beta, gantt, gitGraph, C4Context, erDiagram, or journey.
10. Do not use multi-target syntax with &: write one edge per line.
11. Do not use edge syntax like A -->["label"]. Correct form: A -->|label| B.
12. Do not quote edge labels inside pipes. Correct: A -->|O(1) Access| B. Wrong: A -->|"O(1) Access"| B.
13. For dotted arrows, use exactly -.->. Do not emit -.-->, -.-->|label|, or any hybrid arrow.
14. Do not put newline escapes inside labels. Correct: A["Value A Addr 0"]. Wrong: A["Value A\\nAddr 0"].
15. Do not reuse subgraph IDs. Use G1, G2, G3 if subgraphs are needed.
16. Keep diagrams small: 3-7 nodes preferred, 9 nodes maximum.
17. Keep labels short: 1-5 words. Use Indonesian labels if the request is Indonesian.
18. For quadrantChart, every plotted item must be one point only: Item: [0.7, 0.8]. Never use four coordinates.
19. If you use quadrantChart or any 2x2 matrix, the X axis and Y axis MUST be explicit and meaningful.
    Good:
      x-axis Low Time Cost --> High Time Cost
      y-axis Low Memory Use --> High Memory Use
    Bad:
      x-axis Low --> High
      y-axis Low --> High
20. Use a visual theme that supports readability. If you add styles, use high-contrast
    combinations only. Do not use dark/purple node backgrounds with white labels if
    the label becomes hard to read in a dark viewer. Prefer light fills with dark text,
    or avoid custom styles entirely.
21. Labels must remain readable after rendering: short words, no dense paragraphs,
    no tiny text, no low-contrast color combinations.
22. Return a complete diagram, not a partial snippet.

VALID FLOWCHART PATTERN:
flowchart LR
  A["Input"] --> B["Process"]
  B -->|result| C["Output"]

VALID SUBGRAPH PATTERN:
flowchart TD
  subgraph G1["Memory"]
    A["Address"] --> B["Value"]
  end
  B --> C["Operation"]

Output now:"""

        messages = [{"role": "user", "content": prompt}]
        return llm.call(messages)

    def _clean(self, raw: str) -> str:
        """
        Clean LLM output into Mermaid DSL ready for render validation.
        """
        if not raw or not raw.strip():
            raise ValueError("Empty LLM output.")

        dsl = re.sub(r"^```(?:mermaid)?\s*\n?", "", raw.strip(), flags=re.IGNORECASE)
        dsl = re.sub(r"\n?```\s*$", "", dsl.strip()).strip()

        if not dsl:
            raise ValueError("Output only contained markdown fences.")

        dsl = (
            dsl.replace("→", "-->")
               .replace("←", "<--")
               .replace("–", "-")
               .replace("—", "-")
               .replace("\u201c", '"') 
               .replace("\u201d", '"')  
               .replace("\u2018", "'") 
               .replace("\u2019", "'")  
        )
        dsl = self._normalize_common_syntax(dsl)

        dsl = self._trim_trailing_prose(dsl)

        first_line = next((ln.strip() for ln in dsl.splitlines() if ln.strip()), "")
        if not any(first_line.startswith(kw) for kw in _VALID_STARTS):
            first_token = first_line.split()[0] if first_line.split() else "(kosong)"
            raise ValueError(
                f"Output does not start with a valid Mermaid keyword. "
                f"First token: '{first_token}'. "
                f"Must start with one of: {', '.join(_VALID_STARTS[:6])}..."
            )
        content_lines = [ln for ln in dsl.splitlines() if ln.strip()]
        if len(content_lines) < 2:
            raise ValueError(
                "Diagram has only one line. Add at least one node or relationship."
            )

        return dsl

    def _clean_and_validate(self, raw: str) -> str:
        """Compatibility alias used by slide validators and audit scripts."""
        return self._clean(raw)

    @staticmethod
    def _normalize_common_syntax(dsl: str) -> str:
        """Fix common LLM Mermaid mistakes that are safe and mechanical."""
        dsl = dsl.replace(r"\n", " ")
        dsl = re.sub(r"\|\"([^\"]+)\"\|", r"|\1|", dsl)
        dsl = re.sub(r"-\.-->", "-.->", dsl)
        dsl = re.sub(r"--\s*\"([^\"]+)\"\s*-->", r"-->|\1|", dsl)
        dsl = re.sub(r"-->\s*\[\"([^\"]+)\"\]", r"-->|\1|", dsl)
        return dsl

    @staticmethod
    def _trim_trailing_prose(dsl: str) -> str:
        """
        Hapus baris prose yang kadang ditambahkan LLM setelah DSL.
        Heuristik: baris tanpa token Mermaid yang terlihat seperti kalimat biasa.
        """
        mermaid_tokens = re.compile(r'[->\[\]{}()|:.]|-->|---|==>')
        lines = dsl.splitlines()
        result = []

        for line in lines:
            stripped = line.strip()
            if not stripped:
                result.append(line) 
                continue
            if mermaid_tokens.search(stripped):
                result.append(line) 
                continue
            if re.match(r'^[A-Za-z][a-z ,]+\.$', stripped):
                break 
            result.append(line)

        return "\n".join(result).strip()
