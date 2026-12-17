---
name: explain
description: Explain a function, line or concept in this project in plain language with a small worked example. Use when Kartik types /explain <function or question>.
argument-hint: <function, file:line, or concept>
disable-model-invocation: true
---

# Explain: $ARGUMENTS

1. Find the code or concept (search `src/`, `tests/`, `docs/SPEC.md`, `notes/modules/`).
2. Explain in this order, briefly:
   - **What it does** in one or two plain sentences.
   - **Why it exists** — which bug, rule or spec line it serves.
   - **Walkthrough** — line by line for code; step by step for maths.
   - **Tiny worked example** — real numbers (e.g. 4 quarter-hours, a 1 MW / 4 MWh battery).
   - **What breaks without it** — the failure you would see.
   - **Interview phrasing** — how Kartik could say it in 2–3 sentences.
3. Do not edit any files and do not write `# KG:` comments for him.
