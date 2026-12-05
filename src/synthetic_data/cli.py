from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from .checker import check_rows
from .generator import GenerationError, generate_local, generate_with_grok, schema_from_description
from .grok_client import GrokError
from .io import read_rows, write_rows
from .schema import SchemaError, validate_schema


def _load_schema(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return validate_schema(json.load(fh))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="grok-synth", description="Synthetic data from a description or schema, with constraint checks.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("schema", help="describe a dataset in English, get a schema JSON from Grok")
    s.add_argument("description")
    s.add_argument("-o", "--output", default="schema.json")
    g = sub.add_parser("generate", help="generate rows from a schema")
    g.add_argument("schema")
    g.add_argument("-n", "--rows", type=int, default=100)
    g.add_argument("-o", "--output", default="data.csv", help=".csv or .jsonl")
    g.add_argument("--mode", choices=["local", "grok"], default="local", help="local = fast seeded generator, grok = realistic rows from Grok")
    g.add_argument("--seed", type=int)
    g.add_argument("--batch-size", type=int, default=25)
    c = sub.add_parser("check", help="check an existing CSV/JSONL against a schema")
    c.add_argument("schema")
    c.add_argument("data")
    c.add_argument("--show", type=int, default=10, help="how many violations to print")
    a = p.parse_args(argv)

    try:
        if a.cmd == "schema":
            sch = schema_from_description(a.description)
            with open(a.output, "w", encoding="utf-8") as fh:
                json.dump(sch, fh, indent=2, ensure_ascii=False)
            print(f"Schema with {len(sch['fields'])} fields written to {a.output}")
            return 0
        schema = _load_schema(a.schema)
        if a.cmd == "generate":
            if a.mode == "local":
                rows, rejected = generate_local(schema, a.rows, seed=a.seed), 0
            else:
                rows, rejected = generate_with_grok(schema, a.rows, batch_size=a.batch_size)
            problems = check_rows(schema, rows)
            if problems:  # pragma: no cover - generator guarantees validity
                print(f"error: generated data failed {len(problems)} checks", file=sys.stderr)
                return 1
            write_rows(rows, a.output, [f["name"] for f in schema["fields"]])
            extra = f" ({rejected} Grok rows rejected by checks)" if a.mode == "grok" else ""
            print(f"{len(rows)} rows written to {a.output}; all constraint checks passed{extra}")
            return 0
        rows = read_rows(a.data)
        problems = check_rows(schema, rows)
        if not problems:
            print(f"OK: {len(rows)} rows satisfy every constraint")
            return 0
        by_field = Counter(pr["field"] for pr in problems)
        print(f"FAIL: {len(problems)} violations in {len(rows)} rows")
        for field, cnt in by_field.most_common():
            print(f"  {field}: {cnt}")
        for pr in problems[: a.show]:
            print(f"  row {pr['row'] + 1}, {pr['field']}: {pr['problem']}")
        return 1
    except SchemaError as exc:
        print("invalid schema:\n  - " + "\n  - ".join(exc.errors), file=sys.stderr)
        return 2
    except (GrokError, GenerationError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
