"""problems.py - the solution steps for the five "application" topics.

Each generator below takes a dictionary of values (or makes random ones when
none are given) and returns (question_text, list_of_steps).

A "step" is one small question the student answers on screen.  It stores:
    title        short heading shown to the student
    question     what we ask
    kind         how the answer is checked (see checker.py)
    answer       the correct answer (never sent to the browser)
    hint         shown only if the student asks for it (costs 1 mark)
    explanation  shown after the step is finished
    format       "type your answer like this" text shown above the answer box
    options      for kind="choice": the buttons to show
"""
import math
import random

import sympy as sp

from safe_math import x, t

TOPICS = {"growth_decay": "Growth and Decay", "LR": "LR Circuit",
          "RC": "RC Circuit", "LRC": "LRC Circuit",
          "heat": "Steady-State Heat Conduction"}

# Default "how to type it" line for every kind of step.
FORMAT_HELP = {
    "number": "Type a number (units are optional), e.g. 2.5 or 0.25. "
              "A fraction or ln(2)/3 is fine too. Small rounding differences are accepted.",
    "expression": "Type a formula, e.g. 100*e^(0.23*t). Put exponents in brackets, "
                  "e^(-5t). The * sign and spaces are optional.",
    "choice": "Click one of the buttons below.",
    "roots": "Type both roots separated by a comma, e.g. -1, -3 "
             "or -2+3i, -2-3i (you can also write -2±3i).",
    "integrating_factor": "Type the integrating factor as a formula, e.g. 1/x^2 or x*y. "
                          "Any correct integrating factor is accepted.",
    "implicit": "Type the solution as F(x, y) = C, e.g. x^2*y = C.",
    "unverified": "Type your working. This step is not auto-checked and carries no mark.",
}


def step(title, question, kind, answer, hint, explanation, fmt=None, options=None):
    """Build one solution step (a plain dictionary)."""
    return {"title": title, "question": question, "kind": kind,
            "answer": answer, "hint": hint, "explanation": explanation,
            "format": fmt or FORMAT_HELP[kind], "options": options or []}


def fmt(value):
    """Round a number to 5 significant figures for display."""
    return f"{value:.5g}"


def R(value):
    """Exact fraction from a number, so 0.1 stays exactly 1/10 in the maths."""
    return sp.Rational(str(value))


def show_number(value):
    """Print a SymPy number neatly: 3, 1/6 or 0.12346."""
    if value.is_Rational and (value.q == 1 or value.q <= 100):
        return str(value)
    return fmt(float(value))


# ---------------------------------------------------------------- growth/decay
def growth_decay(v=None):
    """dN/dt = kN.  Values: N0 (start), N1 (later amount), t1 (when), t2 (find at)."""
    if v is None:
        n0 = random.choice([100, 200, 500, 1000])
        ratio = random.choice([0.4, 0.6, 0.8, 1.5, 2, 3])
        t1 = random.randint(2, 6)
        v = {"N0": n0, "N1": round(n0 * ratio), "t1": t1, "t2": t1 + random.randint(2, 6)}
    n0, n1, t1, t2 = v["N0"], v["N1"], v["t1"], v["t2"]
    k = math.log(n1 / n0) / t1
    n2 = n0 * math.exp(k * t2)
    exact_k = sp.log(R(n1) / R(n0)) / R(t1)
    question = (f"A quantity changes at a rate proportional to the amount present (dN/dt = kN). "
                f"Initially N = {n0}. After {t1} hours N = {n1}. Find N after {t2} hours.")
    return question, [
        step("Initial value", "What is the constant A in the general solution N(t) = A e^(kt)?",
             "number", n0, "Put t = 0 in the general solution.",
             f"At t = 0, e^0 = 1, so A = N(0) = {n0}."),
        step("Rate constant", "Find k (per hour). Give at least 4 significant figures, or use ln().",
             "number", k, f"Use {n1} = {n0} e^(k·{t1}) and take ln.",
             f"k = ln({n1}/{n0}) / {t1} = {fmt(k)}.",
             fmt="Type a number or ln expression, e.g. 0.2310 or ln(2)/3."),
        step("Particular solution", "Write N(t) as a formula in t.",
             "expression", R(n0) * sp.exp(exact_k * t), "Substitute A and k into A e^(kt).",
             f"N(t) = {n0} e^({fmt(k)} t).",
             fmt="Type a formula in t, e.g. 100*e^(0.231*t)."),
        step("Required value", f"Find N after {t2} hours.", "number", n2,
             f"Put t = {t2} in N(t).", f"N({t2}) = {fmt(n2)}."),
    ]


