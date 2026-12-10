"""custom.py - builds the step-by-step solution for a question the student gives us.

Two kinds of questions are handled here:

1. Differential equations  M dx + N dy = 0   (exact or non-exact)
   The backend solves the equation itself and turns the solution into steps:
   M, N, dM/dy, dN/dx, "exact or non-exact?", then (if non-exact) the
   integrating factor, and finally the general solution.

2. Application questions (growth/decay, LR, RC, LRC, heat conduction)
   The student confirms the numbers in the question; build_application()
   then asks problems.py for the steps.
"""
import re

import sympy as sp

from problems import GENERATORS, TOPICS, step
from extract import FIELDS
from safe_math import MathError, parse, is_zero, x, y, dx, dy


# ---------------------------------------------------------------------------
# Application questions
# ---------------------------------------------------------------------------

def identify_topic(question):
    """Guess the application topic from common words in the question (or None)."""
    text = question.lower()
    patterns = {
        "growth_decay": ("growth", "decay", "population", "bacteria", "radioactive",
                         "half-life", "half life", "increases at a rate", "decreases at a rate",
                         "proportional to the amount"),
        "LR": ("lr circuit", "inductor", "inductance", "coil", "inductive circuit"),
        "RC": ("rc circuit", "capacitor", "capacitance", "charging circuit", "discharging circuit"),
        "LRC": ("lrc circuit", "series lrc", "resistor inductor capacitor",
                "resistance, inductance and capacitance"),
        "heat": ("heat conduction", "thermal conductivity", "plane wall", "temperature gradient",
                 "heat flux", "steady-state conduction", "steady state conduction", "wall of thickness"),
    }
    # the topic whose keywords appear most often wins
    scores = {topic: sum(1 for word in words if word in text)
              for topic, words in patterns.items()}
    # "LRC" text also contains "lr"/"capacitor" words, so prefer the more specific topic on ties
    if scores["LRC"] and scores["LRC"] >= max(scores["LR"], scores["RC"]):
        return "LRC"
    best = max(scores, key=scores.get)
    return best if scores[best] else None


def build_application(topic, values):
    """Check the numbers the student confirmed and return (question_text, steps)."""
    names = [name for name, _label, _unit in FIELDS[topic]]
    clean = {}
    for name in names:
        value = values.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise MathError(f"Please enter a number for '{name}'.")
        if value != value or abs(value) > 1e6:
            raise MathError("Values must be realistic numbers (below 1,000,000).")
        clean[name] = int(value) if float(value).is_integer() else float(value)

    # Quantities that may be zero or negative; everything else must be positive.
    may_be_any = {"V", "T1", "T2", "x", "t", "t2", "q0"}
    if any(clean[name] <= 0 for name in names if name not in may_be_any):
        raise MathError("Values must be positive where a physical quantity requires it.")
    if clean.get("t", 0) < 0 or clean.get("t2", 0) < 0:
        raise MathError("Time cannot be negative.")
    if topic in ("LR", "RC") and clean["V"] == 0:
        raise MathError("The source voltage must not be zero.")
    if topic == "LRC" and clean["q0"] == 0:
        raise MathError("The initial charge must not be zero.")
    if topic == "heat" and not 0 <= clean["x"] <= clean["L"]:
        raise MathError("x must lie between 0 and L.")
    if topic == "heat" and clean["T1"] == clean["T2"]:
        raise MathError("The two surface temperatures must be different.")
    if topic == "growth_decay" and clean["N1"] == clean["N0"]:
        raise MathError("N1 must be different from N0, otherwise nothing grows or decays.")

    try:
        return GENERATORS[topic](clean)
    except (OverflowError, ZeroDivisionError, ValueError):
        raise MathError("These values are outside the supported range.")


# ---------------------------------------------------------------------------
# Differential equations  M dx + N dy = 0
# ---------------------------------------------------------------------------

def split_equation(text):
    """Return (M, N) from 'M dx + N dy = 0' or 'dy/dx = f(x, y)'."""
    text = " ".join(text.split())                       # collapse line breaks / extra spaces
    if len(text) > 200:
        raise MathError("The equation is too long.")

    # Form 1:  dy/dx = f(x, y)   (also written y' = f(x, y))
    match = re.fullmatch(r"(?:dy\s*/\s*dx|y\s*['′’])\s*=(.+)", text, re.IGNORECASE)
    if match:
        # dy/dx = f  is the same as  (-f) dx + (1) dy = 0
        M, N = -parse(match.group(1)), sp.Integer(1)
    else:
        # Form 2:  M dx + N dy = 0   (the right side may be omitted or be 0)
        sides = text.split("=")
        if len(sides) > 2:
            raise MathError("Use only one '=' sign.")
        total = parse(sides[0])
        if len(sides) == 2 and sides[1].strip() != "0":
            total -= parse(sides[1])
        total = sp.expand(total)
        M, N = total.coeff(dx), total.coeff(dy)
        if not is_zero(total - M * dx - N * dy) or (M.free_symbols | N.free_symbols) & {dx, dy}:
            raise MathError("Write the equation as M dx + N dy = 0.")

    if M == 0 or N == 0:
        raise MathError("Both dx and dy terms are needed, e.g. (2xy) dx + (x^2) dy = 0")
    if (M.free_symbols | N.free_symbols) - {x, y} or M.has(sp.I) or N.has(sp.I):
        raise MathError("Use only the variables x and y.")
    if sp.count_ops(M) + sp.count_ops(N) > 40:
        raise MathError("This equation is too complicated for this practice tool.")
    return M, N


