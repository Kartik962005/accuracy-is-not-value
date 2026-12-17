---
name: build-module
description: Plan and build one module of the project from docs/SPEC.md, with tests and a study note, on its own branch. Use when Kartik types /build-module <name>.
argument-hint: <module-name>
disable-model-invocation: true
---

# Build module: $ARGUMENTS

Follow these steps exactly.

## 1. Plan (read-only)
1. Read `CLAUDE.md`, the relevant sections of `docs/SPEC.md`, `docs/GUIDEBOOK.md` §10 (module
   register) and any modules this one depends on.
2. Present a plan containing:
   - the files to create or change, and the functions in each (name, inputs, outputs, units);
   - the tests, and for each test the bug it would catch;
   - the edge cases (clock-change days, missing data, negative prices, time zones);
   - estimated lines added. If over ~300, propose a split into smaller modules.
   - any ground rule this module touches (cutoff, no-price publishing, sealing).
3. Ask about anything in the spec that is ambiguous. Wait for Kartik to approve the plan.

## 2. Build
1. Create branch `module/$ARGUMENTS` from up-to-date main.
2. Write the code with docstrings but **no inline comments** (those are Kartik's `# KG:` comments).
3. Write the tests. Run `pytest` and `ruff check` until both pass. Never weaken a test to pass.
4. Write `notes/modules/$ARGUMENTS.md`: purpose; inputs/outputs; step-by-step walkthrough; key
   decisions and why; the maths with a small worked example; edge cases; test → bug table;
   a "try it yourself" snippet that runs the module on one real day and prints each step.
5. Update `docs/GUIDEBOOK.md` (§3 status, §8 tools if new deps, §10 module register with
   status "built – awaiting study", §12 change log).
6. Commit on the branch. Do not push.

## 3. Hand over
Tell Kartik, briefly:
- what was built and where the study note is;
- the 3–5 parts most worth studying carefully;
- the next steps: study and add `# KG:` comments → `/check-comments <file>` → `/quiz $ARGUMENTS`.
