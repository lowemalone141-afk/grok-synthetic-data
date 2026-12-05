from __future__ import annotations

import csv
import json
from pathlib import Path


def write_rows(rows: list[dict], path: str, fields: list[str]) -> str:
    p = Path(path)
    if p.suffix.lower() in (".jsonl", ".ndjson"):
        with p.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    else:
        with p.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for r in rows:
                w.writerow({k: ("" if v is None else v) for k, v in r.items()})
    return str(p)


def read_rows(path: str) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() in (".jsonl", ".ndjson"):
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    with p.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))
