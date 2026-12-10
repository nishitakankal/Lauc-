"""app.py - the Flask web server.  Run with:  python app.py

How a solving session works (all maths happens here, never in the browser):
    1. The browser asks /start_solution for a question.  We build the list of
       steps (custom.py / problems.py) and keep it in memory under a session id.
    2. For each step the browser shows only the step's question (never its
       answer).  The student answers -> /check_step verifies it (checker.py).
    3. A wrong answer says "wrong" and offers a hint.  Taking the hint
       (/get_hint) costs the mark for that step.
    4. /next_step moves on; after the last step it returns the final score and
       a per-step summary.

Scoring (one place to change the rules):
    MARKS_PER_STEP  marks for a correct step
    HINT_COST       marks lost when the hint of a step is used
    So with 1 and 1, a step answered correctly WITHOUT a hint scores 1, and a
    step where the hint was used scores 0 (the score never goes below 0).
"""
import threading
import uuid
from collections import OrderedDict

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import bank
import custom
import extract
import scanner
from checker import check_answer
from problems import GENERATORS, TOPICS
from safe_math import MathError

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024   # 8 MB uploads

# ---- scoring rules ----
MARKS_PER_STEP = 1
HINT_COST = 1
MAX_ATTEMPTS = 3          # after this many wrong tries the answer is shown
MAX_SESSIONS = 500        # oldest sessions are forgotten beyond this number

SESSIONS = OrderedDict()  # session_id -> progress (lost when the server restarts)
LOCK = threading.RLock()  # one request at a time may change a session


class ApiError(Exception):
    """An error with a message and an HTTP status that is sent to the browser."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- helpers

def json_body():
    """The JSON object sent by the browser."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send the request as a JSON object.")
    return data


def text_field(data, name, label, limit):
    """A required, non-empty text field of limited length."""
    value = data.get(name, "")
    if not isinstance(value, str) or not value.strip():
        raise ApiError(f"Please enter {label}.")
    if len(value) > limit:
        raise ApiError(f"The text for {label} is too long.")
    return value.strip()


def get_session(data):
    """Find the session and make sure the browser is on the same step as the server."""
    session_id = data.get("session_id")
    session = SESSIONS.get(session_id) if isinstance(session_id, str) else None
    if session is None:
        raise ApiError("Session not found. Please start the solution again.", 404)
    if data.get("step_index") != session["current"]:
        raise ApiError("The page is out of sync. Please start the solution again.", 409)
    if session["finished"]:
        raise ApiError("This question is already finished.", 409)
    return session


def public_step(session):
    """Only send what the student may see - never the answer."""
    current = session["steps"][session["current"]]
    return {"title": current["title"], "question": current["question"],
            "kind": current["kind"], "format": current["format"],
            "options": [{"value": v, "label": l} for v, l in current["options"]],
            "verifiable": current["kind"] != "unverified"}


def status(session):
    """Score and progress.  The server is the only scorekeeper.

    results[i] is None (not done yet), "full" (correct, no hint), "hint"
    (correct but the hint was used), "missed" (answer revealed) or "unverified".
    """
    steps, results = session["steps"], session["results"]
    marked = sum(s["kind"] != "unverified" for s in steps)
    return {
        "score": MARKS_PER_STEP * results.count("full"),
        "max_score": MARKS_PER_STEP * marked,
        "correct_count": results.count("full") + results.count("hint"),
        "hints_used": len(session["hinted"]),
        "current_step": session["current"],
        "total_steps": len(steps),
        "progress": round(100 * (session["current"] + session["done"]) / len(steps)),
    }


def new_session(steps):
    """Store a fresh session and return its id."""
    session_id = uuid.uuid4().hex
    session = {"steps": steps, "current": 0, "results": [None] * len(steps),
               "hinted": set(), "attempts": 0, "done": False, "finished": False}
    with LOCK:
        SESSIONS[session_id] = session
        while len(SESSIONS) > MAX_SESSIONS:
            SESSIONS.popitem(last=False)
    return session_id, session


# ------------------------------------------------------------------ pages

@app.get("/")
def home():
    return send_from_directory(app.root_path + "/templates", "index.html")


@app.get("/script.js")
def script():
    return send_from_directory(app.root_path + "/static", "script.js")


# -------------------------------------------------------------------- API

@app.get("/bank")
def practice_bank():
    """The list for the 'More Practice Questions' page."""
    return jsonify(items=bank.public_list(), topics=TOPICS)


@app.post("/parse_question")
def parse_question():
    """Read the numbers out of an application question so the student can confirm them."""
    data = json_body()
    text = text_field(data, "question", "the question", 1000)
    topic = data.get("topic") or "auto"
    if topic == "auto":
        topic = custom.identify_topic(text)
        if topic is None:
            return jsonify(needs_topic=True, topics=TOPICS,
                           message="We couldn't identify the topic automatically. "
                                   "Please choose it from the list.")
    if topic not in TOPICS:
        raise ApiError("Please select a valid application topic.")
    values = extract.extract_values(topic, text)
    return jsonify(topic=topic, topic_name=TOPICS[topic],
                   fields=extract.field_list(topic, values),
                   all_found=all(v is not None for v in values.values()))


