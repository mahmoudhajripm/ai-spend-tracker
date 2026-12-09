"""Importer for the Claude Team/Enterprise spend report CSV.

Documented by Anthropic: one row per person per model, spend summed across the whole
date range chosen for the export. Fields include the user's email, account UUID,
product, model, request count, prompt and completion tokens, and net and gross spend
in USD. Exact header names are not published, so headers are matched by alias and any
unrecognized column is reported. Because rows are summed over a range, the user must
say which period the export covers; events are marked as aggregated.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from normalize import make_event, to_decimal, to_int, to_utc_iso  # noqa: E402

ALIASES = {
    "email": ("email", "user email", "user_email", "user"),
    "model": ("model",),
    "product": ("product", "surface"),
    "input_tokens": ("prompt tokens", "prompt_tokens", "input tokens", "input_tokens"),
    "output_tokens": ("completion tokens", "completion_tokens", "output tokens", "output_tokens"),
    "net": ("net spend", "net spend (usd)", "net_spend_usd", "net_spend"),
    "gross": ("gross spend", "gross spend (usd)", "gross_spend_usd", "gross_spend"),
}


def read_file(path, period_start, period_end, source=None):
    """period_start and period_end are YYYY-MM-DD, supplied by the user."""
    source = source or os.path.basename(path)
    start, end = to_utc_iso(period_start), to_utc_iso(period_end)
    if start is None or end is None:
        raise ValueError("period_start and period_end are required (YYYY-MM-DD)")
    events, skipped = [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        lowered = {h.strip().lower(): h for h in (reader.fieldnames or [])}
        columns = {}
        for field, names in ALIASES.items():
            for name in names:
                if name in lowered:
                    columns[field] = lowered[name]
                    break
        if "model" not in columns or ("net" not in columns and "gross" not in columns):
            raise ValueError("not a recognized Claude spend CSV: need a model column and a spend column")
        spend_column = columns.get("net") or columns["gross"]
        unrecognized = [h for h in (reader.fieldnames or []) if h not in columns.values()]
        for number, row in enumerate(reader, start=2):
            amount = to_decimal(row.get(spend_column))
            if amount is None:
                skipped.append((number, "missing spend"))
                continue
            email = row.get(columns.get("email", ""), "") if "email" in columns else ""
            model = row.get(columns["model"])
            event = make_event(
                source, start, "anthropic", model,
                request_id="%s|%s|%s|%s" % (email, model, start, end),
                input_tokens=to_int(row.get(columns.get("input_tokens", ""))) if "input_tokens" in columns else None,
                output_tokens=to_int(row.get(columns.get("output_tokens", ""))) if "output_tokens" in columns else None,
                cost_amount=amount, currency="USD", cost_confidence="actual",
                employee=email or None,
            )
            event["aggregated_period"] = [start, end]
            events.append(event)
    report = {"source": source, "rows_read": len(events), "rows_skipped": len(skipped),
              "skipped": skipped, "mapped_columns": columns, "unrecognized_columns": unrecognized,
              "spend_column_used": spend_column}
    return events, report
