"""grok-synthetic-data: schema-driven synthetic data with strict constraint checks."""
from .schema import FIELD_TYPES, SchemaError, validate_schema
from .checker import check_rows, coerce_row
from .generator import generate_local, generate_with_grok, schema_from_description
from .io import read_rows, write_rows

__all__ = ["FIELD_TYPES", "SchemaError", "validate_schema", "check_rows", "coerce_row",
           "generate_local", "generate_with_grok", "schema_from_description", "read_rows", "write_rows"]
__version__ = "0.1.0"