# ------------------------------------------------------------------ LR circuit
def lr(v=None):
    """L di/dt + R i = V with i(0) = 0.  Values: V, R (ohm), L (henry), t (s)."""
    if v is None:
        v = {"V": random.choice([10, 12, 20, 24, 100]), "R": random.choice([2, 4, 5, 10, 20]),
             "L": random.choice([0.5, 1, 2, 4]), "t": random.choice([0.1, 0.2, 0.5, 1])}
    volt, res, ind, time = v["V"], v["R"], v["L"], v["t"]
    final, tau = volt / res, ind / res
    current = final * (1 - math.exp(-time / tau))
    formula = R(volt) / R(res) * (1 - sp.exp(-R(res) / R(ind) * t))
    question = (f"A series LR circuit has L = {ind} H, R = {res} ohm and a constant emf of {volt} V. "
                f"The current is zero at t = 0. Find the current at t = {time} s.")
    return question, [
        step("Steady-state current", "Using L di/dt + Ri = V, find the steady current in amperes.",
             "number", final, "In the steady state di/dt = 0.", f"i = V/R = {fmt(final)} A."),
        step("Time constant", "Find the time constant in seconds.", "number", tau,
             "The time constant of an LR circuit is L/R.", f"τ = L/R = {fmt(tau)} s."),
        step("Current function", "Write i(t) as a formula in t.", "expression", formula,
             "i(t) = (V/R)(1 - e^(-Rt/L)).", f"i(t) = {fmt(final)}(1 - e^(-{fmt(res/ind)}t)).",
             fmt="Type a formula in t, e.g. 2*(1-e^(-5*t))."),
        step("Required current", f"Find i at t = {time} s, in amperes.", "number", current,
             f"Substitute t = {time}.", f"i({time}) = {fmt(current)} A."),
    ]


# ------------------------------------------------------------------ RC circuit
def rc(v=None):
    """R dq/dt + q/C = V with q(0) = 0.  Values: V, R (ohm), C (microfarad), t (s)."""
    if v is None:
        v = {"V": random.choice([5, 10, 12, 20, 50]), "R": random.choice([1000, 2000, 5000, 10000]),
             "C": random.choice([10, 20, 50, 100]), "t": random.choice([0.05, 0.1, 0.5, 1])}
    volt, res, cap_uf, time = v["V"], v["R"], v["C"], v["t"]
    tau = res * cap_uf * 1e-6
    q_max = cap_uf * volt                      # microcoulombs
    q = q_max * (1 - math.exp(-time / tau))
    exact_tau = R(res) * R(cap_uf) / 10**6
    formula = R(cap_uf) * R(volt) * (1 - sp.exp(-t / exact_tau))
    question = (f"A series RC circuit has R = {res} ohm, C = {cap_uf} µF and a {volt} V source. "
                f"The capacitor is uncharged at t = 0. Find its charge at t = {time} s.")
    return question, [
        step("Time constant", "Using R dq/dt + q/C = V, find the time constant in seconds.",
             "number", tau, "τ = RC, with C in farads.", f"τ = RC = {fmt(tau)} s."),
        step("Final charge", "Find the final charge in µC.", "number", q_max,
             "At steady state dq/dt = 0, so q = CV.", f"q = CV = {fmt(q_max)} µC."),
        step("Charge function", "Write q(t) in µC as a formula in t.", "expression", formula,
             "q(t) = CV(1 - e^(-t/RC)).", f"q(t) = {fmt(q_max)}(1 - e^(-t/{fmt(tau)})).",
             fmt="Type a formula in t (in µC), e.g. 500*(1-e^(-t/0.1))."),
        step("Required charge", f"Find q at t = {time} s, in µC.", "number", q,
             f"Substitute t = {time}.", f"q({time}) = {fmt(q)} µC."),
    ]


