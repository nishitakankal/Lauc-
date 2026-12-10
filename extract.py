"""extract.py - reads the numbers out of a word problem written in plain English.

Example:  "A series RC circuit has R = 2 kΩ, C = 50 µF and a 10 V source.
           Find the charge after 0.5 seconds."
    ->    {"V": 10, "R": 2000, "C": 50, "t": 0.5}

This is rule-based (no internet or AI needed).  It will not understand every
possible wording, so the website ALWAYS shows the values it found in an
editable form before solving.  The student corrects anything wrong or fills
anything missing, which guarantees every question can be marked.
"""
import re

# The form fields for each topic: (name, label, unit shown to the student)
FIELDS = {
    "growth_decay": [("N0", "Initial amount N₀", ""), ("N1", "Amount at the first time N₁", ""),
                     ("t1", "First time t₁", "hours"), ("t2", "Time to find the amount at, t₂", "hours")],
    "LR": [("V", "Source voltage V", "volts"), ("R", "Resistance R", "ohms"),
           ("L", "Inductance L", "henry"), ("t", "Find the current at t =", "seconds")],
    "RC": [("V", "Source voltage V", "volts"), ("R", "Resistance R", "ohms"),
           ("C", "Capacitance C", "microfarad (µF)"), ("t", "Find the charge at t =", "seconds")],
    "LRC": [("L", "Inductance L", "henry"), ("R", "Resistance R", "ohms"),
            ("C", "Capacitance C", "farad (F)"), ("q0", "Initial charge q₀", "coulomb"),
            ("t", "Find the charge at t =", "seconds")],
    "heat": [("L", "Wall thickness L", "metres"), ("T1", "Temperature at x = 0", "°C"),
             ("T2", "Temperature at x = L", "°C"), ("x", "Find the temperature at x =", "metres"),
             ("k", "Thermal conductivity k", "W/mK")],
}

NUMBER = r"(-?\d+(?:\.\d+)?(?:e-?\d+)?)"
# Multipliers for SI prefixes written before a unit: kΩ, mH, µF, ms ...
PREFIX = {"k": 1e3, "m": 1e-3, "µ": 1e-6, "μ": 1e-6, "u": 1e-6, "n": 1e-9, "p": 1e-12, "": 1}


def _clean(value):
    """1000.0 -> 1000 so the question text reads nicely."""
    value = round(float(value), 10)
    return int(value) if value.is_integer() else value


def _find(text, symbol, unit_regex, wanted_prefix_scale=1.0, symbol_words=()):
    """Find a quantity like 'R = 2 kΩ', '2 kohm' or '2000 ohms'.

    symbol            letter used in 'R = 2' style
    unit_regex        regex for the unit (without prefix), e.g. r'(?:ohms?|Ω)'
    wanted_prefix_scale  the unit we want the answer in (1e-6 for microfarad)
    symbol_words      words that may precede the number ('resistance of 5')
    """
    prefix = r"([kmµμunp]?)"
    patterns = [
        # "R = 2 kΩ" or "R = 2000"  (unit optional when the symbol is given)
        rf"\b{symbol}\s*=\s*{NUMBER}\s*{prefix}\s*(?:{unit_regex})?",
        # "2 kΩ", "50 µF", "10 volts"
        rf"{NUMBER}\s*{prefix}\s*(?:{unit_regex})",
    ]
    for word in symbol_words:
        patterns.insert(1, rf"{word}\s*(?:of|is|=)?\s*{NUMBER}\s*{prefix}\s*(?:{unit_regex})?")
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            number, prefix_letter = float(match.group(1)), match.group(2)
            scale = PREFIX.get(prefix_letter, PREFIX.get(prefix_letter.lower(), 1))
            return _clean(number * scale / wanted_prefix_scale)
    return None


def _time(text):
    """Find the time asked about, e.g. 'after 0.5 seconds', 't = 2 s', '20 ms'.

    The last non-zero time in the text is used because the question normally
    ends with "find ... at/after <time>".
    """
    candidates = []
    unit = r"(ms|milliseconds?|seconds?|secs?|s)(?![a-z])"
    for found in re.finditer(NUMBER + r"\s*" + unit, text, re.IGNORECASE):
        milli = found.group(2).lower().startswith(("ms", "milli"))
        candidates.append(float(found.group(1)) * (1e-3 if milli else 1))
    for found in re.finditer(r"(?<![a-z])t\s*=\s*" + NUMBER, text, re.IGNORECASE):
        candidates.append(float(found.group(1)))
    candidates = [c for c in candidates if c != 0]
    return _clean(candidates[-1]) if candidates else None


