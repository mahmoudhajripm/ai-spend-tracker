"""Budget warning and estimate for planned work.

Budget warning: spend so far per project, a straight-line forecast from the project's
first event to the as-of date, and the day the limit would be reached at that rate.
Estimate for planned work: a low, likely and high range from the user's own past
phases, using cost and tokens per day. With fewer than three past phases the skill
says there is too little history instead of giving a number.
"""
import csv
import json
from datetime import date, timedelta
from decimal import Decimal

from normalize import to_decimal

MIN_PHASES_FOR_ESTIMATE = 3


def load_budgets(path):
    """JSON: {"Project name": {"limit_usd": "500.00"}}. Returns {project: Decimal}."""
    with open(path, encoding="utf-8") as handle:
        raw = json.load(handle)
    budgets = {}
    for project, spec in raw.items():
        limit = to_decimal(spec.get("limit_usd")) if isinstance(spec, dict) else None
        if limit is not None and limit > 0:
            budgets[project] = limit
    return budgets


def budget_warnings(result, budgets, as_of):
    """One row per budgeted project. status: over, on_track_to_exceed, ok, no_data."""
    rows = []
    events = result["events"]
    for project, limit in budgets.items():
        mine = [e for e in events if e.get("project") == project and e["cost_amount"] is not None]
        if not mine:
            rows.append({"project": project, "limit": limit, "spent": Decimal(0), "status": "no_data",
                         "days_elapsed": 0, "projected_day": None})
            continue
        spent = sum((e["cost_amount"] for e in mine), Decimal(0))
        first = min(date.fromisoformat(e["timestamp_utc"][:10]) for e in mine)
        days = max((as_of - first).days + 1, 1)
        row = {"project": project, "limit": limit, "spent": spent, "days_elapsed": days,
               "projected_day": None}
        if spent >= limit:
            row["status"] = "over"
        else:
            daily = spent / Decimal(days)
            if daily > 0:
                remaining_days = int((limit - spent) / daily)
                row["projected_day"] = days + remaining_days
                row["projected_date"] = first + timedelta(days=days + remaining_days - 1)
            row["status"] = "ok"
        rows.append(row)
    return rows


def estimate_planned_work(result, phases, planned_days):
    """Range for a planned phase of `planned_days` days, from past phases with priced events.

    Returns {"status": "ok", "low", "likely", "high", "based_on"} or {"status": "too_little_history"}.
    """
    rates = []
    for phase in phases:
        bucket = result["by_phase"].get((phase["project"], phase["phase"]))
        if not bucket or bucket["cost"] <= 0:
            continue
        days = (phase["end"] - phase["start"]).days + 1
        rates.append((bucket["cost"] / Decimal(days), bucket["tokens"] / days if bucket["tokens_known"] else None))
    if len(rates) < MIN_PHASES_FOR_ESTIMATE:
        return {"status": "too_little_history", "phases_found": len(rates),
                "phases_needed": MIN_PHASES_FOR_ESTIMATE}
    costs = sorted(r[0] for r in rates)
    middle = costs[len(costs) // 2] if len(costs) % 2 else (costs[len(costs) // 2 - 1] + costs[len(costs) // 2]) / 2
    days = Decimal(planned_days)
    estimate = {"status": "ok", "based_on": len(rates), "planned_days": planned_days,
                "low": costs[0] * days, "likely": middle * days, "high": costs[-1] * days}
    token_rates = sorted(r[1] for r in rates if r[1] is not None)
    if len(token_rates) == len(rates):
        mid_t = token_rates[len(token_rates) // 2]
        estimate["tokens"] = {"low": int(token_rates[0] * planned_days), "likely": int(mid_t * planned_days),
                              "high": int(token_rates[-1] * planned_days)}
    return estimate
