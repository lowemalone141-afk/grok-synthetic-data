"""Schema format and validation.

Example::

    {"name": "customers", "fields": [
        {"name": "id", "type": "integer", "min": 1, "unique": true},
        {"name": "plan", "type": "category", "choices": ["free", "pro"], "weights": [0.8, 0.2]},
        {"name": "joined", "type": "date", "min": "2025-01-01", "max": "2026-12-31"}  # output as MM/DD/YYYY
    ]}
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

FIELD_TYPES = ("integer", "float", "string", "boolean", "date", "email", "category", "uuid")
FIELD_KEYS = {"name", "type", "min", "max", "unique", "nullable", "null_rate", "choices", "weights",
              "decimals", "min_length", "max_length", "pattern", "examples", "description", "format"}
DEFAULT_DATE_FORMAT = "%m/%d/%Y"  # US style; min/max in the schema are always ISO (YYYY-MM-DD)


class SchemaError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _date(v: Any) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError:
        return None


def validate_schema(schema: Any) -> dict:
    errors: list[str] = []
    if not isinstance(schema, dict) or not isinstance(schema.get("fields"), list) or not schema["fields"]:
        raise SchemaError(["schema must be an object with a non-empty 'fields' list"])
    seen: set[str] = set()
    fields = []
    for i, f in enumerate(schema["fields"]):
        where = f"fields[{i}]"
        if not isinstance(f, dict) or not f.get("name"):
            errors.append(f"{where}: needs a name")
            continue
        name = str(f["name"])
        where = f"field {name!r}"
        if name in seen:
            errors.append(f"{where}: duplicate field name")
        seen.add(name)
        t = f.get("type")
        if t not in FIELD_TYPES:
            errors.append(f"{where}: type must be one of {list(FIELD_TYPES)}, got {t!r}")
            continue
        extra = {k for k in f if not str(k).startswith("_")} - FIELD_KEYS
        if extra:
            errors.append(f"{where}: unknown keys {sorted(extra)}")
        g = dict(f)
        g.setdefault("unique", False)
        g.setdefault("nullable", False)
        g.setdefault("null_rate", 0.1 if g["nullable"] else 0.0)
        if not 0 <= float(g["null_rate"]) < 1:
            errors.append(f"{where}: null_rate must be in [0, 1)")
        if t in ("integer", "float"):
            for k in ("min", "max"):
                if k in g and not isinstance(g[k], (int, float)):
                    errors.append(f"{where}: {k} must be a number")
            g.setdefault("min", 0)
            g.setdefault("max", 1000 if t == "integer" else 1.0)
            if t == "float":
                g.setdefault("decimals", 2)
        if t == "date":
            g.setdefault("min", "2020-01-01")
            g.setdefault("max", "2026-12-31")
            g.setdefault("format", DEFAULT_DATE_FORMAT)
            if _date(g["min"]) is None or _date(g["max"]) is None:
                errors.append(f"{where}: min/max must be ISO dates (YYYY-MM-DD)")
            try:
                if dt.datetime.strptime(dt.date(2026, 1, 31).strftime(g["format"]), g["format"]).date() != dt.date(2026, 1, 31):
                    raise ValueError
            except (ValueError, TypeError):
                errors.append(f"{where}: format must be a round-trippable strftime pattern like %m/%d/%Y")
        if t in ("integer", "float", "date") and "min" in g and "max" in g:
            lo, hi = (_date(g["min"]), _date(g["max"])) if t == "date" else (g["min"], g["max"])
            if lo is not None and hi is not None and isinstance(lo, type(hi)) and lo > hi:
                errors.append(f"{where}: min is greater than max")
        if t == "integer" and g["unique"] and isinstance(g["min"], int) and isinstance(g["max"], int):
            g["_capacity"] = g["max"] - g["min"] + 1
        if t == "category":
            ch = g.get("choices")
            if not isinstance(ch, list) or not ch:
                errors.append(f"{where}: category needs a non-empty choices list")
            elif "weights" in g and (not isinstance(g["weights"], list) or len(g["weights"]) != len(ch) or any(w < 0 for w in g["weights"])):
                errors.append(f"{where}: weights must be non-negative and match choices")
            elif g["unique"]:
                g["_capacity"] = len(ch)
        if t == "string":
            g.setdefault("min_length", 0)
            g.setdefault("max_length", 64)
            if "pattern" in g:
                try:
                    re.compile(g["pattern"])
                except re.error as exc:
                    errors.append(f"{where}: invalid pattern ({exc})")
            if "examples" in g and not (isinstance(g["examples"], list) and all(isinstance(e, str) for e in g["examples"])):
                errors.append(f"{where}: examples must be a list of strings")
        if t == "boolean":
            g["unique"] = False
        fields.append(g)
    if errors:
        raise SchemaError(errors)
    return {"name": schema.get("name", "dataset"), "description": schema.get("description", ""), "fields": fields}


def public_schema(schema: dict) -> dict:
    """Schema without internal helper keys (for saving / prompting)."""
    return {**schema, "fields": [{k: v for k, v in f.items() if not k.startswith("_")} for f in schema["fields"]]}