# ----------------------------------------------------------------- LRC circuit
def _random_lrc_values():
    """Pick nice random values so the roots are whole numbers (or a + bi)."""
    L = random.choice([1, 2])
    q0 = random.choice([2, 5, 10])
    time = random.choice([0.5, 1])
    case = random.choice(["overdamped", "critically damped", "underdamped"])
    if case == "overdamped":
        a, b = sorted(random.sample([1, 2, 3, 4, 5], 2))
        res, inv_c = L * (a + b), L * a * b
    elif case == "critically damped":
        a = random.randint(1, 4)
        res, inv_c = 2 * L * a, L * a * a
    else:
        a, w = random.randint(1, 3), random.randint(1, 4)
        res, inv_c = 2 * L * a, L * (a * a + w * w)
    return {"L": L, "R": res, "C": str(sp.Rational(1, inv_c)), "q0": q0, "t": time}


def _root_text(root):
    """Write a root for the explanation: -2, -1+3i or -0.5858 when it is irrational."""
    value = complex(sp.N(root))
    if abs(value.imag) < 1e-12:
        return str(root) if root.is_Rational else fmt(value.real)
    real = str(sp.re(root)) if sp.re(root).is_Rational else fmt(value.real)
    imag = str(abs(sp.im(root))) if sp.im(root).is_Rational else fmt(abs(value.imag))
    return f"{real}{'+' if value.imag > 0 else '-'}{imag}i"


def lrc(v=None):
    """Source-free series circuit  L q'' + R q' + q/C = 0  with q(0) = q0, q'(0) = 0.

    Values: L (henry), R (ohm), C (farad), q0 (coulomb), t (s).
    The discriminant R^2 - 4L/C decides between the three damping cases.
    """
    v = v or _random_lrc_values()
    L, res, cap, q0, time = R(v["L"]), R(v["R"]), R(v["C"]), R(v["q0"]), R(v["t"])
    inv_c = 1 / cap
    disc = res**2 - 4 * L * inv_c

    if disc > 0:
        case = "overdamped"
        root_1 = (-res + sp.sqrt(disc)) / (2 * L)
        root_2 = (-res - sp.sqrt(disc)) / (2 * L)
        roots = [sp.nsimplify(root_1), sp.nsimplify(root_2)]
        # q = A e^(m1 t) + B e^(m2 t), with A + B = q0 and A m1 + B m2 = 0
        B = q0 * roots[0] / (roots[0] - roots[1])
        q = (q0 - B) * sp.exp(roots[0] * t) + B * sp.exp(roots[1] * t)
    elif disc == 0:
        case = "critically damped"
        m = -res / (2 * L)
        roots = [m, m]
        q = q0 * (1 - m * t) * sp.exp(m * t)          # q = (A + Bt)e^(mt), A = q0, B = -m q0
    else:
        case = "underdamped"
        a, w = -res / (2 * L), sp.sqrt(-disc) / (2 * L)
        roots = [a + w * sp.I, a - w * sp.I]
        q = q0 * sp.exp(a * t) * (sp.cos(w * t) - a / w * sp.sin(w * t))

    value = float(sp.N(q.subs(t, time)))
    roots_text = ", ".join(_root_text(r) for r in roots)
    question = (f"A series LRC circuit has L = {show_number(L)} H, R = {show_number(res)} ohm and "
                f"C = {show_number(cap)} F with no source. At t = 0 the charge is {show_number(q0)} C "
                f"and the current is zero. Find the charge at t = {show_number(time)} s.")
    accepted = {"overdamped": ["overdamped", "over"],
                "critically damped": ["criticallydamped", "critical", "critically"],
                "underdamped": ["underdamped", "under"]}
    return question, [
        step("Discriminant", "For L q'' + R q' + q/C = 0, find R² - 4L/C.", "number", float(disc),
             "In Lm² + Rm + 1/C = 0, the discriminant is R² - 4L/C.", f"R² - 4L/C = {fmt(float(disc))}."),
        step("Type of damping", "Is the circuit overdamped, critically damped or underdamped?",
             "choice", accepted[case], "Look at the sign of the discriminant.",
             f"The circuit is {case}.",
             options=[("overdamped", "Overdamped"), ("criticallydamped", "Critically damped"),
                      ("underdamped", "Underdamped")]),
        step("Roots", "Find the roots of the auxiliary equation.",
             "roots", roots,
             f"Solve {show_number(L)}m² + {show_number(res)}m + {show_number(inv_c)} = 0.",
             f"m = {roots_text}."),
        step("Charge function", "Apply q(0) and q'(0) = 0. Write q(t).", "expression", q,
             {"overdamped": "q = A e^(m1 t) + B e^(m2 t).",
              "critically damped": "q = (A + Bt) e^(mt).",
              "underdamped": "q = e^(at)(A cos bt + B sin bt)."}[case],
             f"q(t) = {str(sp.simplify(q)).replace('**', '^')}.",
             fmt="Type a formula in t, e.g. 5*e^(-2t)*(1+2t) or e^(-t)*(cos(2t)+sin(2t))."),
        step("Required charge", f"Find q at t = {show_number(time)} s, in coulombs.", "number", value,
             f"Substitute t = {show_number(time)}. Angles are in radians.",
             f"q({show_number(time)}) = {fmt(value)} C."),
    ]


