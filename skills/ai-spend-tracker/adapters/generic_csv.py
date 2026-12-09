"""Generic CSV importer. Maps any CSV to the event format using header aliases.

It reads what it can, reports what it skipped and why, and never guesses a value.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from normalize import make_event, to_decimal, to_int, to_utc_iso  # noqa: E402

ALIASES = {
    "timestamp": ("timestamp", "timestamp_utc", "date", "time", "created_at", "start_time"),
    "provider": ("provider", "vendor"),
    "model": ("model", "model_name"),
    "request_id": ("request_id", "id", "event_id"),
    "input_tokens": ("input_tokens", "prompt_tokens", "n_input_tokens"),
    "output_tokens": ("output_tokens", "completion_tokens", "n_output_tokens"),
    "cache_read_tokens": ("cache_read_tokens", "cached_tokens", "cache_read_input_tokens"),
    "cache_creation_tokens": ("cache_creation_tokens", "cache_creation_input_tokens"),
    "cost": ("cost", "cost_usd", "amount_usd", "spend_usd", "amount"),
    "project": ("project", "project_id", "project_name", "workspace", "workspace_id"),
    "department": ("department", "team"),
    "employee": ("employee", "user", "email", "user_email"),
    "agent": ("agent", "agent_name"),
    "task": ("task", "task_name"),
}


def _find_columns(headers):
    lowered = {h.strip().lower(): h for h in headers}
    mapping = {}
    for field, names in ALIASES.items():
        for name in names:
            if name in lowered:
                mapping[field] = lowered[name]
                break
    return mapping


def read_file(path, default_provider="", source=None):
    """Return (events, report). `report` lists rows read, skipped and unrecognized columns."""
    source = source or os.path.basename(path)
    events, skipped = [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = _find_columns(reader.fieldnames or [])
        unrecognized = [h for h in (reader.fieldnames or []) if h not in columns.values()]
        for number, row in enumerate(reader, start=2):
            def get(field):
                column = columns.get(field)
                return row.get(column) if column else None

            timestamp = to_utc_iso(get("timestamp"))
            if timestamp is None:
                skipped.append((number, "missing or unreadable timestamp"))
                continue
            cost = to_decimal(get("cost"))
            event = make_event(
                source, timestamp, get("provider") or default_provider, get("model"),
                request_id=get("request_id"),
                input_tokens=to_int(get("input_tokens")),
                output_tokens=to_int(get("output_tokens")),
                cache_read_tokens=to_int(get("cache_read_tokens")),
                cache_creation_tokens=to_int(get("cache_creation_tokens")),
                cost_amount=cost, currency="USD" if cost is not None else None,
                cost_confidence="actual" if cost is not None else None,
                project=get("project"), department=get("department"),
                employee=get("employee"), agent=get("agent"), task=get("task"),
            )
            events.append(event)
    report = {
        "source": source, "rows_read": len(events), "rows_skipped": len(skipped),
        "skipped": skipped, "mapped_columns": columns, "unrecognized_columns": unrecognized,
    }
    return events, report
