---
name: quiz
description: Quiz Kartik with 5 questions on a module, one at a time, then set one small change for him to code himself. Use when Kartik types /quiz <module>.
argument-hint: <module-name>
disable-model-invocation: true
---

# Quiz: $ARGUMENTS

1. Read the module's code, tests and `notes/modules/$ARGUMENTS.md`.
2. Ask **5 questions, one at a time**. Wait for each answer before asking the next. Mix:
   - one "what does this function return, with what shape/units?"
   - one "trace this on a concrete input" (e.g. a clock-change day, a negative price);
   - one "why is this line/decision needed? what breaks without it?"
   - one "which test catches which bug?"
   - one interview-style question linking the module to the research question or a ground rule.
   Do not give hints inside the question. Do not reveal the answer before he replies.
3. Grade each answer **pass** or **miss**, with one or two sentences on what a full answer covers.
4. After 5 questions:
   - **2 or more misses** → "Back to Study": list the exact functions/lines to reread.
   - **0–1 misses** → passed. Set **one small change** for Kartik to code himself (for example a
     new edge-case test, a clearer error message, a small validation). Describe the goal, not the
     code. When he says it is done, review it and say whether it is correct.
5. Record the result: tell Kartik the score line to paste into the pull request template and ask
   him to update the module's row in `docs/GUIDEBOOK.md` §10 (you may update it if he asks).
