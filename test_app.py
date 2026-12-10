"""Automated tests.  Run with:  python test_app.py

They play the part of a student: start a question, answer every step through
the real web routes, and check the marks the server gives.
"""
import io
import unittest

from sympy import exp, symbols

import bank
import extract
from app import app, SESSIONS
from safe_math import MathError, parse, same_function


def correct_answer(step):
    """The text a perfect student would type for this step."""
    kind, answer = step["kind"], step["answer"]
    if kind in ("number", "expression"):
        return str(answer).replace("log(", "ln(").replace("I", "i")
    if kind == "choice":
        return answer[0]
    if kind == "roots":
        return ", ".join(str(r).replace("I", "i") for r in answer)
    if kind == "integrating_factor":
        return step["explanation"].split("μ = ")[-1]
    return step["explanation"]            # implicit: "F = C"


class Tests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def post(self, url, body):
        response = self.client.post(url, json=body)
        return response.status_code, response.get_json()

    def solve(self, body):
        """Answer every step correctly and return the final response."""
        code, data = self.post("/start_solution", body)
        self.assertEqual(code, 200, data)
        steps = SESSIONS[data["session_id"]]["steps"]
        self.assertTrue(all(s["kind"] != "unverified" for s in steps), data["question"])
        for index, step in enumerate(steps):
            ids = {"session_id": data["session_id"], "step_index": index}
            code, result = self.post("/check_step", {**ids, "answer": correct_answer(step)})
            self.assertTrue(result.get("correct"), (data["question"], step, result))
            code, last = self.post("/next_step", ids)
        self.assertTrue(last["finished"])
        self.assertEqual(last["score"], last["max_score"])
        self.assertEqual(last["max_score"], len(steps))          # 1 mark per step
        return last

    # ---- every kind of question ----
    def test_all_topics_random(self):
        for topic in ("growth_decay", "LR", "RC", "LRC", "heat"):
            for _ in range(20):
                self.solve({"solver_type": "application", "topic": topic})

    def test_every_bank_question(self):
        for item in bank.ITEMS:
            self.solve({"bank_id": item["id"]})

    def test_bank_has_both_parts(self):
        categories = {i["category"] for i in self.client.get("/bank").get_json()["items"]}
        self.assertEqual(categories, {"equation", "application"})

    def test_typed_equations(self):
        for text in ("(2xy + 3) dx + (x^2 - 1) dy = 0", "y dx - x dy = 0",
                     "dy/dx = (x + y)/x", "(x^2+y^2+x) dx + xy dy = 0"):
            self.solve({"solver_type": "equation", "question": text})

    def test_exact_equation_skips_integrating_factor(self):
        _, exact = self.post("/start_solution", {"solver_type": "equation", "question": "(2xy) dx + (x^2) dy = 0"})
        _, non_exact = self.post("/start_solution", {"solver_type": "equation", "question": "y dx - x dy = 0"})
        self.assertEqual(exact["total_steps"], 6)
        self.assertEqual(non_exact["total_steps"], 9)
        self.assertEqual([o["value"] for o in
                          exact["step"]["options"]], [])             # step 1 is typed
        steps = SESSIONS[non_exact["session_id"]]["steps"]
        self.assertEqual([o[0] for o in steps[4]["options"]], ["exact", "nonexact"])

    # ---- word problems ----
    def test_parse_and_solve_word_problem(self):
        text = ("A series RC circuit has R = 2 kΩ, C = 50 µF and a 10 V source. "
                "Find the charge after 0.5 seconds.")
        code, parsed = self.post("/parse_question", {"question": text})
        self.assertEqual(code, 200)
        self.assertEqual(parsed["topic"], "RC")
        values = {f["name"]: f["value"] for f in parsed["fields"]}
        self.assertEqual(values, {"V": 10, "R": 2000, "C": 50, "t": 0.5})
        self.solve({"solver_type": "application", "topic": "RC", "question": text, "values": values})

    def test_every_extractable_wording(self):
        cases = {
            "growth_decay": "A population is 100 initially and 200 after 3 hours. Find it after 6 hours.",
            "LR": "An LR circuit has inductance 2 H, resistance of 10 ohms and a 20 V battery. Find i after 0.5 s.",
            "LRC": "A series LRC circuit has L = 1 H, R = 3 ohm and C = 0.5 F, no source. Charge 5 C at t = 0. Find q at t = 1 s.",
            "heat": "A plane wall of thickness 0.5 m has T = 100 °C at x = 0 and 20 °C at x = 0.5 m. "
                    "Thermal conductivity is 50 W/mK. Find T at x = 0.25 m.",
        }
        for topic, text in cases.items():
            values = extract.extract_values(topic, text)
            self.assertNotIn(None, values.values(), (topic, values))
            self.solve({"solver_type": "application", "topic": topic, "question": text, "values": values})

    def test_unknown_topic_asks_user(self):
        _, data = self.post("/parse_question", {"question": "Solve this nice problem please"})
        self.assertTrue(data["needs_topic"])

    # ---- marks, hints, wrong answers ----
    def test_hint_costs_the_step_mark(self):
        _, data = self.post("/start_solution", {"bank_id": "app4"})   # LR sample, 4 steps
        ids = {"session_id": data["session_id"], "step_index": 0}
        _, hint = self.post("/get_hint", ids)
        self.assertIn("hint", hint)
        self.assertEqual(self.post("/get_hint", ids)[1]["hints_used"], 1)   # counted once
        _, wrong = self.post("/check_step", {**ids, "answer": "99"})
        self.assertFalse(wrong["correct"])
        self.assertIn("Wrong", wrong["message"])
        self.assertTrue(wrong["hint_available"])
        self.assertEqual(self.post("/next_step", ids)[0], 409)
        _, right = self.post("/check_step", {**ids, "answer": "2 A"})
        self.assertTrue(right["correct"])
        self.assertEqual(right["score"], 0)                           # correct but hinted: 0
        self.assertEqual(right["correct_count"], 1)
        self.assertEqual(self.post("/check_step", {**ids, "answer": "2"})[0], 409)

    def test_full_mark_without_hint_and_reveal_after_three_wrong(self):
        _, data = self.post("/start_solution", {"bank_id": "app4"})
        ids = {"session_id": data["session_id"], "step_index": 0}
        _, right = self.post("/check_step", {**ids, "answer": "2"})
        self.assertEqual(right["score"], 1)
        self.post("/next_step", ids)
        ids["step_index"] = 1
        for _ in range(3):
            _, wrong = self.post("/check_step", {**ids, "answer": "123"})
        self.assertTrue(wrong["can_continue"])
        self.assertEqual(wrong["score"], 1)                           # no mark for the missed step

    def test_unreadable_answer_does_not_use_an_attempt(self):
        _, data = self.post("/start_solution", {"bank_id": "app4"})
        ids = {"session_id": data["session_id"], "step_index": 0}
        self.assertEqual(self.post("/check_step", {**ids, "answer": "(((("})[0], 400)
        _, right = self.post("/check_step", {**ids, "answer": "2"})
        self.assertTrue(right["correct"])

    def test_steps_carry_format_text_and_hide_answers(self):
        _, data = self.post("/start_solution", {"bank_id": "eq1"})
        self.assertTrue(data["step"]["format"])
        self.assertNotIn("answer", data["step"])
        self.assertNotIn("hint", data["step"])

    # ---- reading answers typed in different styles ----
    def test_answer_styles(self):
        t = symbols("t")
        right = 500 * (1 - exp(-100 * t))
        for style in ("500(1-e^(-100t))", "500*(1-exp(-100*t))", "500 - 500e^(-t/0.01)",
                      "500 (1 − e^(−100 t))"):
            self.assertTrue(same_function(parse(style), right), style)
        for wrong in ("500", "500(1-e^(-50t))", "500(1-e^(-200t))"):
            self.assertFalse(same_function(parse(wrong), right), wrong)
        self.assertTrue(same_function(parse("ln x"), parse("ln(x)")))
        self.assertTrue(same_function(parse("2.5e-3"), parse("0.0025")))
        self.assertTrue(same_function(parse("x²y"), parse("x^2*y")))

    def test_exact_choice_spellings(self):
        """Any sensible spelling of Exact / Non-Exact is accepted."""
        for spelling in ("Non-Exact", "non exact", "NOT EXACT", "nonexact"):
            _, data = self.post("/start_solution", {"solver_type": "equation", "question": "y dx - x dy = 0"})
            sid, steps = data["session_id"], SESSIONS[data["session_id"]]["steps"]
            for index in range(4):                                  # M, N, dM/dy, dN/dx
                ids = {"session_id": sid, "step_index": index}
                self.post("/check_step", {**ids, "answer": correct_answer(steps[index])})
                self.post("/next_step", ids)
            ids = {"session_id": sid, "step_index": 4}
            self.assertTrue(self.post("/check_step", {**ids, "answer": spelling})[1]["correct"], spelling)
        # and "exact" is wrong for a non-exact equation
        _, data = self.post("/start_solution", {"solver_type": "equation", "question": "y dx - x dy = 0"})
        sid, steps = data["session_id"], SESSIONS[data["session_id"]]["steps"]
        for index in range(4):
            ids = {"session_id": sid, "step_index": index}
            self.post("/check_step", {**ids, "answer": correct_answer(steps[index])})
            self.post("/next_step", ids)
        ids = {"session_id": sid, "step_index": 4}
        self.assertFalse(self.post("/check_step", {**ids, "answer": "exact"})[1]["correct"])

    # ---- errors and safety ----
    def test_removed_identifier_route(self):
        self.assertEqual(self.post("/check_exactness", {"equation": "y dx - x dy = 0"})[0], 404)

    def test_errors(self):
        self.assertEqual(self.post("/start_solution", {"solver_type": "application", "topic": "bad"})[0], 400)
        self.assertEqual(self.post("/start_solution", {"solver_type": "equation", "question": ""})[0], 400)
        self.assertEqual(self.post("/start_solution", {"solver_type": "equation", "question": "x + y"})[0], 400)
        self.assertEqual(self.post("/check_step", {"session_id": "no"})[0], 404)
        self.assertEqual(self.client.post("/scan_question").status_code, 400)
        bad = {"image": (io.BytesIO(b"hello"), "a.png")}
        self.assertEqual(self.client.post("/scan_question", data=bad).status_code, 400)
        self.assertEqual(self.post("/start_solution", {"solver_type": "application", "topic": "RC",
                                                       "values": {"V": 1}})[0], 400)

    def test_unsafe_input_rejected(self):
        for text in ("__import__('os')", "x.__class__", "9^9^9^9", "((9^99)^99)^99",
                     "exp(exp(exp(99)))", "1/0", "open(1)", "(x2) dx", "(" * 150):
            with self.assertRaises(MathError, msg=text):
                parse(text)


if __name__ == "__main__":
    unittest.main()
