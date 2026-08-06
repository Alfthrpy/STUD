# STUD Flow Prompt Catalog Summary

This document outlines a three-crew system for decomposing courses into atomic concepts and generating pedagogically sound slide decks.

## System Architecture

The workflow consists of three sequential crews:

1. **Decomposition Crew** — Extracts and validates foundational concepts
2. **Slide Framing Crew** — Plans structure and audits pedagogy
3. **Slide Content Crew** — Generates slide content and glossaries

---

## Decomposition Crew Overview

This crew applies First Principles thinking to break down courses into irreducible atomic units.

### Key Agents

**decomposition_concept_agent** deconstructs courses through five phases: identifying inherited assumptions, isolating verifiable truths, reconstructing knowledge maps from foundational principles, mapping assumptions against truths, and locating underemphasized high-leverage concepts.

**contextual_routing_agent** builds non-hierarchical dependency graphs, validating atomicity and articulating three dimensions for each concept: motivation ("WHY"), real-world applications ("OPPORTUNITIES"), and common failure modes ("DISASTERS").

**ir_verification_agent** retrieves textbook evidence using focused queries to ground concepts in academic literature, employing adaptive retrieval strategies based on concept importance.

**verification_content_agent** serves as the "false simplicity detector," ensuring atomic decomposition doesn't sacrifice accuracy, with particular attention to whether concepts would meaningfully impact the field if removed.

### Primary Tasks

The crew executes five structured tasks:

- **analyze_course_assumptions**: Identifies conventional teaching assumptions and extracts irreducible truths
- **extract_atomic_concepts**: Reconstructs concept maps from foundational truths, applying Pareto prioritization
- **validate_concept_graph**: Checks atomicity, maps soft dependencies, and articulates contextual dimensions
- **retrieve_decomposition_evidence**: Gathers textbook support for validated concepts
- **verify_content_accuracy**: Applies five verification passes before outputting the final concept tree

---

## Slide Framing Crew Overview

This crew designs pedagogically compliant slide structures before content generation.

### Key Agents

**generator_agent** applies Pareto and First Principles thinking to design slide decks in two passes: structuring (identifying vital information) and content generation (writing self-contained slides).

**verification_pedagogy_agent** audits structures against four dimensions: cognitive load (max 4 points per section, ≤10 total slides), dual coding (visual elements paired with text), Pareto focus (content traces to core truth), and self-containedness (no undeclared prerequisite knowledge).

### Primary Tasks

- **frame_slide_outline**: Creates structural blueprints with mandatory sections (why, core, visual_hook, disasters, opportunities)
- **audit_pedagogy_compliance**: Scores outlines across four dimensions; revises if any dimension scores below 0.8

---

## Slide Content Crew Overview

This crew generates polished, learner-ready slide content and supporting materials.

### Key Agents

**slide_content_generator** transforms approved outlines into complete slides with titles, body bullets, First Principles explanations, visual descriptions, and concrete examples.

**slide_evidence_retriever** queries reference textbooks to ground concept definitions, examples, and failure modes before structured generation begins.

### Primary Tasks

- **retrieve_concept_evidence**: Queries textbooks for definition, application, and failure mode grounding
- **generate_slide_content**: Produces complete slide JSON with mandatory Dual Coding visual descriptions for every slide
- **extract_concept_glossary**: Identifies supporting terms appearing in slides and defines them (max 10 per concept)
- **generate_course_intro**: Creates a 4-slide gateway deck orienting learners to the course structure and entry points

---

## Key Design Principles

**First Principles Thinking**: Every concept must trace to irreducible truths, not convention. As one agent's backstory notes, "you do not accept conventional syllabi as ground truth."

**Pareto Focus**: The vital 20% that delivers 80% of understanding receives priority over comprehensive coverage.

**Cognitive Load Theory**: Structures strictly limit information density—"no section contains more than 4 key points; total slide count for one concept does not exceed 10."

**Dual Coding Theory**: "Every slide has both text AND a visual description" to activate multiple cognitive channels simultaneously.

**Self-Containedness**: Slides assume only knowledge declared in dependency lists, ensuring learners can engage with any concept without external resources.

---

## Language Compliance

A recurring critical instruction mandates: "You MUST write ALL output text in {course_language}." Technical terms may remain in English, but core narratives, explanations, and structures must match the course's designated language throughout all outputs.
