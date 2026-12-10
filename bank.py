"""bank.py - the "More Practice Questions" list for the whole chapter.

Two groups:
    equation     Exact and non-exact differential equations (typed as text)
    application  Growth/decay, LR, RC, LRC and heat conduction (stored as values;
                 the question wording is generated from the values)

Each entry has an id, a category, a level (easy/medium/hard) and either an
"equation" text or a "values" dictionary.  The solving steps are produced by
custom.py / problems.py exactly like for an uploaded question.
"""
from problems import GENERATORS, TOPICS

EQUATIONS = [
    # --- exact ---
    ("easy", "exact", "(2xy) dx + (x^2) dy = 0"),
    ("easy", "exact", "(2x + y) dx + (x + 2y) dy = 0"),
    ("easy", "exact", "(y^2 + 2x) dx + (2xy + 3) dy = 0"),
    ("easy", "exact", "(3x^2 y + 2) dx + (x^3 + 4y) dy = 0"),
    ("medium", "exact", "(2xy + 3) dx + (x^2 - 1) dy = 0"),
    ("medium", "exact", "(3x^2 + 4xy) dx + (2x^2 + 2y) dy = 0"),
    ("medium", "exact", "(e^y) dx + (x e^y + 2y) dy = 0"),
    ("medium", "exact", "(cos(x) + y) dx + (x + sin(y)) dy = 0"),
    ("hard", "exact", "(y/x + 6x) dx + (ln(x) - 2) dy = 0"),
    ("hard", "exact", "(sin(y) + y cos(x)) dx + (x cos(y) + sin(x)) dy = 0"),
    # --- non-exact ---
    ("easy", "non-exact", "y dx - x dy = 0"),
    ("easy", "non-exact", "(x^2 + y^2) dx + (x y) dy = 0"),
    ("easy", "non-exact", "dy/dx = (x + y)/x"),
    ("medium", "non-exact", "(x^2 + y^2) dx - (2xy) dy = 0"),
    ("medium", "non-exact", "(2y^2 + 3x) dx + (2xy) dy = 0"),
    ("medium", "non-exact", "(x y - 1) dx + (x^2 - x y) dy = 0"),
    ("medium", "non-exact", "(x^2 + y^2 + x) dx + (x y) dy = 0"),
    ("hard", "non-exact", "(3xy + y^2) dx + (x^2 + xy) dy = 0"),
    ("hard", "non-exact", "(y) dx + (x^2 y - x) dy = 0"),
    ("hard", "non-exact", "(x^2 + y^2 + 1) dx - (2xy) dy = 0"),
]

APPLICATIONS = [
    ("easy", "growth_decay", {"N0": 100, "N1": 200, "t1": 3, "t2": 6}),
    ("medium", "growth_decay", {"N0": 500, "N1": 300, "t1": 4, "t2": 10}),
    ("hard", "growth_decay", {"N0": 1000, "N1": 3000, "t1": 5, "t2": 12}),
    ("easy", "LR", {"V": 20, "R": 10, "L": 2, "t": 0.5}),
    ("medium", "LR", {"V": 12, "R": 4, "L": 0.5, "t": 0.2}),
    ("hard", "LR", {"V": 100, "R": 20, "L": 4, "t": 1}),
    ("easy", "RC", {"V": 10, "R": 1000, "C": 100, "t": 0.1}),
    ("medium", "RC", {"V": 12, "R": 5000, "C": 20, "t": 0.5}),
    ("hard", "RC", {"V": 50, "R": 10000, "C": 10, "t": 1}),
    ("easy", "LRC", {"L": 1, "R": 3, "C": 0.5, "q0": 5, "t": 1}),
    ("medium", "LRC", {"L": 1, "R": 2, "C": 1, "q0": 10, "t": 0.5}),
    ("hard", "LRC", {"L": 1, "R": 2, "C": 0.2, "q0": 2, "t": 1}),
    ("easy", "heat", {"L": 0.5, "T1": 100, "T2": 20, "x": 0.25, "k": 50}),
    ("medium", "heat", {"L": 1, "T1": 300, "T2": 30, "x": 0.75, "k": 15}),
    ("hard", "heat", {"L": 0.2, "T1": 200, "T2": 50, "x": 0.05, "k": 0.8}),
]


def _build_items():
    """Make the full list once, with a stable id for every entry."""
    items = []
    for number, (level, kind, text) in enumerate(EQUATIONS, 1):
        items.append({"id": f"eq{number}", "category": "equation", "topic": kind,
                      "topic_name": "Exact" if kind == "exact" else "Non-Exact",
                      "level": level, "text": text, "equation": text})
    for number, (level, topic, values) in enumerate(APPLICATIONS, 1):
        text, _steps = GENERATORS[topic](values)
        items.append({"id": f"app{number}", "category": "application", "topic": topic,
                      "topic_name": TOPICS[topic], "level": level, "text": text,
                      "values": values})
    return items


ITEMS = _build_items()
BY_ID = {item["id"]: item for item in ITEMS}


def public_list():
    """What the website needs to show the list (no solution details)."""
    return [{"id": i["id"], "category": i["category"], "topic": i["topic"],
             "topic_name": i["topic_name"], "level": i["level"], "text": i["text"]}
            for i in ITEMS]
