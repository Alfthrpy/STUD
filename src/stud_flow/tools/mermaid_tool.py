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
import logging
from typing import ClassVar

from crewai import LLM
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# ── Constants ──────────────────────────────────────────────────────────────────

MAX_RETRIES: int = 3
logger = logging.getLogger(__name__)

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
        "Call this tool ONLY when the slide's core idea has an inherent STRUCTURE, "
        "SEQUENCE, or RELATIONSHIP that a learner must mentally model — and that "
        "would be significantly harder to grasp from text alone (Dual Coding Theory: "
        "adding a visual channel only helps when it carries information the verbal "
        "channel cannot carry equally well). "
        "GOOD USE CASES: process flows with ordered steps (algorithm execution, "
        "request lifecycle), structural hierarchies (tree/graph data structures, "
        "class relationships, FSM states), and spatial comparisons (trade-off quadrants). "
        "DO NOT CALL for: definitions, single-concept assertions, analogies that read "
        "clearly as prose, or any slide where the diagram would just restate what the "
        "text already says. When in doubt, skip the diagram — a clear explanation "
        "is always better than a forced visual. "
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
            try:
                raw = self._call_llm(llm, diagram_description, diagram_type, last_error)
            except Exception as exc:
                last_error = str(exc)
                logger.warning(
                    "[GenerateMermaidDiagramTool] LLM call failed on attempt %s/%s: %s",
                    attempt,
                    MAX_RETRIES,
                    exc,
                )
                if attempt < MAX_RETRIES:
                    continue
                return ""

            try:
                dsl = self._clean_and_validate(raw)
                return dsl
            except ValueError as exc:
                last_error = str(exc)
                if attempt < MAX_RETRIES:
                    continue  # retry with error feedback

        logger.warning(
            "[GenerateMermaidDiagramTool] Failed to generate valid Mermaid DSL "
            "after %s attempts. Dropping diagram instead of failing the run. "
            "Last error: %s | Description: %s",
            MAX_RETRIES,
            last_error,
            diagram_description,
        )
        return ""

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
        Strips markdown fences, auto-corrects minor issues, and validates syntax.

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

        # Heuristic: detect if LLM accidentally included prose after the diagram
        # (common when it adds "This diagram shows..." after the DSL)
        cleaned = self._trim_trailing_prose(cleaned)

        # Validate: must start with a recognised Mermaid keyword
        lines_raw = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
        if not lines_raw:
            raise ValueError("No content lines found in diagram.")
            
        header = lines_raw[0]
        if not any(header.startswith(kw) for kw in _VALID_STARTS):
            first_token = header.split()[0] if header.split() else ""
            raise ValueError(
                f"Output does not start with a valid Mermaid diagram keyword. "
                f"Got first token: '{first_token}'. "
                f"Must start with one of: {', '.join(_VALID_STARTS[:8])}..."
            )

        if len(lines_raw) < 2:
            raise ValueError(
                "Diagram has only one line — too short to be a valid diagram. "
                "Add at least one node or relationship."
            )

        # Apply auto-corrections (minor issues like arrow fixes)
        cleaned = self._auto_correct(cleaned)

        # Strictly validate syntax
        self._validate_syntax(cleaned)

        return cleaned

    def _auto_correct(self, dsl: str) -> str:
        lines = dsl.splitlines()
        corrected_lines = []
        
        # Identify diagram type
        first_line = ""
        for line in lines:
            if line.strip():
                first_line = line.strip()
                break
                
        is_flowchart = any(first_line.startswith(kw) for kw in ["flowchart", "graph"])
        
        for line in lines:
            stripped = line.strip()
            if not stripped:
                corrected_lines.append(line)
                continue
                
            # 1. Strip raw HTML tags (e.g. <br>, <b>, <i>, <span>...)
            line_clean = re.sub(r"<br\s*/?>", " ", line, flags=re.IGNORECASE)
            line_clean = re.sub(r"<[^>]+>", "", line_clean)
            
            # 2. Flowchart-specific corrections
            if is_flowchart:
                # Auto-correct invalid arrow "->" to "-->" (only single dash)
                line_clean = re.sub(r"(?<![-])->\|", "-->|", line_clean)
                line_clean = re.sub(r"(?<![-])->(?![->])", "-->", line_clean)
                line_clean = self._quote_special_flowchart_labels(line_clean)
                
            corrected_lines.append(line_clean)
            
        return "\n".join(corrected_lines)

    @staticmethod
    def _quote_special_flowchart_labels(line: str) -> str:
        """
        Mermaid accepts labels with punctuation when they are quoted, e.g.
        A["Sel 1002: 7"]. Some models emit A[Sel 1002: 7], so normalize it
        before validation instead of forcing a costly LLM retry.
        """
        special_chars = re.compile(r"[\(\)\[\]\{\}:,\/]")

        def needs_quote(label: str) -> bool:
            stripped = label.strip()
            return bool(stripped and not stripped.startswith('"') and special_chars.search(stripped))

        def quote(label: str) -> str:
            escaped = label.strip().replace('"', r"\"")
            return f'"{escaped}"'

        def replace(pattern: str, template):
            def repl(match: re.Match) -> str:
                node_id = match.group("id")
                label = match.group("label")
                if not needs_quote(label):
                    return match.group(0)
                return template(node_id, quote(label))

            return re.sub(pattern, repl, line)

        # More specific shapes first so standard bracket/paren patterns do not
        # partially rewrite them.
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\[\[(?P<label>[^"\]]*?)\]\]',
            lambda node_id, label: f"{node_id}[[{label}]]",
        )
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\[\((?P<label>[^"\)]*?)\)\]',
            lambda node_id, label: f"{node_id}[({label})]",
        )
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\(\[(?P<label>[^"\]]*?)\]\)',
            lambda node_id, label: f"{node_id}([{label}])",
        )
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\(\((?P<label>[^"\)]*?)\)\)',
            lambda node_id, label: f"{node_id}(({label}))",
        )
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\[(?P<label>[^"\[\]]*?[\(\)\{\}:,\/][^"\[\]]*?)\]',
            lambda node_id, label: f"{node_id}[{label}]",
        )
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\((?P<label>[^"\(\)]*?[\[\]\{\}:,\/][^"\(\)]*?)\)',
            lambda node_id, label: f"{node_id}({label})",
        )
        line = replace(
            r'\b(?P<id>[a-zA-Z0-9_-]+)\s*\{(?P<label>[^"\{\}]*?)\}',
            lambda node_id, label: f"{node_id}{{{label}}}",
        )
        return line

    def _validate_syntax(self, dsl: str):
        lines = [ln.strip() for ln in dsl.splitlines() if ln.strip()]
        header = lines[0]
        is_flowchart = any(header.startswith(kw) for kw in ["flowchart", "graph"])
        
        for idx, line in enumerate(lines, 1):
            # Count double quotes (excluding escaped ones)
            quotes_count = len(re.findall(r'(?<!\\)"', line))
            if quotes_count % 2 != 0:
                raise ValueError(
                    f"Line {idx}: Unclosed double quotes detected. "
                    f"Line content: '{line}'"
                )
                
            if is_flowchart:
                # Helper to check if a label has special chars and isn't quoted
                def check_label(node_id, label, open_sym, close_sym):
                    label_stripped = label.strip()
                    if not label_stripped.startswith('"'):
                        if any(c in label_stripped for c in ['(', ')', '[', ']', '{', '}', ':', ',', '/']):
                            raise ValueError(
                                f"Line {idx}: Node '{node_id}' has a label '{label_stripped}' containing special characters "
                                f"(parentheses, brackets, colons, slashes, or commas) but is not wrapped in double quotes. "
                                f"In Mermaid, you must wrap labels with special characters in double quotes. "
                                f"Correct format: {node_id}{open_sym}\"{label_stripped}\"{close_sym}"
                            )

                # Node ID: alphanumeric + underscores/dashes
                # 1. Double brackets [[ ... ]]
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*\[\[([^"]*?)\]\]', line):
                    check_label(match.group(1), match.group(2), "[[", "]]")
                    
                # 2. Cylinder [( ... )]
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*\[\(([^"]*?)\)\]', line):
                    check_label(match.group(1), match.group(2), "[(", ")]")
                    
                # 3. Round-rect ([ ... ])
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*\(\[([^"]*?)\]\)', line):
                    check_label(match.group(1), match.group(2), "([", "])")
                    
                # 4. Circle (( ... ))
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*\(\(([^"]*?)\)\)', line):
                    check_label(match.group(1), match.group(2), "((", "))")
                    
                # 5. Standard bracket [ ... ]
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*(?<!\()\[([^"\(\]]*?.*?)\](?!\))', line):
                    raw_match = match.group(0)
                    if "[[" in raw_match or "]]" in raw_match:
                        continue
                    check_label(match.group(1), match.group(2), "[", "]")
                    
                # 6. Standard paren ( ... )
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*(?<!\[)\(([^"\[\)]*?.*?)\)(?!\])', line):
                    raw_match = match.group(0)
                    if "((" in raw_match or "))" in raw_match:
                        continue
                    check_label(match.group(1), match.group(2), "(", ")")
                    
                # 7. Braces { ... }
                for match in re.finditer(r'\b([a-zA-Z0-9_-]+)\s*\{([^"]*?)\}', line):
                    check_label(match.group(1), match.group(2), "{", "}")
                        
                # Check for invalid flowchart arrow ->
                invalid_arrow_match = re.search(r'(?<![-.])-(?![-.])>(?!>)', line)
                if invalid_arrow_match:
                    raise ValueError(
                        f"Line {idx}: Invalid arrow syntax '->' detected. "
                        f"In Mermaid flowcharts, use '-->' (solid), '-.->' (dotted), or '==>' (thick) instead."
                    )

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
