"""Importer for the Anthropic Admin API cost report (saved as JSON by the user).

Documented shape: data[] buckets with starting_at, and results[] with amount,
currency, description, workspace_id, cost_type. The amount is a decimal string in
cents ("123.45" in USD is $1.23), so it is converted to dollars here.
Checked against the public docs on 2026-12-09; re-check before each release.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from normalize import cents_to_dollars, make_event, to_utc_iso  # noqa: E402


def read_file(path, source=None):
    source = source or os.path.basename(path)
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    events, skipped = [], []
    for bucket in payload.get("data", []):
        timestamp = to_utc_iso(bucket.get("starting_at"))
        for index, result in enumerate(bucket.get("results", [])):
            currency = result.get("currency")
            amount = cents_to_dollars(result.get("amount"))
            if timestamp is None or amount is None:
                skipped.append((bucket.get("starting_at"), "missing timestamp or amount"))
                continue
            if currency != "USD":
                skipped.append((bucket.get("starting_at"), "unsupported currency: %s" % currency))
                continue
            description = result.get("description") or result.get("cost_type") or ""
            events.append(make_event(
                source, timestamp, "anthropic", description,
                request_id="%s|%s|%s" % (bucket.get("starting_at"), result.get("workspace_id"), description),
                cost_amount=amount, currency="USD", cost_confidence="actual",
                project=result.get("workspace_id"),
            ))
    report = {"source": source, "rows_read": len(events), "rows_skipped": len(skipped),
              "skipped": skipped, "mapped_columns": {}, "unrecognized_columns": []}
    return events, report
