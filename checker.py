"""checker.py - decides whether a student's answer to ONE step is right.

The student can type an answer in many different ways; we compare the MEANING,
not the text:
    number              close enough (1% tolerance); units are ignored
    expression          same formula, checked by testing many values
    choice              one of the accepted spellings of the button value
    roots               both roots, in any order
    integrating_factor  any mu that makes M dx + N dy = 0 exact
    implicit            F(x, y) = C whose slopes match the equation

check_answer() returns True/False, or raises MathError if the text is unreadable
(an unreadable answer does not use up an attempt).
"""
import re

import sympy as sp

from safe_math import MathError, parse, same_function, is_zero, x, y

# Units students often add after a number.  Longer ones are listed first.
UNIT_PATTERN = (r"(°c/m|°c|w/m\^?2|w/m²|µc|uc|μc|µf|uf|μf|ohms?|ω|Ω|volts?|hours?|hrs?|"
                r"seconds?|secs?|amps?|v|a|c|s|h|w|j|m)")


def number(text):
    """Read a number from text such as '2', '2 A', 'i = 2', '1,000' or 'ln(2)/3'."""
    cleaned = text.strip().split("=")[-1].strip()
    cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", cleaned)      # 1,000 -> 1000
    cleaned = re.sub(r"(?<=[\d)\s])\s*" + UNIT_PATTERN + r"$", "", cleaned,
                     flags=re.IGNORECASE)
    value = parse(cleaned)
    if value.free_symbols or not value.is_real:
        raise MathError("Enter a numerical value.")
    return float(value)


def close(a, b):
    """Accept 1% rounding error."""
    return abs(a - b) <= max(0.01 * abs(b), 1e-6)


def right_hand_side(text):
    """'N(t) = 100e^t' -> '100e^t' (students often repeat the left side)."""
    return text.split("=")[-1]


# Extra spellings accepted for the exactness question, after removing
# everything except letters: "Non-exact" -> "nonexact".
NON_EXACT_SPELLINGS = ["nonexact", "notexact", "inexact", "unexact", "nonexactequation"]


def check_answer(step, answer):
    """Return True or False. Raises MathError if the answer cannot be read."""
    kind, expected = step["kind"], step["answer"]

    if kind == "number":
        return close(number(answer), expected)

    if kind == "expression":
        return same_function(parse(right_hand_side(answer)), expected)

    if kind == "choice":
        letters_only = re.sub(r"[^a-z]", "", answer.lower())
        return letters_only in expected

    if kind == "roots":
        text = answer.lower().replace("+-", "±").replace("+/-", "±")
        pieces = [p.split("=")[-1] for p in re.split(r",|;|\band\b", text) if p.strip()]
        # "-2±3i" is shorthand for the two roots -2+3i and -2-3i
        if len(pieces) == 1 and "±" in pieces[0]:
            pieces = [pieces[0].replace("±", "+"), pieces[0].replace("±", "-")]
        if len(pieces) == 1 and expected[0] == expected[1]:
            pieces *= 2          # a repeated root may be typed once
        if len(pieces) != 2:
            return False
        got = [complex(sp.N(parse(p))) for p in pieces]
        want = [complex(sp.N(v)) for v in expected]
        # the roots may be typed in either order
        return any(all(abs(g - w) < 0.01 for g, w in zip(order, want))
                   for order in (got, got[::-1]))

    if kind == "integrating_factor":      # expected = (M, N)
        mu = parse(right_hand_side(answer))
        M, N = expected
        # mu is valid when  d(mu*M)/dy = d(mu*N)/dx  (the new equation is exact)
        return mu != 0 and is_zero(sp.diff(mu * M, y) - sp.diff(mu * N, x))

    if kind == "implicit":                # expected = (M, N); answer F(x,y)=C
        # treat the constant (C or K) as 0 so that  F = C  becomes  F - 0
        sides = re.sub(r"\b[ck]\b", "0", answer.lower()).split("=")
        if len(sides) > 2:
            raise MathError("Use only one '=' sign.")
        F = parse(sides[0])
        if len(sides) == 2:
            F -= parse(sides[1])
        M, N = expected
        # F = C solves the equation when F_x / F_y matches M / N
        Fx, Fy = sp.diff(F, x), sp.diff(F, y)
        if Fx == 0 and Fy == 0:
            return False
        return is_zero(Fx * N - Fy * M)

    return False
