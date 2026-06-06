#!/usr/bin/env python3
"""Schema validation script for Novel2Script output.

Usage:
    python scripts/check_schema.py output/script.yaml
"""

import json
import sys
from pathlib import Path

import jsonschema
import yaml


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/check_schema.py <script.yaml>")
        sys.exit(1)

    script_path = Path(sys.argv[1])
    schema_path = Path(__file__).parent.parent / "schemas" / "script_schema.json"

    if not script_path.exists():
        print(f"Error: {script_path} not found")
        sys.exit(1)

    if not schema_path.exists():
        print(f"Error: schema file not found at {schema_path}")
        sys.exit(1)

    # Load schema
    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)

    # Load script
    with open(script_path, "r", encoding="utf-8") as f:
        script = yaml.safe_load(f)

    # Validate
    validator = jsonschema.Draft7Validator(schema)
    errors = list(validator.iter_errors(script))

    if errors:
        print(f"Validation failed with {len(errors)} error(s):")
        for err in errors:
            path = " -> ".join(str(p) for p in err.absolute_path)
            print(f"  - {path}: {err.message}")
        sys.exit(1)
    else:
        print("Validation passed!")
        sys.exit(0)


if __name__ == "__main__":
    main()
