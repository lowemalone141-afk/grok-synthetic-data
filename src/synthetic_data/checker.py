"""Constraint checks for generated (or any) rows against a schema."""
from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _is_null(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def coerce_value(field: dict, v: Any) -> Any:
    """Coerce CSV strings to the field's Python type. Raises ValueError on failure."""
    if _is_null(v):
        return None
    t = field["type"]
    if t == "integer":
        if isinstance(v, bool):
            raise ValueError("boolean is not an integer")
        f = float(v)
        if not f.is_integer():
            raise ValueError("not an integer")
        return int(f)
    if t == "float":
        if isinstance(v, bool):
            raise ValueError("boolean is not a float")
        return float(v)
    if t == "boolean":
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no"):
            return False
        raise ValueError("not a boolean")
    if t == "date":
        fmt = field.get("format", "%m/%d/%Y")
        return dt.datetime.strptime(str(v).strip(), fmt).date().strftime(fmt)
    return str(v)


def coerce_row(schema: dict, row: dict) -> dict:
    return {f["name"]: coerce_value(f, row.get(f["name"])) for f in schema["fields"]}


def check_value(field: dict, v: Any) -> str | None:
    """Return a violation message, or None if the value satisfies the field."""
    if _is_null(v):
        return None if field.get("nullable") else "null not allowed"
    try:
        v = coerce_value(field, v)
    except (ValueError, TypeError) as exc:
        return f"wrong type for {field['type']}: {exc}"
    t = field["type"]
    if t in ("integer", "float"):
        if v < field["min"] or v > field["max"]:
            return f"{v} outside [{field['min']}, {field['max']}]"
    elif t == "date":
        d = dt.datetime.strptime(v, field.get("format", "%m/%d/%Y")).date()
        if not dt.date.fromisoformat(field["min"]) <= d <= dt.date.fromisoformat(field["max"]):
            return f"{v} outside [{field['min']}, {field['max']}]"
    elif t == "category":
        if v not in [str(c) for c in field["choices"]] and v not in field["choices"]:
            return f"{v!r} not in choices"
    elif t == "email":
        if not EMAIL_RE.match(v):
            return f"{v!r} is not a valid email"
    elif t == "uuid":
        try:
            uuid.UUID(v)
        except ValueError:
            return f"{v!r} is not a UUID"
    elif t == "string":
        if not field["min_length"] <= len(v) <= field["max_length"]:
            return f"length {len(v)} outside [{field['min_length']}, {field['max_length']}]"
        if field.get("pattern") and not re.fullmatch(field["pattern"], v):
            return f"{v!r} does not match pattern"
    return None


def check_rows(schema: dict, rows: list[dict]) -> list[dict]:
    """Return a list of violations: {row, field, problem}. Includes uniqueness and missing/extra fields."""
    problems: list[dict] = []
    names = [f["name"] for f in schema["fields"]]
    seen: dict[str, set] = {f["name"]: set() for f in schema["fields"] if f.get("unique")}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            problems.append({"row": i, "field": None, "problem": "row is not an object"})
            continue
        for extra in set(row) - set(names):
            problems.append({"row": i, "field": extra, "problem": "unexpected field"})
        for f in schema["fields"]:
            if f["name"] not in row:
                problems.append({"row": i, "field": f["name"], "problem": "missing field"})
                continue
            msg = check_value(f, row[f["name"]])
            if msg:
                problems.append({"row": i, "field": f["name"], "problem": msg})
                continue
            if f["name"] in seen and not _is_null(row[f["name"]]):
                key = coerce_value(f, row[f["name"]])
                if key in seen[f["name"]]:
                    problems.append({"row": i, "field": f["name"], "problem": f"duplicate value {key!r}"})
                seen[f["name"]].add(key)
    return problems
