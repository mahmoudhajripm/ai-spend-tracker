#!/usr/bin/env python3
"""Write or update the user's dated price table.

The agent calls this after the user has given prices (typed, pasted, or confirmed after
the agent read them from the provider's official pricing page). The table records the
date and the source so the report can show both.

Example:
  python scripts/set_prices.py --path pricing.json --source https://example.com/pricing \
      --models '{"model-a": {"input_per_mtok": "3", "output_per_mtok": "15"}}'

Prices are USD per million tokens. Allowed rate fields: input_per_mtok, output_per_mtok,
cache_read_per_mtok, cache_creation_per_mtok. Anything else is refused.
"""
import argparse
import json
import os
import sys
from datetime import date
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from normalize import to_decimal  # noqa: E402

RATE_FIELDS = ("input_per_mtok", "output_per_mtok", "cache_read_per_mtok", "cache_creation_per_mtok")


def validate_models(models):
    """Return {model: {rate: str}} or raise ValueError naming the problem."""
    if not isinstance(models, dict) or not models:
        raise ValueError("models must be a non-empty JSON object")
    clean = {}
    for name, rates in models.items():
        if not str(name).strip() or not isinstance(rates, dict) or not rates:
            raise ValueError("model %r needs a name and at least one rate" % name)
        clean[name] = {}
        for field, value in rates.items():
            if field not in RATE_FIELDS:
                raise ValueError("model %r: unknown rate field %r" % (name, field))
            amount = to_decimal(value)
            if amount is None or amount < 0:
                raise ValueError("model %r: %s must be a non-negative number, got %r" % (name, field, value))
            clean[name][field] = str(amount)
    return clean


def update_table(path, models, source, as_of):
    table = {"as_of": None, "models": {}}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            table = json.load(handle)
    table.setdefault("models", {}).update(validate_models(models))
    table["as_of"] = as_of.isoformat()
    table["source"] = source
    table.pop("note", None)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(table, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return table


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--path", required=True, help="the user's pricing.json (created if missing)")
    p.add_argument("--models", required=True, help="JSON object of model -> rates")
    p.add_argument("--source", required=True, help="where the prices came from (URL, or 'typed by the user')")
    p.add_argument("--as-of", help="date the prices were read, YYYY-MM-DD (default: today)")
    args = p.parse_args(argv)
    try:
        models = json.loads(args.models)
        table = update_table(args.path, models, args.source, date.fromisoformat(args.as_of) if args.as_of else date.today())
    except (ValueError, json.JSONDecodeError) as problem:
        print("set_prices: %s" % problem, file=sys.stderr)
        return 2
    print("saved %d models to %s (as of %s, source: %s)" % (len(table["models"]), args.path, table["as_of"], table["source"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
