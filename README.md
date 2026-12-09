# AI Spend Tracker

🇬🇧 English · [🇫🇷 Français](README.fr.md)

An open [Agent Skill](https://agentskills.io) that shows where your AI tokens and money went, per project and per phase. You give it the usage exports you already have. It writes one self-contained HTML report in English, French or Arabic.

> **Status: v0.1, early.** Developed and tested with Claude. Not yet tested in other tools (see [Tested with](#tested-with)).

## What it does

- Adds up AI usage and cost per project and per phase, from files you provide.
- Reads a subscriptions file (tool, price, period, seats, renewal date) and shows the monthly total.
- Warns when a project is likely to pass its budget. It is a forecast from your own spending rate, refreshed whenever you run the report.
- Estimates planned work as a **low / likely / high** range, based on your own past phases. With fewer than 3 past phases it says "too little history" instead of guessing.
- Always includes a section called **"What we could not measure"**.

## What it does not do

- It never connects to a provider and needs no API key. It only reads files.
- It never reads prompts or conversation content.
- It does not run in the background. Nothing updates until you run it again.
- It does not ship prices. See below.

## Rules it follows

- A model with no price is shown as **unpriced**, never as $0.
- Every figure carries a confidence level: actual (the provider reported it), calculated (tokens times a dated price), estimated (manual entry) or unverified (incomplete data).
- Usage and cost returned by the provider are the ledger. Tokens are not recounted.
- Attribution is never guessed. An event that fits more than one phase, or none, stays "unattributed".
- Demo data is always labeled as demo.

## Prices

The skill ships with an empty price table on purpose, so an old table can never produce a wrong "calculated" cost. When your exports contain tokens but no cost, the skill stops and asks which prices to use. You type them, or confirm prices read from the provider's official pricing page. They are saved with a date and a source, and the report warns when they are older than 90 days.

## Supported inputs

| Input | Status |
|---|---|
| Generic CSV of usage events (column names matched by alias) | Implemented |
| Anthropic cost report saved as JSON (amounts in cents are converted to dollars, USD only) | Implemented |
| Claude Team / Enterprise spend CSV (needs the period it covers) | Implemented, column names not verified against a live export |
| Subscriptions CSV | Implemented |
| OpenAI export | No dedicated importer yet; use the generic CSV |
| Gemini and others | Generic CSV only |

The importer tells you which rows were skipped and which columns it did not recognize. Read that before trusting a total.

## Install

The skill is the folder `skills/ai-spend-tracker/`. It needs Python 3.9 or newer, standard library only, and file access.

- **Claude:** add the folder as a skill (in Claude Code, copy it into your project's `.claude/skills/` or your personal skills folder; in Claude on the web or desktop, upload it from the skills settings).
- **Other tools that support the Agent Skills format:** copy the folder to where that tool reads skills (for example `.agents/skills/` for Codex). Check your tool's documentation for the exact location.

Then ask, for example: *"Show me where my AI spend went this month, per project."*

## Try it with the demo data

From `skills/ai-spend-tracker/`:

```
python scripts/track.py \
  --events data/demo/events.csv --phases data/demo/phases.csv \
  --budgets data/demo/budgets.json --subscriptions data/demo/subscriptions.csv \
  --pricing data/demo/pricing_demo.json --plan-days 14 \
  --as-of 2026-12-09 --lang en --demo --out report.html
```

The demo data and its prices are invented and the report is labeled as demo.

## Your own files

- **Phases:** CSV `project,phase,start,end` (dates `YYYY-MM-DD`, end included).
- **Budgets:** JSON like `{"Project": {"limit_usd": "500"}}`.
- **Subscriptions:** CSV `tool,price,period,currency,seats,department,renewal_date`.

## Tested with

| Tool | Status |
|---|---|
| Python 3.9, 3.10, 3.11, 3.12, 3.13 | Tested automatically on every change (GitHub Actions) |
| Claude | Developed and tested |
| ChatGPT / Codex | Not tested |
| Google tools | Not tested |
| Microsoft tools | Not tested |

If you try it elsewhere, please open an issue and say what worked.

## Tests

```
python -m unittest discover -s tests
```

## Contact

Mahmoud Hajri, Tunis · [LinkedIn](https://www.linkedin.com/in/mahmoud-hajri/)

## Disclaimer

This is an independent project. It is not affiliated with, endorsed by or sponsored by OpenAI, Anthropic, Google or Microsoft. Product names belong to their owners. Figures in the report depend on the files and prices you provide; check them against your provider's billing before relying on them.

## License

[Apache-2.0](LICENSE)
