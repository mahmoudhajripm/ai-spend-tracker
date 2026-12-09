"""Build the self-contained HTML report in en, fr or ar.

All fixed text comes from i18n/<lang>.json. Digits are Western in every language.
Decimal separators follow the language (comma in French). Arabic uses dir=rtl.
"""
import html
import json
import os
from decimal import Decimal, ROUND_HALF_UP

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONF_ORDER = ("actual", "calculated", "estimated", "unverified")
MAX_PRICE_AGE_DAYS = 90


def load_texts(lang):
    path = os.path.join(ROOT, "i18n", "%s.json" % lang)
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def money(value, lang):
    q = Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, frac = format(q, "f").split(".")
    sign = "-" if whole.startswith("-") else ""
    whole = whole.lstrip("-")
    if lang == "fr":
        grouped = "{:,}".format(int(whole)).replace(",", " ")
        return "%s%s,%s $" % (sign, grouped, frac)
    return "%s$%s.%s" % (sign, "{:,}".format(int(whole)), frac)


def number(value, lang):
    text = "{:,}".format(int(value))
    return text.replace(",", " ") if lang == "fr" else text


def pct(value, lang):
    text = str(Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    return text.replace(".", ",") if lang == "fr" else text


def cost_cell(bucket, tx, lang):
    """Money for a bucket. A bucket with only unpriced events shows 'unpriced', never $0."""
    if bucket["unpriced_events"] and bucket["cost"] == 0:
        return tx["unpriced"]
    text = money(bucket["cost"], lang)
    if bucket["unpriced_events"]:
        text += " (%s)" % tx["unpriced_partial"].format(n=bucket["unpriced_events"])
    return text


def esc(value):
    return html.escape(str(value))


def table(headers, rows, numeric_cols=()):
    head = "".join("<th>%s</th>" % esc(h) for h in headers)
    body = ""
    for row in rows:
        cells = "".join(
            '<td class="num">%s</td>' % c if i in numeric_cols else "<td>%s</td>" % esc(c) if not str(c).startswith("<") else "<td>%s</td>" % c
            for i, c in enumerate(row)
        )
        body += "<tr>%s</tr>" % cells
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, body)


def mix_text(bucket, tx, lang):
    from analyze import confidence_mix
    mix = confidence_mix(bucket)
    parts = ["%s %s%%" % (tx["conf_" + k].split(" (")[0], pct(mix[k], lang)) for k in CONF_ORDER if k in mix]
    return ", ".join(parts) if parts else "-"


def recommendations(result, tx, lang):
    items = []
    total = result["total"]["cost"]
    un = result["unattributed"]["cost"]
    if total > 0 and un / total > Decimal("0.2"):
        items.append(tx["rec_declare_phases"].format(share=pct(un / total * 100, lang)))
    if result["unpriced_models"]:
        items.append(tx["rec_add_prices"].format(n=len(result["unpriced_models"])))
    return items or [tx["rec_none"]]


