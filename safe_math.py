"""safe_math.py - turns the text a student types into a SymPy expression.

Why this file exists
    Students type answers in many styles: "2xy", "2*x*y", "x^2", "x**2", "x²",
    "e^(-5t)", "exp(-5t)", "ln x" ...  This module normalises all of those into
    one clean form and builds a maths object from it.

    We NEVER call eval() on student text (that would let a user run code on the
    server). Instead the text is parsed into a syntax tree and only a short
    white-list of operations (+ - * / ** and a few functions) is allowed.

Main functions used by other files
    parse(text)            text -> SymPy expression
    is_zero(expression)    True if an expression is identically 0
    same_function(a, b)    True if two formulas give the same values
"""
import ast
import re

import sympy as sp

# The only symbols a student may use.  dx and dy only appear in equations.
x, y, t, dx, dy = sp.symbols("x y t dx dy")

SYMBOLS = {"x": x, "y": y, "t": t, "dx": dx, "dy": dy,
           "e": sp.E, "pi": sp.pi, "i": sp.I}
# The only functions a student may call.
FUNCTIONS = {"exp": sp.exp, "ln": sp.log, "log": sp.log, "sqrt": sp.sqrt,
             "sin": sp.sin, "cos": sp.cos, "tan": sp.tan}
MAX_LENGTH = 200


class MathError(ValueError):
    """Raised when the text cannot be read as safe mathematics."""


def _split_word(word):
    """Split a run of letters into known names: 'xy' -> ['x','y'], 'xdx' -> ['x','dx']."""
    # Try longer names first so "exp" is not read as "e" + "x" + "p".
    names = sorted(list(SYMBOLS) + list(FUNCTIONS), key=len, reverse=True)
    parts = []
    while word:
        for name in names:
            if word.startswith(name):
                parts.append(name)
                word = word[len(name):]
                break
        else:
            raise MathError(f"Unknown symbol '{word}'. Use x, y, t, e, pi, "
                            "exp, ln, sqrt, sin, cos, tan.")
    return parts


def _bracket_functions(tokens):
    """Let students write 'ln x' or 'sin x' by adding the missing brackets."""
    output, index = [], 0
    while index < len(tokens):
        token = tokens[index]
        output.append(token)
        has_next = index + 1 < len(tokens)
        if token in FUNCTIONS and has_next and tokens[index + 1] != "(":
            following = tokens[index + 1]
            if following[0].isalnum() or following[0] == ".":
                output += ["(", following, ")"]
                index += 2
                continue
        index += 1
    return output


def _to_python(text):
    """Clean the text and add the '*' signs that students usually leave out."""
    if not text or not text.strip():
        raise MathError("The expression is empty.")
    if len(text) > MAX_LENGTH:
        raise MathError("The expression is too long.")

    # 1. Replace the many ways of writing the same symbol.
    for old, new in {"−": "-", "–": "-", "×": "*", "·": "*", "^": "**",
                     "²": "**2", "³": "**3", "π": "pi", "√": "sqrt",
                     "{": "(", "}": ")", "[": "(", "]": ")"}.items():
        text = text.replace(old, new)
    text = text.lower().strip()

    if re.search(r"[xy]\d", text):     # OCR often reads x^2 as x2
        raise MathError("Did you mean a power? Write x^2, not x2.")

    # 2. Scientific notation: 2.5e-3 -> 2.5*10**(-3)
    text = re.sub(r"(\d)e([+-]?\d+)\b", r"\1*10**(\2)", text)

    # 3. Cut the text into tokens (numbers, names, operators, brackets).
    pattern = re.compile(r"\s*(\d+\.?\d*|\.\d+|[a-z]+|\*\*|[-+*/()])\s*")
    tokens, position = [], 0
    while position < len(text):
        match = pattern.match(text, position)
        if not match:
            raise MathError(f"Unsupported character '{text[position]}'.")
        token = match.group(1)
        tokens += _split_word(token) if token.isalpha() else [token]
        position = match.end()
    tokens = _bracket_functions(tokens)

    # 4. Insert the hidden multiplication: 2xy -> 2*x*y, 3(x+1) -> 3*(x+1)
    output = []
    for token in tokens:
        if output:
            previous = output[-1]
            ends_value = previous == ")" or previous[0].isdigit() \
                or previous[0] == "." or previous in SYMBOLS
            starts_value = token == "(" or token[0].isalnum() or token[0] == "."
            if ends_value and starts_value:
                output.append("*")
        output.append(token)
    return " ".join(output)


def _build(node):
    """Walk the syntax tree. Anything not listed here is rejected."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        if abs(node.value) > 1e12:
            raise MathError("A number is too large.")
        return sp.Rational(str(node.value))
    if isinstance(node, ast.Name) and node.id in SYMBOLS:
        return SYMBOLS[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _build(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in FUNCTIONS and len(node.args) == 1 and not node.keywords:
        argument = _build(node.args[0])
        if node.func.id == "exp":
            _limit_exponent(argument)
        return FUNCTIONS[node.func.id](argument)
    if isinstance(node, ast.BinOp):
        left, right = _build(node.left), _build(node.right)
        if isinstance(node.op, ast.Add):
            result = left + right
        elif isinstance(node.op, ast.Sub):
            result = left - right
        elif isinstance(node.op, ast.Mult):
            result = left * right
        elif isinstance(node.op, ast.Div):
            if right == 0:
                raise MathError("Division by zero.")
            result = left / right
        elif isinstance(node.op, ast.Pow):
            _limit_exponent(right)
            result = left ** right
        else:
            raise MathError("Unsupported operator.")
        if result.is_Rational and (abs(result.p) > 10**40 or result.q > 10**40):
            raise MathError("A number is too large.")
        return result
    raise MathError("This is not a supported mathematical expression.")


def _limit_exponent(exponent):
    """Stop inputs like 9^9^9 that would freeze the server."""
    if exponent.is_number and not (exponent.is_Rational and abs(exponent) <= 100):
        if exponent.atoms(sp.Pow, sp.exp) or abs(sp.N(exponent)) > 100:
            raise MathError("That exponent is too large or complicated.")


def parse(text):
    """Read student text and return a SymPy expression (or raise MathError)."""
    try:
        tree = ast.parse(_to_python(text), mode="eval")
        return _build(tree.body)
    except MathError:
        raise
    except Exception:
        raise MathError("Could not read the expression. Check brackets and operators.")


def is_zero(expression):
    """True if the expression is identically zero."""
    if sp.simplify(expression) == 0:
        return True
    return sp.simplify(sp.expand(sp.powsimp(sp.expand(expression), force=True))) == 0


def same_function(a, b):
    """Compare two formulas by testing them at several points.

    Two different-looking formulas (e.g. 500 - 500e^(-100t) and
    500(1 - e^(-100t))) are accepted as equal when they agree everywhere we test.
    """
    symbols = sorted(a.free_symbols | b.free_symbols, key=str)
    checked = 0
    # tiny points matter: fast circuits settle within milliseconds
    for point in (1e-6, 1e-4, 0.001, 0.01, 0.05, 0.13, 0.37, 0.71, 1.19, 2.41):
        values = {s: point * (1 + 0.7 * n) for n, s in enumerate(symbols)}
        try:
            left = complex(sp.N(a.subs(values)))
            right = complex(sp.N(b.subs(values)))
        except (TypeError, ValueError):
            continue
        if abs(left - right) > 1e-3 * abs(right) + 1e-9:
            return False
        checked += 1
    return checked >= 3
