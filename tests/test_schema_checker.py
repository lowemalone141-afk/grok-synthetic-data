import pytest

from synthetic_data.checker import check_rows, coerce_row
from synthetic_data.schema import SchemaError, validate_schema

SCHEMA = validate_schema({"fields": [
    {"name": "id", "type": "integer", "min": 1, "max": 10, "unique": True},
    {"name": "score", "type": "float", "min": 0, "max": 1},
    {"name": "plan", "type": "category", "choices": ["a", "b"]},
    {"name": "day", "type": "date", "min": "2026-01-01", "max": "2026-01-31"},
    {"name": "mail", "type": "email", "nullable": True},
    {"name": "code", "type": "string", "pattern": "[A-Z]{3}", "min_length": 3, "max_length": 3},
]})


def good(i=1):
    return {"id": i, "score": 0.5, "plan": "a", "day": "01/15/2026", "mail": "x@example.com", "code": "ABC"}


def test_valid_rows_pass():
    assert check_rows(SCHEMA, [good(1), good(2)]) == []


def test_each_constraint_detected():
    bad = {"id": 11, "score": "high", "plan": "c", "day": "02/01/2026", "mail": "nope", "code": "abc"}
    fields = {p["field"] for p in check_rows(SCHEMA, [bad])}
    assert fields == {"id", "score", "plan", "day", "mail", "code"}


def test_uniqueness_and_missing_and_extra():
    r = good(1)
    r2 = dict(good(1), extra=1)
    del r2["plan"]
    probs = check_rows(SCHEMA, [r, r2])
    kinds = {p["problem"].split()[0] for p in probs}
    assert {"duplicate", "missing", "unexpected"} <= kinds


def test_nullable_and_csv_strings():
    r = {k: str(v) for k, v in good(3).items()}
    r["mail"] = ""
    assert check_rows(SCHEMA, [r]) == []
    assert coerce_row(SCHEMA, r)["id"] == 3 and coerce_row(SCHEMA, r)["mail"] is None
    r["code"] = ""
    assert check_rows(SCHEMA, [r])[0]["problem"] == "null not allowed"


def test_date_format_option():
    iso = validate_schema({"fields": [{"name": "d", "type": "date", "min": "2026-01-01", "max": "2026-12-31", "format": "%Y-%m-%d"}]})
    assert check_rows(iso, [{"d": "2026-05-01"}]) == []
    assert "wrong type" in check_rows(iso, [{"d": "05/01/2026"}])[0]["problem"]
    assert "wrong type" in check_rows(SCHEMA, [dict(good(), day="2026-01-15")])[0]["problem"]


def test_schema_errors_collected():
    with pytest.raises(SchemaError) as e:
        validate_schema({"fields": [
            {"name": "a", "type": "money"},
            {"name": "b", "type": "integer", "min": 5, "max": 1},
            {"name": "c", "type": "category"},
            {"name": "c", "type": "date", "min": "yesterday"},
            {"name": "d", "type": "string", "pattern": "("},
            {"name": "e", "type": "date", "format": "%m"},
        ]})
    assert len(e.value.errors) == 7


def test_empty_schema():
    with pytest.raises(SchemaError):
        validate_schema({"fields": []})