# ------------------------------------------------------------------- heat flow
def heat(v=None):
    """Plane wall, steady 1-D conduction, no heat generation.

    Values: L (thickness, m), T1 (at x = 0), T2 (at x = L), x (point), k (W/mK).
    """
    if v is None:
        length = random.choice([0.2, 0.5, 1, 2])
        v = {"L": length, "T1": random.choice([100, 150, 200, 300]),
             "T2": random.choice([20, 30, 50]), "x": length * random.choice([0.25, 0.5, 0.75]),
             "k": random.choice([0.8, 15, 50, 200])}
    length, t1, t2, point, k = v["L"], v["T1"], v["T2"], v["x"], v["k"]
    slope = (t2 - t1) / length
    temperature = t1 + slope * point
    flux = -k * slope
    formula = R(t1) + (R(t2) - R(t1)) / R(length) * x
    question = (f"A plane wall of thickness {length} m has T = {t1} °C at x = 0 and T = {t2} °C at "
                f"x = {length} m. Thermal conductivity is {k} W/mK, with steady 1-D conduction and "
                f"no heat generation. Find T at x = {fmt(point)} m and the heat flux.")
    return question, [
        step("Temperature gradient", "Since d²T/dx² = 0, dT/dx is constant. Find it (°C/m).",
             "number", slope, "The gradient is (T2 - T1)/L.", f"dT/dx = {fmt(slope)} °C/m."),
        step("Temperature profile", "Write T(x) as a formula in x.", "expression", formula,
             "T(x) = T1 + (dT/dx) x.", f"T(x) = {t1} + ({fmt(slope)})x.",
             fmt="Type a formula in x, e.g. 100-160*x."),
        step("Temperature at the point", f"Find T at x = {fmt(point)} m.", "number", temperature,
             "Substitute x into T(x).", f"T = {fmt(temperature)} °C."),
        step("Heat flux", "Find the heat flux in W/m².", "number", flux,
             "Fourier's law: q = -k dT/dx.", f"q = {fmt(flux)} W/m²."),
    ]


GENERATORS = {"growth_decay": growth_decay, "LR": lr, "RC": rc, "LRC": lrc, "heat": heat}
