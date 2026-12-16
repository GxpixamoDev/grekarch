"""Web destinations, calculations and quick notes for Spotlight."""
import ast
from datetime import datetime
import fcntl
import ipaddress
import math
import operator
import os
import re
from urllib.parse import quote_plus, urlsplit

OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: math.pow}
UNITS = {
    "mm": ("length", .001), "cm": ("length", .01), "m": ("length", 1), "km": ("length", 1000),
    "in": ("length", .0254), "ft": ("length", .3048), "yd": ("length", .9144), "mi": ("length", 1609.344),
    "g": ("mass", 1), "kg": ("mass", 1000), "oz": ("mass", 28.349523125), "lb": ("mass", 453.59237),
    "s": ("time", 1), "min": ("time", 60), "h": ("time", 3600), "d": ("time", 86400),
}


def number(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = number(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](number(node.left), number(node.right))
    raise ValueError("Unsupported expression")


def calculate(text):
    expression = text.removeprefix("=").strip().lower()
    if not expression or len(expression) > 100:
        return None
    units = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*([a-z]+)\s+(?:in|to)\s+([a-z]+)", expression)
    suffix = ""
    try:
        if units:
            amount, source, target = units.groups()
            if source not in UNITS or target not in UNITS or UNITS[source][0] != UNITS[target][0]:
                return None
            value = float(amount) * UNITS[source][1] / UNITS[target][1]
            suffix = " " + target
        else:
            if not re.fullmatch(r"[0-9.e+*/()%\s^×÷−-]+", expression):
                return None
            expression = expression.replace("^", "**").translate(str.maketrans("×÷−", "*/-"))
            tree = ast.parse(expression, mode="eval")
            if sum(1 for _ in ast.walk(tree)) > 48:
                return None
            value = number(tree.body)
        return f"{value:.12g}" + suffix if math.isfinite(value) else None
    except (ArithmeticError, ValueError, SyntaxError):
        return None


def save_note(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600), "a", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        if not os.fstat(stream.fileno()).st_size:
            stream.write("# Quick Notes\n\n")
        stream.write(f"- {datetime.now():%Y-%m-%d %H:%M} · {body}\n")
        stream.flush()


def web_url(query):
    """Open HTTP(S) addresses directly. Treat everything else as search text."""
    query = query.strip()
    if not query:
        return None
    search = "https://www.google.com/search?q=" + quote_plus(query)
    if any(char.isspace() for char in query) or "\\" in query:
        return search
    explicit = query.lower().startswith(("https://", "http://"))
    url = query if explicit else "https://" + query
    try:
        parsed = urlsplit(url)
        if not parsed.hostname or parsed.username is not None or parsed.port == 0:
            return search
        host = parsed.hostname.rstrip(".").encode("idna").decode("ascii")
    except ValueError:
        return search
    try:
        ipaddress.ip_address(host)
        return url
    except ValueError:
        pass
    labels = host.split(".")
    if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.I) for label in labels):
        return search
    if explicit or host == "localhost" or (len(labels) > 1 and not labels[-1].isdigit()):
        return url
    return search
