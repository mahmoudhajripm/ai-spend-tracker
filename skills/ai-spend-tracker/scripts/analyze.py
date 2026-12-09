"""Totals per project and phase, provider and model, with confidence mix.

Attribution rules:
- phases are declared by the user: project, phase, start date, end date (inclusive)
- an event that already names a project (from the export) keeps it; its phase is set when
  a phase of that project covers the event's date
- an event with no project is attributed only when exactly one declared phase covers its
  date; zero or several matching phases leave it unattributed (never guessed)
- aggregated rows (a spend range summed in one row) are attributed only when the whole
  range falls inside one phase
"""
import csv
from datetime import date
from decimal import Decimal

from normalize import TOKEN_FIELDS, to_decimal  # noqa: F401

UNATTRIBUTED = None


def _day(iso):
    return date.fromisoformat(iso[:10])


def load_phases(path):
    phases, problems = [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            try:
                start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
            except (KeyError, ValueError):
                problems.append((number, "start and end must be YYYY-MM-DD"))
                continue
            if end < start or not row.get("project") or not row.get("phase"):
                problems.append((number, "needs project, phase and end on or after start"))
                continue
            phases.append({"project": row["project"], "phase": row["phase"], "start": start, "end": end})
    return phases, problems


def attribute(events, phases):
    """Return new event dicts with project and phase filled where the rules allow."""
    out = []
    for original in events:
        event = dict(original)
        if event.get("aggregated_period"):
            first, last = _day(event["aggregated_period"][0]), _day(event["aggregated_period"][1])
            matches = [p for p in phases if p["start"] <= first and last <= p["end"]]
        else:
            day = _day(event["timestamp_utc"])
            matches = [p for p in phases if p["start"] <= day <= p["end"]]
        if event.get("project"):
            same = [p for p in matches if p["project"] == event["project"]]
            if len(same) == 1:
                event["phase"] = same[0]["phase"]
        elif len(matches) == 1:
            event["project"], event["phase"] = matches[0]["project"], matches[0]["phase"]
        out.append(event)
    return out


def _bucket():
    return {"cost": Decimal(0), "events": 0, "unpriced_events": 0,
            "tokens": 0, "tokens_known": False,
            "cost_by_confidence": {}}


def _add(bucket, event):
    bucket["events"] += 1
    tokens = [event.get(f) for f in TOKEN_FIELDS if event.get(f) is not None]
    if tokens:
        bucket["tokens"] += sum(tokens)
        bucket["tokens_known"] = True
    if event["cost_amount"] is None:
        bucket["unpriced_events"] += 1
        return
    bucket["cost"] += event["cost_amount"]
    conf = event["cost_confidence"]
    bucket["cost_by_confidence"][conf] = bucket["cost_by_confidence"].get(conf, Decimal(0)) + event["cost_amount"]


def confidence_mix(bucket):
    """Share of priced spend per confidence level, as Decimal percentages."""
    total = bucket["cost"]
    if total == 0:
        return {}
    return {k: (v / total * 100) for k, v in bucket["cost_by_confidence"].items()}


def analyze(events, phases):
    attributed = attribute(events, phases)
    result = {"total": _bucket(), "by_provider": {}, "by_model": {}, "by_project": {},
              "by_phase": {}, "unattributed": _bucket(), "unpriced_models": {}}
    for event in attributed:
        _add(result["total"], event)
        _add(result["by_provider"].setdefault(event["provider"] or "unknown", _bucket()), event)
        _add(result["by_model"].setdefault(event["model"] or "unknown", _bucket()), event)
        if event.get("project"):
            _add(result["by_project"].setdefault(event["project"], _bucket()), event)
            if event.get("phase"):
                _add(result["by_phase"].setdefault((event["project"], event["phase"]), _bucket()), event)
        else:
            _add(result["unattributed"], event)
        if event["cost_amount"] is None:
            name = event["model"] or "unknown"
            result["unpriced_models"][name] = result["unpriced_models"].get(name, 0) + 1
    result["events"] = attributed
    return result
