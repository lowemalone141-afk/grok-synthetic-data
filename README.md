# grok-synthetic-data

**Describe a dataset in plain English. Grok designs a typed schema with realistic constraints, and `grok-synth` generates synthetic rows that are checked against every constraint (types, ranges, choices, patterns, uniqueness, nullability) before they are written to CSV or JSONL.**

Useful for demo databases, test fixtures, load tests, dashboards and teaching material, without touching real personal data.

## Features

- **Description → schema** with Grok (`grok-synth schema "..."`), validated locally with automatic repair on errors.
- **Two generation modes**
  - `local`: fast, seeded and fully deterministic. No API call, so it works offline and in CI.
  - `grok`: realistic rows written by Grok in batches. Every row is checked, and rows that break a rule are thrown away and replaced.
- **Constraint checker** for any CSV/JSONL (`grok-synth check`), including your own data.
- Field types: `integer`, `float`, `string`, `boolean`, `date`, `email`, `category`, `uuid`.
- **US defaults**: dates are written as `MM/DD/YYYY` (change per field with `"format": "%Y-%m-%d"`), and Grok-designed schemas use USD, miles, Fahrenheit and US cities.
- Constraints: `min`/`max`, `unique`, `nullable` + `null_rate`, `choices` + `weights`, `decimals`, `min_length`/`max_length`, `pattern`, `examples`.
- **Capacity checks**: asking for 500 unique values from a range of 100 fails fast with a clear message.
- Output as **CSV** or **JSONL** (picked from the file extension).

## Quick start

```bash
git clone https://github.com/lowemalone141-afk/grok-synthetic-data
cd grok-synthetic-data
pip install -e .

# No key needed: generate from the bundled schema
grok-synth generate examples/subscriptions.schema.json -n 1000 -o subs.csv --seed 1
# 1000 rows written to subs.csv; all constraint checks passed

# With Grok
export XAI_API_KEY="your-xai-key"
grok-synth schema "orders for a bike shop in Austin, TX: order id, customer email, model, frame size in inches, price in USD, delivery distance in miles, order date in 2026, gift wrap yes/no" -o bikes.json
grok-synth generate bikes.json -n 200 --mode grok -o bikes.jsonl
```

Sample output (`examples/sample.csv`, local mode, seed 1):

```
customer_id,email,city,plan,monthly_fee_usd,signup_date,auto_renew,referral_code
240891,jose.williams262@example.com,"Atlanta, GA",standard,14.55,02/16/2026,False,
129724,daniel.thomas623@example.com,"Atlanta, GA",basic,19.82,07/28/2024,False,
126681,amanda.smith962@example.org,"Houston, TX",premium,18.6,03/30/2025,False,hlhvhyoj
```

## Schema format

```json
{
  "name": "subscriptions",
  "fields": [
    {"name": "customer_id", "type": "integer", "min": 100000, "max": 999999, "unique": true},
    {"name": "email", "type": "email", "unique": true},
    {"name": "city", "type": "string", "examples": ["New York, NY", "Chicago, IL", "Seattle, WA"]},
    {"name": "plan", "type": "category", "choices": ["basic", "standard", "premium"], "weights": [0.5, 0.35, 0.15]},
    {"name": "monthly_fee_usd", "type": "float", "min": 6.99, "max": 22.99, "decimals": 2},
    {"name": "signup_date", "type": "date", "min": "2024-01-01", "max": "2026-11-30"},
    {"name": "referral_code", "type": "string", "pattern": "[a-z]{4,8}", "nullable": true, "null_rate": 0.3}
  ]
}
```

Date `min`/`max` are always given as ISO dates in the schema. Generated values use the field's `format` (default `%m/%d/%Y`), and `check` expects that same format.

Schema mistakes are all reported together:

```
invalid schema:
  - field 'a': type must be one of ['integer', 'float', 'string', 'boolean', 'date', 'email', 'category', 'uuid'], got 'money'
  - field 'b': min is greater than max
  - field 'c': category needs a non-empty choices list
```

## Checking data

Illustrative run against an exported file (your counts will differ):

```bash
$ grok-synth check examples/subscriptions.schema.json customers_export.csv
FAIL: 3 violations in 1200 rows
  customer_id: 2
  plan: 1
  row 14, customer_id: duplicate value 482913
  row 87, customer_id: 12 outside [100000, 999999]
  row 301, plan: 'enterprise' not in choices
```

The exit code is `1` when there are violations, so the check can gate a CI job.

## Commands

| Command | Description |
|---|---|
| `grok-synth schema "<description>" -o schema.json` | Grok designs a schema |
| `grok-synth generate schema.json -n N -o out.csv\|out.jsonl [--mode local\|grok] [--seed S] [--batch-size B]` | Generate rows |
| `grok-synth check schema.json data.csv\|data.jsonl [--show K]` | Validate existing data |

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `XAI_API_KEY` | (needed for `schema` and `--mode grok`) | xAI API key, read from the environment only |
| `GROK_MODEL` | `grok-4` | Model name |
| `XAI_BASE_URL` | `https://api.x.ai/v1` | API endpoint |

In Grok mode, the prompt tells the model to use only `example.com`/`example.org` email domains and never real people's data.

## Running tests

```bash
pip install -e ".[dev]"
pytest -q
```

No network or key is needed. The Grok client uses a stub transport in tests. The package itself has no runtime dependencies beyond the Python standard library.

## Built with the xAI Grok API

Schema design and realistic row generation use Grok through the OpenAI-compatible chat completions API at `https://api.x.ai/v1`.

## License

MIT © 2026 Lowe Malone