@app.post("/start_solution")
def start_solution():
    """Build the steps for a question and open a session.

    The request has one of these shapes:
        {solver_type: "equation", question: "..."}                  typed / scanned equation
        {solver_type: "application", topic, question, values}       confirmed word problem
        {solver_type: "application", topic}                         random practice question
        {bank_id: "eq3"}                                            a question from the bank
    """
    data = json_body()
    question = data.get("question", "")
    if not isinstance(question, str) or len(question) > 1000:
        raise ApiError("The question must be text of at most 1000 characters.")
    question, topic = question.strip(), ""

    if data.get("bank_id"):                                   # question from the practice list
        item = bank.BY_ID.get(data["bank_id"])
        if item is None:
            raise ApiError("That practice question no longer exists.", 404)
        if item["category"] == "equation":
            steps, question = custom.equation_steps(item["equation"]), item["equation"]
        else:
            topic = item["topic"]
            question, steps = custom.build_application(topic, item["values"])
    elif data.get("solver_type") == "equation":
        if not question:
            raise ApiError("Please enter or scan your equation.")
        steps = custom.equation_steps(question)
    elif data.get("solver_type") == "application":
        topic = data.get("topic")
        if topic not in TOPICS:
            raise ApiError("Please select a valid application topic.")
        if isinstance(data.get("values"), dict):             # numbers confirmed by the student
            generated, steps = custom.build_application(topic, data["values"])
            question = question or generated
        elif not question:                                   # nothing given: random practice
            question, steps = GENERATORS[topic]()
        else:
            raise ApiError("Please confirm the values of your question first.")
    else:
        raise ApiError("Invalid solver type.")

    session_id, session = new_session(steps)
    return jsonify(session_id=session_id, question=question, topic=topic,
                   topic_name=TOPICS.get(topic, ""),
                   steps=[{"title": s["title"]} for s in steps],
                   step=public_step(session), **status(session))


@app.post("/check_step")
def check_step():
    """Check the student's answer for the current step."""
    data = json_body()
    with LOCK:
        session = get_session(data)
        answer = text_field(data, "answer", "an answer", 300)
        index = session["current"]
        current = session["steps"][index]
        if session["done"]:
            raise ApiError("This step is complete. Click Next Step.", 409)

        if current["kind"] == "unverified":          # cannot be checked: no marks
            session["done"], session["results"][index] = True, "unverified"
            return jsonify(verified=False, correct=False, can_continue=True,
                           message="Recorded, but NOT verified. No marks given.",
                           explanation=current["explanation"], **status(session))

        # An unreadable answer raises MathError and does not use up an attempt.
        correct = check_answer(current, answer)
        explanation = ""
        if correct:
            # the hint costs the mark of this step: correct + hint = 0 marks
            session["results"][index] = "hint" if index in session["hinted"] else "full"
            session["done"] = True
            message, explanation = "Correct!", current["explanation"]
            if index in session["hinted"]:
                message = "Correct! (You used the hint, so this step scores 0.)"
        else:
            session["attempts"] += 1
            if session["attempts"] >= MAX_ATTEMPTS:
                session["done"], session["results"][index] = True, "missed"
                message = "Wrong. Here is the solution (no marks for this step)."
                explanation = current["explanation"]
            else:
                left = MAX_ATTEMPTS - session["attempts"]
                message = f"Wrong answer. Attempts left: {left}."
        return jsonify(verified=True, correct=correct, can_continue=session["done"],
                       message=message, explanation=explanation,
                       hint_available=not session["done"], **status(session))


@app.post("/get_hint")
def get_hint():
    """Give the hint for the current step.  It costs this step's mark (once)."""
    data = json_body()
    with LOCK:
        session = get_session(data)
        index = session["current"]
        current = session["steps"][index]
        # Free if the step is already finished or carries no marks anyway.
        if not session["done"] and current["kind"] != "unverified":
            session["hinted"].add(index)
        return jsonify(hint=current["hint"], cost=HINT_COST, **status(session))


@app.post("/next_step")
def next_step():
    """Move to the next step, or finish and return the summary."""
    data = json_body()
    with LOCK:
        session = get_session(data)
        if not session["done"]:
            raise ApiError("Complete the current step first.", 409)
        if session["current"] + 1 >= len(session["steps"]):
            session["finished"] = True
            result = status(session)
            summary = [{"title": s["title"], "result": r}
                       for s, r in zip(session["steps"], session["results"])]
            if result["max_score"]:
                message = f"You scored {result['score']} out of {result['max_score']}."
            else:
                message = "Practice completed. Nothing could be auto-checked."
            return jsonify(finished=True, message=message, summary=summary, **result)
        session["current"] += 1
        session["done"], session["attempts"] = False, 0
        return jsonify(finished=False, step=public_step(session), **status(session))


@app.post("/scan_question")
def scan_question():
    """OCR an uploaded image.  The browser shows the text so the student can edit it."""
    file = request.files.get("image")
    if file is None or not file.filename:
        raise ApiError("Please upload a question image first.")
    kind = "equation" if request.form.get("kind") == "equation" else "application"
    return jsonify(question=scanner.read_text(file, kind),
                   message="Check the text below and correct anything that is wrong.")


# ------------------------------------------------ errors (always JSON with a 'message')

@app.errorhandler(ApiError)
@app.errorhandler(scanner.ScanError)
def handle_api_error(error):
    return jsonify(message=str(error)), error.status


@app.errorhandler(MathError)
def handle_math_error(error):
    return jsonify(message=str(error)), 400


@app.errorhandler(Exception)
def handle_other(error):
    if isinstance(error, HTTPException):
        message = "The image is larger than 8 MB." if error.code == 413 else error.description
        return jsonify(message=message), error.code
    app.logger.exception("Unexpected error")
    return jsonify(message="Something went wrong on the server. Try a simpler input."), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