def build(result, lang, pricing, import_reports, budgets=None, estimate=None,
          subscriptions=None, demo=False, as_of=None):
    tx = load_texts(lang)
    out = ["<h1>%s</h1>" % esc(tx["title"])]
    if as_of:
        out.append('<p class="note">%s</p>' % esc(tx["generated"].format(date=as_of.isoformat())))
    if demo:
        out.append('<p class="demo">%s</p>' % esc(tx["demo_banner"]))

    total = result["total"]
    out.append("<h2>%s</h2>" % esc(tx["summary"]))
    out.append(table(
        [tx["total_spend"], tx["tokens"], tx["events"], tx["confidence"]],
        [[cost_cell(total, tx, lang), number(total["tokens"], lang) if total["tokens_known"] else "-",
          number(total["events"], lang), mix_text(total, tx, lang)]], numeric_cols=(0, 1, 2)))
    if total["unpriced_events"]:
        out.append('<p class="note">%s</p>' % esc(tx["unpriced_note"].format(n=total["unpriced_events"])))

    out.append("<h2>%s</h2>" % esc(tx["by_project_phase"]))
    rows = []
    for (project, phase), b in sorted(result["by_phase"].items()):
        rows.append([project, phase, cost_cell(b, tx, lang),
                     number(b["tokens"], lang) if b["tokens_known"] else "-", mix_text(b, tx, lang)])
    un = result["unattributed"]
    rows.append([tx["unattributed"], "-", cost_cell(un, tx, lang),
                 number(un["tokens"], lang) if un["tokens_known"] else "-", mix_text(un, tx, lang)])
    out.append(table([tx["project"], tx["phase"], tx["cost"], tx["tokens"], tx["confidence"]], rows, numeric_cols=(2, 3)))

    for key, label_key, col_key in (("by_provider", "by_provider", "provider"), ("by_model", "by_model", "model")):
        out.append("<h2>%s</h2>" % esc(tx[label_key]))
        rows = [[name, cost_cell(b, tx, lang), number(b["tokens"], lang) if b["tokens_known"] else "-"]
                for name, b in sorted(result[key].items(), key=lambda kv: -kv[1]["cost"])]
        out.append(table([tx[col_key], tx["cost"], tx["tokens"]], rows, numeric_cols=(1, 2)))

    if budgets:
        out.append("<h2>%s</h2>" % esc(tx["budget"]))
        rows = []
        for r in budgets:
            status = tx["status_" + r["status"]]
            if r["status"] == "over":
                status = '<span class="over">%s</span>' % esc(status)
            elif r.get("projected_day"):
                status = esc(status) + "<br>" + esc(tx["projected"].format(
                    day=r["projected_day"], date=r["projected_date"].isoformat()))
            else:
                status = esc(status)
            rows.append([r["project"], money(r["limit"], lang), money(r["spent"], lang), status])
        out.append(table([tx["project"], tx["limit"], tx["spent"], tx["status"]], rows, numeric_cols=(1, 2)))

    if estimate is not None:
        out.append("<h2>%s</h2>" % esc(tx["estimate"]))
        if estimate["status"] == "ok":
            out.append(table([tx["low"], tx["likely"], tx["high"]],
                             [[money(estimate["low"], lang), money(estimate["likely"], lang), money(estimate["high"], lang)]],
                             numeric_cols=(0, 1, 2)))
            out.append('<p class="note">%s</p>' % esc(tx["estimate_basis"].format(
                n=estimate["based_on"], days=estimate["planned_days"])))
        else:
            out.append("<p>%s</p>" % esc(tx["too_little"].format(
                found=estimate["phases_found"], needed=estimate["phases_needed"])))

    if subscriptions:
        out.append("<h2>%s</h2>" % esc(tx["subscriptions"]))
        rows = []
        for currency, amount in subscriptions["monthly_totals"].items():
            label = tx["monthly_total"] if currency == "USD" else "%s - %s" % (tx["not_converted"], currency)
            shown = money(amount, lang) if currency == "USD" else "%s %s" % (str(amount.quantize(Decimal("0.01"))), currency)
            rows.append([label, shown])
        out.append(table(["", tx["cost"]], rows, numeric_cols=(1,)))
        if subscriptions["worth_reviewing"]:
            out.append("<p>%s</p><ul>%s</ul>" % (esc(tx["worth_reviewing"]), "".join(
                "<li>%s (%s)</li>" % (esc(w["tool"]), esc(", ".join(w["departments"]) or tx["none"]))
                for w in subscriptions["worth_reviewing"])))

    # always present, even when empty
    out.append("<h2>%s</h2><ul>" % esc(tx["not_measured"]))
    notes = []
    if result["unpriced_models"]:
        notes.append(tx["nm_unpriced"].format(models=", ".join(sorted(result["unpriced_models"]))))
    if result["unattributed"]["cost"] > 0:
        notes.append(tx["nm_unattributed"].format(amount=money(result["unattributed"]["cost"], lang)))
    if not pricing.get("as_of") or not pricing.get("models"):
        notes.append(tx["nm_pricing_missing"])
    if pricing.get("as_of"):
        notes.append(tx["nm_pricing_date"].format(date=pricing["as_of"]))
        if pricing.get("source"):
            notes.append(tx["nm_pricing_source"].format(source=pricing["source"]))
        if as_of:
            from datetime import date as _date
            age = (as_of - _date.fromisoformat(pricing["as_of"])).days
            if age > MAX_PRICE_AGE_DAYS:
                notes.append(tx["nm_pricing_stale"].format(days=age))
    for note in notes or [tx["nm_none"]]:
        out.append("<li>%s</li>" % esc(note))
    out.append("</ul>")

    out.append("<h2>%s</h2>" % esc(tx["coverage"]))
    out.append(table([tx["file"], tx["rows_read"], tx["rows_skipped"]],
                     [[r["source"], number(r["rows_read"], lang), number(r["rows_skipped"], lang)] for r in import_reports],
                     numeric_cols=(1, 2)))

    out.append("<h2>%s</h2><ul>%s</ul>" % (esc(tx["recommendations"]), "".join(
        "<li>%s</li>" % esc(r) for r in recommendations(result, tx, lang))))

    with open(os.path.join(ROOT, "templates", "report.html"), encoding="utf-8") as handle:
        template = handle.read()
    return (template.replace("{{lang}}", lang).replace("{{dir}}", "rtl" if lang == "ar" else "ltr")
            .replace("{{title}}", esc(tx["title"])).replace("{{body}}", "\n".join(out)))
