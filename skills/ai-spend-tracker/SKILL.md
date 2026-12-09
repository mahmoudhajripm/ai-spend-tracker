---
name: ai-spend-tracker
description: Tracks AI tokens and spend per project and phase from provider usage exports (CSV or JSON) and a subscriptions file, warns when a project budget is likely to be exceeded, estimates planned work as a low-likely-high range from the user's own past phases, and writes one HTML report in English, French or Arabic. Use when the user wants to know where AI money or tokens went, set a project budget, or estimate the cost of upcoming AI work.
license: Apache-2.0
compatibility: Needs Python 3.9 or newer and file access. No network access and no API keys needed. Not yet tested outside Claude.
metadata:
  version: "0.1.0"
---

# AI Spend Tracker

Reads files the user provides, never connects to a provider, and writes one self-contained HTML report.

## Rules that never bend

1. Never invent a number. A missing value stays empty, "unattributed" or "unknown".
2. A model with no price is "unpriced", never $0. Say which models are unpriced.
3. Every figure carries its confidence: actual (provider reported it), calculated (tokens times a dated price), estimated (manual entry), unverified (incomplete data).
4. Provider-returned usage and cost are the ledger. Do not recount tokens yourself.
5. Costs are in dollars. The Anthropic cost API returns cents; the importer converts them.
6. Never read or store prompt or conversation content.
7. Recommendations are labeled as recommendations, apart from facts. Use neutral wording ("worth reviewing", not "wasteful").
8. Demo data is always labeled as demo.

## Steps

1. **Find the inputs.** Ask the user for any of these, and only what they have:
   - usage or cost exports: a generic CSV, an Anthropic cost report saved as JSON, or the Claude Team/Enterprise spend CSV (for that one, ask which dates it covers)
   - a phases file: CSV with `project,phase,start,end` (dates as YYYY-MM-DD, end inclusive)
   - budgets: JSON like `{"Project": {"limit_usd": "500"}}`
   - a subscriptions CSV: `tool,price,period,currency,seats,department,renewal_date`
2. **Ask at most three short questions** if something blocks the report: which language (en, fr or ar), what projects and phases exist, and whether any budget limit applies. Do not ask what you can read from the files.
3. **Get real prices before any calculation.** The skill ships no prices on purpose, so a stale table can never produce a wrong "calculated" cost.
   - If the exports already carry cost (actual), prices are not needed for those rows.
   - If events carry tokens only and the user has no dated price file, stop and ask: "Which prices should I use?" The user can type or paste USD-per-million-token prices for each model.
   - If you can read web pages, you may instead read the prices from the provider's official pricing page, show the user each model, rate and the page address, and wait for a clear yes. Never use prices from memory.
   - Ask which price applies when it can differ (cached tokens, batch, long context). A token type with no price leaves that event unpriced; never guess a rate.
   - Save the confirmed prices with `python scripts/set_prices.py --path pricing.json --source <page address or "typed by the user"> --models '{"model": {"input_per_mtok": "..", "output_per_mtok": ".."}}'`. It stamps today's date and the source.
   - `track.py` refuses to run (exit code 3, "PRICES NEEDED") when tokens-only events exist and the price table is empty. Use `--allow-unpriced` only if the user wants a report without prices.
   - The report shows the price date and source, and warns when the table is older than 90 days.
4. **Run the tracker** from the skill folder:

   ```
   python scripts/track.py --events usage.csv --phases phases.csv \
     --budgets budgets.json --subscriptions subs.csv \
     --pricing data/pricing.json --lang en --out report.html
   ```

   Other inputs: `--anthropic-cost-json file.json`, `--claude-team-csv file.csv --period START END`, `--plan-days N` for an estimate of N days of planned work, `--as-of YYYY-MM-DD`.
   To try it: `--events data/demo/events.csv --phases data/demo/phases.csv --budgets data/demo/budgets.json --subscriptions data/demo/subscriptions.csv --pricing data/demo/pricing_demo.json --plan-days 14 --as-of 2026-12-09 --demo`.
5. **Read the importer output.** If rows were skipped or columns not recognized, tell the user which and why before trusting any total.
6. **Give the user the report** and a short summary: total, the top project or phase, any budget warning, and what could not be measured. Use the report's wording for the "What we could not measure" section; it is always present.
7. **Offer a custom view** (optional): ask two or three questions (what to see, who will read it, which language) and build one self-contained HTML file from the report data. On Claude, publish it as an artifact the user can keep; elsewhere save it as an HTML file. Keep it to a single file that opens offline.

## How attribution works

- An event whose export names a project keeps it; its phase is added when a phase of that project covers the date.
- An event with no project is attributed only when exactly one declared phase covers its date. Overlaps and gaps stay "unattributed".
- A summed range (Claude Team CSV) is attributed only when the whole range sits inside one phase.

## Budget warning and estimates

- Budget warning is a forecast from the project's first event to the as-of date: "at this rate the limit is reached on day N". It only updates when the report is refreshed; nothing runs in the background.
- Estimates need at least three past phases with priced spend. Below that, say there is too little history. The result is a low, likely and high range per day times the planned days, never a single figure, because runs of the same task can differ many times over.

## Limits to state plainly

- Export column names for OpenAI and Claude CSVs are matched by alias and were not verified against live exports; the importer reports unrecognized columns.
- Prices read from the web depend on the agent having web access; the scripts themselves stay offline.
- Gemini and other providers go through the generic CSV importer only.
- Not yet tested in ChatGPT/Codex, Google or Microsoft tools. Do not claim support there until tested.
- Savings tips in v0.1 are limited to what the data shows (unattributed share, unpriced models).
