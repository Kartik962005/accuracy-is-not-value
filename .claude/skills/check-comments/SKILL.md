---
name: check-comments
description: Grade Kartik's own "# KG:" comments in a file as correct, vague, wrong or missing, without rewriting them. Use when Kartik types /check-comments <file>.
argument-hint: <path/to/file.py>
disable-model-invocation: true
---

# Check KG comments in: $ARGUMENTS

1. Read the file and its study note in `notes/modules/`.
2. For every function, and every non-obvious block (loops over time, joins, time-zone handling,
   indexing, maths, solver calls, anything touching the cutoff or price publishing), find the
   `# KG:` comment that explains it.
3. Output a table with one row per function/block:

   | Line | Function / block | Verdict | Why |
   |------|------------------|---------|-----|

   Verdicts:
   - **correct** — accurate and specific enough that a reviewer would learn something.
   - **vague** — true but says nothing an interviewer could test ("loops over data").
   - **wrong** — misdescribes what the code does. Explain what it actually does.
   - **missing** — no `# KG:` comment where one is needed.
4. **Never write or rewrite a `# KG:` comment, and never edit the file.** For vague or wrong
   ones, ask a guiding question instead ("What would happen on a 92-quarter-hour day here?").
5. End with: total counts per verdict, and either "Clean — ready for /quiz" (no wrong or missing,
   at most 2 vague) or "Fix these first".
