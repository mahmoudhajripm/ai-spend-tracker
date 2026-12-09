"""Subscriptions file importer.

CSV columns: tool, price, period (monthly or yearly), currency, seats, department, renewal_date.
Everything here is manual entry, so every figure is labeled 'estimated'.
Price is the price per seat per period; the monthly equivalent is price * seats
(divided by 12 for yearly plans). Only USD is totaled; other currencies are listed
as 'not converted' because no dated exchange rate was supplied.
"""
import csv
from decimal import Decimal

from normalize import to_decimal, to_int


def read_subscriptions(path):
    rows, problems = [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            price = to_decimal(row.get("price"))
            period = row.get("period", "").lower()
            if price is None or period not in ("monthly", "yearly"):
                problems.append((number, "needs a numeric price and a period of monthly or yearly"))
                continue
            seats = to_int(row.get("seats")) or 1
            monthly = price * seats if period == "monthly" else price * seats / Decimal(12)
            rows.append({
                "tool": row.get("tool", ""), "currency": (row.get("currency") or "USD").upper(),
                "seats": seats, "department": row.get("department") or None,
                "renewal_date": row.get("renewal_date") or None,
                "monthly_cost": monthly, "confidence": "estimated",
            })
    return rows, problems


def summarize(rows):
    """Total per currency, plus a 'worth reviewing' list of tools that appear more than once."""
    totals = {}
    for row in rows:
        totals[row["currency"]] = totals.get(row["currency"], Decimal(0)) + row["monthly_cost"]
    by_tool = {}
    for row in rows:
        by_tool.setdefault(row["tool"].lower(), []).append(row)
    review = [
        {"tool": entries[0]["tool"], "entries": len(entries),
         "departments": sorted({e["department"] for e in entries if e["department"]})}
        for entries in by_tool.values() if len(entries) > 1
    ]
    return {"monthly_totals": totals, "worth_reviewing": review}
