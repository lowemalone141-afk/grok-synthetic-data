import json
from pathlib import Path

import pytest

from synthetic_data import cli
from synthetic_data.checker import check_rows
from synthetic_data.generator import GenerationError, generate_local, generate_with_grok, schema_from_description
from synthetic_data.grok_client import GrokClient, fake_transport
from synthetic_data.schema import validate_schema

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "subscriptions.schema.json"


def test_local_generation_valid_and_deterministic():
    schema = json.loads(EXAMPLE.read_text())
    a = generate_local(schema, 300, seed=42)
    assert generate_local(schema, 300, seed=42) == a
    assert check_rows(validate_schema(schema), a) == []
    assert len({r["customer_id"] for r in a}) == 300


def test_unique_capacity_checked():
    with pytest.raises(GenerationError, match="only 3 distinct"):
        generate_local({"fields": [{"name": "x", "type": "integer", "min": 1, "max": 3, "unique": True}]}, 5)


def test_tight_unique_range_filled():
    rows = generate_local({"fields": [{"name": "x", "type": "integer", "min": 1, "max": 50, "unique": True}]}, 50, seed=1)
    assert sorted(r["x"] for r in rows) == list(range(1, 51))


def test_grok_rows_filtered_by_checks():
    schema = {"fields": [{"name": "id", "type": "integer", "min": 1, "max": 100, "unique": True},
                         {"name": "tier", "type": "category", "choices": ["gold", "silver"]}]}
    batch1 = json.dumps({"rows": [{"id": 1, "tier": "gold"}, {"id": 1, "tier": "gold"}, {"id": 500, "tier": "gold"}, {"id": 2, "tier": "bronze"}]})
    batch2 = json.dumps({"rows": [{"id": 3, "tier": "silver"}, {"id": 4, "tier": "gold"}]})
    t = fake_transport([batch1, batch2])
    rows, rejected = generate_with_grok(schema, 3, GrokClient(api_key="k", transport=t), batch_size=10)
    assert [r["id"] for r in rows] == [1, 3, 4]
    assert rejected == 3
    assert json.loads(t.calls[1]["messages"][1]["content"])["already_used_unique_values"] == {"id": [1]}


def test_grok_gives_up():
    t = fake_transport(['{"rows": []}'])
    with pytest.raises(GenerationError):
        generate_with_grok({"fields": [{"name": "b", "type": "boolean"}]}, 2, GrokClient(api_key="k", transport=t), max_rounds=2)


def test_schema_from_description_repairs():
    t = fake_transport(['{"fields": [{"name": "a", "type": "money"}]}', '{"name": "x", "fields": [{"name": "a", "type": "float"}]}'])
    sch = schema_from_description("prices", GrokClient(api_key="k", transport=t))
    assert sch["fields"][0]["type"] == "float" and "_capacity" not in sch["fields"][0]


def test_cli_generate_and_check(tmp_path, capsys):
    out = tmp_path / "d.jsonl"
    assert cli.main(["generate", str(EXAMPLE), "-n", "50", "-o", str(out), "--seed", "7"]) == 0
    assert len(out.read_text().splitlines()) == 50
    csv_out = tmp_path / "d.csv"
    assert cli.main(["generate", str(EXAMPLE), "-n", "20", "-o", str(csv_out), "--seed", "7"]) == 0
    assert cli.main(["check", str(EXAMPLE), str(csv_out)]) == 0
    text = csv_out.read_text().splitlines()
    text[1] = text[1].replace(text[1].split(",")[0], "5", 1)
    csv_out.write_text("\n".join(text) + "\n")
    assert cli.main(["check", str(EXAMPLE), str(csv_out)]) == 1
    assert "customer_id" in capsys.readouterr().out
