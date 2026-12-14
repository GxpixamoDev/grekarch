"""Local search and capture for GreakArch Spotlight."""
import ast
from dataclasses import dataclass
from datetime import datetime
import fcntl
import math
import operator
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET


@dataclass
class Result:
    title: str
    detail: str
    icon: object
    kind: str
    value: object
    keywords: str = ""


ACTIONS = [
    Result("Settings", "Desktop settings", "preferences-system-symbolic", "desktop", "settings", "preferences sound display"),
    Result("Wallpapers", "Choose a wallpaper and palette", "preferences-desktop-wallpaper-symbolic", "desktop", "wallpaper", "background theme colors"),
    Result("Calculator", "Calculate or convert units", "accessories-calculator-symbolic", "fill", "= ", "math conversion"),
    Result("Quick Note", "Save a line to Documents", "document-edit-symbolic", "fill", "note ", "write memo capture"),
    Result("Open Notes", "Read your saved quick notes", "text-x-generic-symbolic", "notes", None),
    Result("Screen Recorder", "Recording and replay controls", "camera-video-symbolic", "desktop", "recorder"),
    Result("Take a Screenshot", "Select a screen region", "camera-photo-symbolic", "desktop", "screenshot"),
]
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


def recent_files(bookmarks):
    try:
        entries = ET.parse(bookmarks).getroot().findall("bookmark")
    except (OSError, ET.ParseError):
        return []
    rows = []
    for entry in sorted(entries, key=lambda e: e.get("modified", ""), reverse=True):
        if entry.find(".//{http://www.freedesktop.org/standards/desktop-bookmarks}private") is not None:
            continue
        try:
            uri = urlsplit(entry.get("href", ""))
        except ValueError:
            continue
        if uri.scheme != "file" or uri.netloc not in ("", "localhost"):
            continue
        path = Path(unquote(uri.path))
        if not path.is_absolute() or "\x00" in str(path) or any(s.startswith(".") for s in path.parts):
            continue
        rows.append(Result(path.name or "/", f"Recent file · {path.parent}", "document-open-recent-symbolic", "file", path))
        if len(rows) == 50:
            break
    return rows


def results(query, catalog):
    text = query.strip()
    if not text:
        return ACTIONS[:4]
    if query.lstrip().casefold().startswith("note "):
        body = query.lstrip()[5:].strip()
        return [Result(body, "Quick Note · Save to Documents", "document-edit-symbolic", "note", body)] if body else []
    answer = calculate(text)
    if answer is not None:
        return [Result(answer, "Calculator · Copy result", "accessories-calculator-symbolic", "copy", answer)]
    if text.startswith("="):
        return []
    if text.startswith(("/", "~/")):
        path = Path(text).expanduser()
        return [Result(path.name or "/", str(path), "document-open-symbolic", "file", path)] if path.exists() else []
    words = text.casefold().split()
    ranked = []
    for row in catalog:
        title = row.title.casefold()
        fields = " ".join((title, row.detail.casefold(), row.keywords.casefold()))
        if all(word in fields for word in words):
            rank = (title != text.casefold(), not title.startswith(text.casefold()), not all(w in title for w in words))
            ranked.append((rank, row))
    return [row for _, row in sorted(ranked, key=lambda pair: pair[0])[:30]]


def save_note(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600), "a", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        if not os.fstat(stream.fileno()).st_size:
            stream.write("# Quick Notes\n\n")
        stream.write(f"- {datetime.now():%Y-%m-%d %H:%M} · {body}\n")
        stream.flush()