def is_exact(M, N):
    """An equation is exact when dM/dy equals dN/dx."""
    return is_zero(sp.diff(M, y) - sp.diff(N, x))


def find_integrating_factor(M, N):
    """Find mu that makes the equation exact, or None if we cannot.

    Rule 1: if (My - Nx)/N depends only on x, then mu = e^(integral of it).
    Rule 2: if (Nx - My)/M depends only on y, then mu = e^(integral of it).
    Fallback: try simple powers mu = x^a * y^b.
    """
    difference = sp.diff(M, y) - sp.diff(N, x)
    for top, bottom, variable, other in ((difference, N, x, y), (-difference, M, y, x)):
        ratio = sp.simplify(top / bottom)
        if other not in ratio.free_symbols:
            integral = sp.integrate(ratio, variable)
            if not integral.has(sp.Integral):
                mu = sp.simplify(sp.exp(integral).replace(sp.Abs, lambda a: a))
                if is_zero(sp.diff(mu * M, y) - sp.diff(mu * N, x)):
                    return mu
    for a in range(-3, 4):
        for b in range(-3, 4):
            mu = x**a * y**b
            if is_zero(sp.diff(mu * M, y) - sp.diff(mu * N, x)):
                return mu
    return None


def potential(M, N):
    """F(x, y) with F_x = M and F_y = N for an exact equation, or None if SymPy fails."""
    first = sp.integrate(M, x)                       # integrate M with respect to x
    rest = sp.simplify(N - sp.diff(first, y))        # what is still missing: a function of y
    F = first + sp.integrate(rest, y)
    if F.has(sp.Integral) or not is_zero(sp.diff(F, x) - M) or not is_zero(sp.diff(F, y) - N):
        return None
    return F


def show(expression):
    """Print a SymPy expression the way students write it: x^2 and ln(x)."""
    return str(expression).replace("**", "^").replace("log(", "ln(")


def equation_steps(question):
    """Solve the equation in the backend and return the list of steps to ask."""
    M, N = split_equation(question)
    exact = is_exact(M, N)
    My, Nx = sp.diff(M, y), sp.diff(N, x)

    expression_format = "Type an expression in x and y, e.g. 2*x*y or x^2 + 3."
    steps = [
        step("Identify M", "Write the equation as M dx + N dy = 0. What is M (the coefficient of dx)?",
             "expression", M, "M is the coefficient of dx.", f"M = {show(M)}", fmt=expression_format),
        step("Identify N", "What is N (the coefficient of dy)?", "expression", N,
             "N is the coefficient of dy.", f"N = {show(N)}", fmt=expression_format),
        step("Partial derivative of M", "Find ∂M/∂y.", "expression", My,
             "Differentiate M with respect to y, keeping x constant.", f"∂M/∂y = {show(My)}",
             fmt=expression_format),
        step("Partial derivative of N", "Find ∂N/∂x.", "expression", Nx,
             "Differentiate N with respect to x, keeping y constant.", f"∂N/∂x = {show(Nx)}",
             fmt=expression_format),
        step("Exact or non-exact?", "Compare ∂M/∂y with ∂N/∂x. Is the equation exact or non-exact?",
             "choice", ["exact"] if exact else ["nonexact", "notexact", "inexact"],
             "The equation is exact when ∂M/∂y = ∂N/∂x.",
             "It is exact." if exact else "It is non-exact.",
             options=[("exact", "Exact"), ("nonexact", "Non-Exact")]),
    ]

    original = (M, N)
    if not exact:
        mu = find_integrating_factor(M, N)
        if mu is None:
            # We cannot verify this part, so no marks are given for it.
            steps.append(step("Integrating factor", "Try to find an integrating factor.",
                              "unverified", None, "Test (My - Nx)/N and (Nx - My)/M.",
                              "This tool could not find one, so it cannot check this part."))
            return steps
        steps.append(step("Integrating factor", "Find an integrating factor μ that makes the equation exact.",
                          "integrating_factor", original,
                          "Test (∂M/∂y - ∂N/∂x)/N (a function of x only?) or (∂N/∂x - ∂M/∂y)/M (a function of y only?).",
                          f"One integrating factor is μ = {show(mu)}"))
        new_M, new_N = sp.simplify(mu * M), sp.simplify(mu * N)
        steps.append(step("New M after multiplying", f"Multiply the equation by μ = {show(mu)}. What is the new M?",
                          "expression", new_M, "New M = μ · M.", f"New M = {show(new_M)}",
                          fmt=expression_format))
        steps.append(step("New N after multiplying", "What is the new N?", "expression", new_N,
                          "New N = μ · N.", f"New N = {show(new_N)}", fmt=expression_format))
        M, N = new_M, new_N

    F = potential(M, N)
    if F is None:
        steps.append(step("General solution", "Integrate to find the general solution.",
                          "unverified", None, "F = ∫M dx + ∫(terms of N without x) dy.",
                          "This tool cannot evaluate the integral, so it cannot check this part."))
    else:
        steps.append(step("General solution", "Integrate to find the general solution F(x, y) = C.",
                          "implicit", original, "F = ∫M dx + ∫(terms of N without x) dy.",
                          f"{show(F)} = C"))
    return steps
