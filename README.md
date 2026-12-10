# DE Solver

A step-by-step differential equations tutor. The **server solves every question**; the student
enters each step, is marked, and can take hints.

## Folder layout
    de_solver/
      app.py            Flask routes, sessions, scoring rules (MARKS_PER_STEP, HINT_COST)
      problems.py       solution steps for the 5 application topics (growth/decay, LR, RC, LRC, heat)
      custom.py         builds steps for equations (exact / non-exact) and confirmed word problems
      extract.py        reads the numbers out of a word problem written in English
      bank.py           the "More Practice Questions" list (20 equations + 15 applications)
      checker.py        decides if a typed answer is right (by meaning, not by text)
      safe_math.py      safe maths reader for typed answers (no eval)
      scanner.py        OCR for question photos
      test_app.py       automated tests
      templates/index.html   the single web page (all screens)
      static/script.js       browser code (navigation, upload flow, solving session)

## 1. Install
1. Install Python 3.10+ (on Windows tick "Add Python to PATH").
2. Install Tesseract OCR separately (pip does NOT install it) - only needed for photo upload:
   - Windows: installer from https://github.com/UB-Mannheim/tesseract/wiki
   - macOS: `brew install tesseract`  /  Ubuntu: `sudo apt install tesseract-ocr`
   If it is not found, set the TESSERACT_CMD environment variable to the full path.

## 2. Run
Windows (PowerShell):

    python -m venv venv
    venv\Scripts\python -m pip install -r requirements.txt
    venv\Scripts\python app.py

macOS / Linux: same with `python3` and `venv/bin/python`.

Open http://127.0.0.1:5000 (do not double-click the HTML file).
Run tests: `venv\Scripts\python test_app.py`

## 3. How to use the website
- **Home** - two big options: *Upload your question* or *Solve a practice question*.
- **Upload Your Question**
  1. Choose *Differential equation* (exact / non-exact) or *Application (word problem)*.
  2. Type it, or upload a photo. For a photo the extracted text is shown in an editable box;
     fix mistakes and press Confirm.
  3. Word problems: the numbers found are shown in a form to confirm or fill in. Equations start directly.
  4. The solving session begins.
- **More Practice Questions** - filter by chapter part, topic and level, then press Solve.
  Random application questions are available too.
- **Solving session** - for every step: a "how to type your answer" line, an answer box (or buttons
  for Exact / Non-Exact and damping type), an optional hint, instant feedback, then Next.
  The end screen shows the score and a result for each step.

### Equation flow
M -> N -> ∂M/∂y -> ∂N/∂x -> **Exact / Non-Exact buttons** ->
if non-exact: integrating factor -> new M -> new N -> **general solution F(x, y) = C**
(an exact equation goes straight to the general solution).

### Marking rules
- Every step = **1 mark**. A hint costs **1 mark**, so a step answered after using its hint scores 0.
  The score never goes below 0.
- A wrong answer says "Wrong" (3 tries per step); then the correct solution is shown with 0 marks.
- An answer that cannot be read does not use up a try.
- Numbers may differ by 1%. Answers may be typed in many styles: `x^2`, `x**2`, `x²`, `2xy`, `2*x*y`,
  `e^(-5t)`, `exp(-5t)`, `ln x`, `Non-exact` / `not exact` ...
- Steps that the server cannot verify (very rare: no integrating factor found) carry no marks.

## 4. How the code works (for explaining it)
1. `index.html` holds every screen; `script.js` shows one at a time (`showView`).
2. The student's question goes to `/start_solution`. `custom.py` solves the equation with SymPy
   (partial derivatives, exactness test, integrating factor search, integration) and writes the
   solution as a list of **steps**. Each step stores the question, the correct answer, a hint, an
   explanation, the "how to type" text and the checker kind.
3. The server keeps the steps in memory (a *session*) and sends the browser **only the current
   step's question** - never the answer.
4. `/check_step` runs `checker.check_answer`. Typed answers go through `safe_math.parse`, which turns
   text into a SymPy expression without `eval`. Formulas are compared by evaluating both at many
   points, so differently written but equal answers are accepted.
5. Scores are computed only on the server (`status()` in `app.py`); change `MARKS_PER_STEP` and
   `HINT_COST` at the top of that file to change the rules.
6. Word problems: `extract.py` finds the numbers with regular expressions; the student confirms them
   in a form, so every question can be marked even if the wording was not understood.

## 5. API
All errors look like `{"message": "..."}` with status 400, 404, 409, 413, 422 or 503.

| Endpoint | Request | Main response fields |
|---|---|---|
| GET /bank | - | items (id, category, topic, level, text) |
| POST /scan_question | form-data `image`, `kind` (`equation`/`application`) | question, message |
| POST /parse_question | `{question, topic}` | topic, fields (name, label, unit, value), or needs_topic |
| POST /start_solution | `{solver_type: "equation"\|"application", question, topic, values}` or `{bank_id}` | session_id, question, step, status |
| POST /check_step | `{session_id, step_index, answer}` | correct, message, explanation, hint_available, status |
| POST /get_hint | `{session_id, step_index}` | hint, cost, status |
| POST /next_step | `{session_id, step_index}` | finished, step or (message, summary), status |

"status" = score, max_score, correct_count, hints_used, current_step, total_steps, progress.
`step` = title, question, kind, format (how to type), options (buttons), verifiable. `step_index` starts at 0.

## 6. Limits
- Progress is kept in memory; restarting the server clears it.
- OCR is unreliable for handwriting. Always check the extracted text.
- Word-problem reading is rule-based, not AI; unusual wording leaves boxes empty for you to fill.
- Equations whose integrating factor SymPy cannot find have unmarked final steps.
- Local college project; use a production server before putting it online.
