"""Local (seeded, deterministic) generation and Grok-assisted generation."""
from __future__ import annotations

import datetime as dt
import json
import random
import string
import uuid

from .checker import check_rows, check_value, coerce_row
from .grok_client import GrokClient, GrokError, extract_json
from .schema import FIELD_TYPES, SchemaError, public_schema, validate_schema

_FIRST = ["james", "mary", "john", "patricia", "robert", "jennifer", "michael", "linda", "david", "emily",
          "chris", "jessica", "daniel", "ashley", "kevin", "sarah", "brian", "amanda", "jose", "maria"]
_LAST = ["smith", "johnson", "williams", "brown", "jones", "garcia", "miller", "davis", "rodriguez",
         "martinez", "wilson", "anderson", "taylor", "thomas", "lee", "nguyen"]
_DOMAINS = ["example.com", "example.org", "example.net"]


class GenerationError(RuntimeError):
    pass


def _random_value(f: dict, rng: random.Random):
    t = f["type"]
    if f.get("null_rate") and rng.random() < f["null_rate"]:
        return None
    if t == "integer":
        return rng.randint(int(f["min"]), int(f["max"]))
    if t == "float":
        return round(rng.uniform(f["min"], f["max"]), int(f.get("decimals", 2)))
    if t == "boolean":
        return rng.random() < 0.5
    if t == "date":
        lo, hi = dt.date.fromisoformat(f["min"]), dt.date.fromisoformat(f["max"])
        return (lo + dt.timedelta(days=rng.randint(0, (hi - lo).days))).strftime(f.get("format", "%m/%d/%Y"))
    if t == "email":
        return f"{rng.choice(_FIRST)}.{rng.choice(_LAST)}{rng.randint(1, 999)}@{rng.choice(_DOMAINS)}"
    if t == "uuid":
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))
    if t == "category":
        return rng.choices(f["choices"], weights=f.get("weights"))[0]
    # string
    if f.get("examples"):
        return rng.choice(f["examples"])
    n = rng.randint(max(1, f["min_length"]), max(1, min(f["max_length"], 12)))
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(n))


def generate_local(schema: dict, n: int, seed: int | None = None, max_attempts: int = 50) -> list[dict]:
    """Generate n rows that satisfy all constraints, deterministically for a given seed."""
    schema = validate_schema(schema)
    for f in schema["fields"]:
        cap = f.get("_capacity")
        if f.get("unique") and cap is not None and cap < n:
            raise GenerationError(f"field {f['name']!r} is unique but only {cap} distinct values are possible for {n} rows")
        if f.get("unique") and f["type"] == "string" and f.get("examples") and len(set(f["examples"])) < n:
            raise GenerationError(f"field {f['name']!r} is unique but has only {len(set(f['examples']))} examples")
    rng = random.Random(seed)
    used: dict[str, set] = {f["name"]: set() for f in schema["fields"] if f.get("unique")}
    rows = []
    for _ in range(n):
        row = {}
        for f in schema["fields"]:
            for _attempt in range(max_attempts):
                v = _random_value(f, rng)
                if check_value(f, v) is not None:
                    continue
                if f["name"] not in used or v is None or v not in used[f["name"]]:
                    break
            else:
                if f["type"] == "integer" and f["name"] in used:  # dense fallback for tight unique ranges
                    free = [x for x in range(int(f["min"]), int(f["max"]) + 1) if x not in used[f["name"]]]
                    v = rng.choice(free)
                else:
                    raise GenerationError(
                        f"could not generate a valid value for {f['name']!r}; add 'examples' for patterned strings"
                    )
            if f["name"] in used and v is not None:
                used[f["name"]].add(v)
            row[f["name"]] = v
        rows.append(row)
    return rows


SCHEMA_SYSTEM = f"""You design schemas for synthetic tabular datasets. Return ONE JSON object:
{{"name": str, "description": str, "fields": [field, ...]}}
Each field: name (snake_case), type (one of {list(FIELD_TYPES)}), and optional constraints:
min/max (numbers, or ISO dates YYYY-MM-DD for date; dates are written as MM/DD/YYYY unless "format" is set), unique (bool), nullable (bool), null_rate (0-1),
choices + weights (category), decimals (float), format (date, strftime, default "%m/%d/%Y"), min_length/max_length/pattern (string),
examples (string: 10-30 realistic example values), description.
Pick realistic ranges and distributions with US conventions (USD amounts, miles,
Fahrenheit, US cities/states). Use only these keys."""

ROWS_SYSTEM = """You generate realistic synthetic data rows. Return a JSON object {"rows": [...]}
where each row has exactly the schema's fields and respects every constraint
(types, min/max, choices, uniqueness, nullability, date format). Make rows varied and plausible.
Never use real people's personal data; emails must use example.com/example.org domains."""


def schema_from_description(description: str, client: GrokClient | None = None, max_repairs: int = 1) -> dict:
    client = client or GrokClient()
    messages = [{"role": "system", "content": SCHEMA_SYSTEM}, {"role": "user", "content": description}]
    errors: list[str] = []
    for _ in range(max_repairs + 1):
        reply = client.chat(messages, temperature=0.3, json_mode=True)
        try:
            return public_schema(validate_schema(extract_json(reply)))
        except (SchemaError, GrokError) as exc:
            errors = exc.errors if isinstance(exc, SchemaError) else [str(exc)]
            messages += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": "Invalid schema: " + "; ".join(errors) + ". Return a corrected JSON object."}]
    raise SchemaError(["Grok did not return a valid schema"] + errors)


def generate_with_grok(schema: dict, n: int, client: GrokClient | None = None, batch_size: int = 25, max_rounds: int | None = None) -> tuple[list[dict], int]:
    """Ask Grok for rows in batches; keep only rows that pass every check. Returns (rows, rejected_count)."""
    schema = validate_schema(schema)
    client = client or GrokClient()
    max_rounds = max_rounds or (n // batch_size + 1) * 3
    kept: list[dict] = []
    rejected = 0
    for _ in range(max_rounds):
        if len(kept) >= n:
            break
        want = min(batch_size, n - len(kept))
        avoid = {f["name"]: [r[f["name"]] for r in kept][-200:] for f in schema["fields"] if f.get("unique")}
        prompt = {"schema": public_schema(schema), "count": want, "already_used_unique_values": avoid}
        reply = client.chat([{"role": "system", "content": ROWS_SYSTEM},
                             {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}], temperature=0.9, json_mode=True)
        try:
            data = extract_json(reply)
        except GrokError:
            continue
        batch = data.get("rows", []) if isinstance(data, dict) else data
        for row in batch if isinstance(batch, list) else []:
            if len(kept) >= n:
                break
            if any(p["row"] == len(kept) for p in check_rows(schema, kept + [row])):
                rejected += 1
                continue
            kept.append(coerce_row(schema, row))
    if len(kept) < n:
        raise GenerationError(f"only {len(kept)} of {n} rows passed the constraint checks ({rejected} rejected)")
    return kept, rejected
