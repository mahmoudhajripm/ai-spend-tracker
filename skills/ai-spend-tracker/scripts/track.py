#!/usr/bin/env python3
"""Entry point: read exports, apply phases, write the HTML report.

Example:
  python scripts/track.py --events usage.csv --phases phases.csv --budgets budgets.json \
      --pricing data/pricing.json --lang fr --out report.html
"""
import argparse
import csv
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "adapters"))

import analyze  # noqa: E402
import anthropic  # noqa: E402
import build_report  # noqa: E402
import claude_team_csv  # noqa: E402
import forecast  # noqa: E402
import generic_csv  # noqa: E402
import import_subscriptions  # noqa: E402
import normalize  # noqa: E402


def _run(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--events", action="append", default=[], help="generic CSV usage file (repeatable)")
    p.add_argument("--anthropic-cost-json", action="append", default=[], help="Anthropic cost report JSON")
    p.add_argument("--claude-team-csv", action="append", default=[], help="Claude Team/Enterprise spend CSV")
    p.add_argument("--period", nargs=2, metavar=("START", "END"), help="period the Claude CSV covers (YYYY-MM-DD)")
    p.add_argument("--phases", help="CSV: project,phase,start,end")
    p.add_argument("--budgets", help='JSON: {"Project": {"limit_usd": "500"}}')
    p.add_argument("--subscriptions", help="CSV of subscriptions")
    p.add_argument("--pricing", default=os.path.join(HERE, "..", "data", "pricing.json"))
    p.add_argument("--plan-days", type=int, help="length in days of planned work to estimate")
    p.add_argument("--lang", default="en", choices=("en", "fr", "ar"))
    p.add_argument("--as-of", help="date for forecasts, YYYY-MM-DD (default: today)")
    p.add_argument("--demo", action="store_true", help="label the report as demo data")
    p.add_argument("--allow-unpriced", action="store_true",
                   help="produce the report even when tokens-only events have no price table")
    p.add_argument("--out", default="report.html")
    args = p.parse_args(argv)

    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    pricing = normalize.load_pricing(args.pricing)
    events, reports = [], []
    for path in args.events:
        e, r = generic_csv.read_file(path)
        events += e
        reports.append(r)
    for path in args.anthropic_cost_json:
        e, r = anthropic.read_file(path)
        events += e
        reports.append(r)
    for path in args.claude_team_csv:
        if not args.period:
            p.error("--claude-team-csv needs --period START END")
        try:
            e, r = claude_team_csv.read_file(path, *args.period)
        except ValueError as problem:
            p.error("%s: %s" % (path, problem))
        events += e
        reports.append(r)

    events, _dropped = normalize.deduplicate(events)
    needs_prices = [e for e in events if e["cost_amount"] is None
                    and any(e.get(f) is not None for f in normalize.TOKEN_FIELDS)]
    if needs_prices and not pricing["models"] and not args.allow_unpriced:
        names = sorted({e["model"] or "unknown" for e in needs_prices})
        print("PRICES NEEDED: %d events carry tokens but no cost, and the price table (%s) is empty.\n"
              "Models: %s\n"
              "Ask the user for dated prices (USD per million tokens), or read them from the provider's "
              "official pricing page and have the user confirm, then run scripts/set_prices.py.\n"
              "To see a report without prices anyway, add --allow-unpriced." % (
                  len(needs_prices), args.pricing, ", ".join(names)), file=sys.stderr)
        return 3
    events = normalize.price_all(events, pricing)
    phases, phase_problems = analyze.load_phases(args.phases) if args.phases else ([], [])
    for number, problem in phase_problems:
        print("phases file line %d: %s" % (number, problem), file=sys.stderr)
    result = analyze.analyze(events, phases)

    budgets = forecast.budget_warnings(result, forecast.load_budgets(args.budgets), as_of) if args.budgets else None
    estimate = forecast.estimate_planned_work(result, phases, args.plan_days) if args.plan_days else None
    subs = None
    if args.subscriptions:
        rows, problems = import_subscriptions.read_subscriptions(args.subscriptions)
        for number, problem in problems:
            print("subscriptions file line %d: %s" % (number, problem), file=sys.stderr)
        subs = import_subscriptions.summarize(rows)

    page = build_report.build(result, args.lang, pricing, reports, budgets, estimate, subs, args.demo, as_of)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(page)
    print("wrote %s (%d events, %d skipped rows)" % (
        args.out, len(events), sum(r["rows_skipped"] for r in reports)))
    return 0


def main(argv=None):
    """Run the tracker; turn unreadable or malformed input into a short message (exit 2)."""
    try:
        return _run(argv)
    except csv.Error as problem:
        print("track.py: cannot continue: unreadable CSV (%s). If the file came from Excel, "
              "save it again as 'CSV UTF-8'." % problem, file=sys.stderr)
        return 2
    except (OSError, ValueError) as problem:
        print("track.py: cannot continue: %s" % problem, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