def _circuit(text, topic):
    """Values for LR, RC and LRC circuits."""
    found = {}
    found["V"] = _find(text, "(?:v|e)", r"(?:v|volts?)\b", symbol_words=("emf", "voltage", "source"))
    found["R"] = _find(text, "r", r"(?:ohms?|ω|Ω)", symbol_words=("resistance", "resistor"))
    found["L"] = _find(text, "l", r"(?:henr(?:y|ies)|h)\b", symbol_words=("inductance", "inductor"))
    found["C"] = _find(text, "c", r"(?:farads?|f)\b", wanted_prefix_scale=1e-6 if topic == "RC" else 1,
                       symbol_words=("capacitance", "capacitor"))
    found["t"] = _time(text)
    if topic == "LRC":
        found["q0"] = _find(text, "q(?:0|₀)?", r"(?:coulombs?|c)\b", symbol_words=("charge",))
    return found


def _growth(text):
    """Values for growth and decay: amounts in order, times in order."""
    time_unit = r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|yrs?)"
    times = [float(m.group(1)) for m in re.finditer(rf"{NUMBER}\s*{time_unit}\b", text, re.IGNORECASE)]
    # numbers that are not followed by a time unit are the amounts
    without_times = re.sub(rf"{NUMBER}\s*{time_unit}\b", " ", text, flags=re.IGNORECASE)
    without_times = re.sub(r"\bt\s*=\s*[\d.]+", " ", without_times)        # "t = 0"
    amounts = [float(m.group(1)) for m in re.finditer(NUMBER, without_times)]
    found = {"N0": None, "N1": None, "t1": None, "t2": None}
    if amounts:
        found["N0"] = _clean(amounts[0])
    if len(amounts) > 1:
        found["N1"] = _clean(amounts[1])
    if times:
        found["t1"] = _clean(times[0])
    if len(times) > 1:
        found["t2"] = _clean(times[-1])
    # words like "doubles in 3 hours" give the second amount
    factor = {"doubl": 2, "tripl": 3, "quadrupl": 4, "halv": 0.5}
    for stem, ratio in factor.items():
        if stem in text.lower() and found["N0"] is not None and found["N1"] is None:
            found["N1"] = _clean(found["N0"] * ratio)
    return found


def _heat(text):
    """Values for a plane wall."""
    found = {"L": None, "T1": None, "T2": None, "x": None, "k": None}
    length = re.search(rf"(?:thick(?:ness)?(?:\s+of)?|\bL\s*=)\s*{NUMBER}\s*(mm|cm|m)\b", text, re.IGNORECASE)
    if length:
        scale = {"mm": 1e-3, "cm": 1e-2, "m": 1}[length.group(2).lower()]
        found["L"] = _clean(float(length.group(1)) * scale)
    temps = [float(m.group(1)) for m in re.finditer(rf"{NUMBER}\s*(?:°\s*c|degrees?|deg)\b", text, re.IGNORECASE)]
    if temps:
        found["T1"] = _clean(temps[0])
    if len(temps) > 1:
        found["T2"] = _clean(temps[1])
    conduct = re.search(rf"(?:\bk\s*=|conductivity(?:\s+(?:of|is))?)\s*{NUMBER}", text, re.IGNORECASE) \
        or re.search(rf"{NUMBER}\s*w\s*/\s*m\s*[·.*]?\s*k\b", text, re.IGNORECASE)
    if conduct:
        found["k"] = _clean(float(conduct.group(1)))
    points = re.findall(rf"\bx\s*=\s*{NUMBER}\s*(mm|cm|m)?", text, re.IGNORECASE)
    for value, unit in reversed(points):          # the last "x = ..." is usually the one asked
        number = float(value) * {"mm": 1e-3, "cm": 1e-2, "m": 1, "": 1}[unit.lower()]
        if number != 0 and number != found["L"]:
            found["x"] = _clean(number)
            break
    return found


def extract_values(topic, text):
    """Return {field_name: number or None} for the topic."""
    text = text.replace("Ω", " ohm").replace("ω", " ohm")
    if topic in ("LR", "RC", "LRC"):
        found = _circuit(text, topic)
    elif topic == "growth_decay":
        found = _growth(text)
    else:
        found = _heat(text)
    names = [name for name, _label, _unit in FIELDS[topic]]
    return {name: found.get(name) for name in names}


def field_list(topic, values):
    """The form fields the website shows, filled with whatever was found."""
    return [{"name": name, "label": label, "unit": unit, "value": values.get(name)}
            for name, label, unit in FIELDS[topic]]
