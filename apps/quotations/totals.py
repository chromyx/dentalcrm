"""All preventiv arithmetic lives here, so every screen and the PDF show the same numbers.

Rules:
- Amounts are Decimals rounded half-up to the currency's smallest unit (cents for EUR, whole lek for ALL).
- One currency per preventiv; nothing is ever added across currencies.
- Included lines cost nothing. A discount never makes a total negative.
- With options (A/B), every option = lines shared by all options + that option's own lines.
- Per-visit amounts and the payment plan always add up exactly to the total (rounding goes on the last part).
- Extra costs (travel, hotel...) are added after the discount: they are never discounted, never counted as
  savings and not split over the visits. Total = treatments after discount + extra costs.
"""

from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
STEP = {"EUR": Decimal("0.01"), "ALL": Decimal("1")}


def rnd(amount, currency):
    return Decimal(amount).quantize(STEP.get(currency, Decimal("0.01")), rounding=ROUND_HALF_UP)


def line_amount(line, currency):
    return ZERO if line.is_included else rnd(line.unit_price * line.quantity, currency)


def line_standard(line, currency):
    price = line.standard_price if line.standard_price is not None else (ZERO if line.is_included else line.unit_price)
    return rnd(price * line.quantity, currency)


def _discount(version, subtotal):
    if version.discount_type == "percent":
        return min(rnd(subtotal * version.discount_value / 100, version.currency), subtotal)
    if version.discount_type == "amount":
        return min(rnd(version.discount_value, version.currency), subtotal)
    return ZERO


def _spread(parts, total, currency):
    """Scale amounts so they add up exactly to `total`; the rounding difference goes on the last part."""
    raw_sum = sum(amount for _key, amount in parts)
    if not parts:
        return []
    if raw_sum == 0:
        return [(key, ZERO) for key, _amount in parts[:-1]] + [(parts[-1][0], total)]
    out, running = [], ZERO
    for i, (key, amount) in enumerate(parts):
        if i == len(parts) - 1:
            value = total - running
        else:
            value = rnd(amount * total / raw_sum, currency)
            running += value
        out.append((key, value))
    return out


def compute_option(version, lines, option=None, extras=()):
    cur = version.currency
    subtotal = sum((line_amount(line, cur) for line in lines), ZERO)
    discount = _discount(version, subtotal)
    treatments_total = subtotal - discount
    extras_total = sum((rnd(e.amount, cur) for e in extras), ZERO)
    total = treatments_total + extras_total

    standard = sum((line_standard(line, cur) for line in lines), ZERO)
    savings = standard - treatments_total if version.show_standard_prices and standard > treatments_total else None
    prev = version.previous_quote_amount
    previous_saving = rnd(prev, cur) - treatments_total if prev is not None and prev > treatments_total else None

    by_visit = {}
    for line in lines:
        by_visit.setdefault(line.visit_no, ZERO)
        by_visit[line.visit_no] += line_amount(line, cur)
    visit_keys = sorted(by_visit, key=lambda v: (v is None, v or 0))
    visits = _spread([(v, by_visit[v]) for v in visit_keys], treatments_total, cur) if any(v is not None for v in visit_keys) else []

    plan, plan_ok = [], True
    if version.payment_plan == "by_visit" and visits:
        plan = [{"visit": v, "amount": a} for v, a in visits] + ([{"extras": True, "amount": extras_total}] if extras_total else [])
    elif version.payment_plan == "split":
        first = rnd(total / 2, cur)
        plan = [{"share": "first", "amount": first}, {"share": "second", "amount": total - first}]
    elif version.payment_plan == "custom":
        plan = [{"label": row.get("label", ""), "amount": rnd(Decimal(str(row.get("amount") or 0)), cur)}
                for row in (version.installments or [])]
        plan_ok = sum((row["amount"] for row in plan), ZERO) == total

    return {
        "option": option,
        "label": option.label if option else "",
        "lines": lines,
        "subtotal": subtotal,
        "discount": discount,
        "treatments_total": treatments_total,
        "extras": list(extras),
        "extras_total": extras_total,
        "total": total,
        "standard": standard if version.show_standard_prices else None,
        "savings": savings,
        "savings_pct": (savings * 100 / standard).quantize(Decimal("0.1")) if savings and standard else None,
        "previous_saving": previous_saving,
        "visits": [{"visit": v, "amount": a} for v, a in visits],
        "plan": plan,
        "plan_ok": plan_ok,
    }


def compute(version):
    lines = list(version.lines.select_related("option").all())
    options = list(version.options.all())
    extras = list(version.extras.all())
    if options:
        shared = [line for line in lines if line.option_id is None]
        results = [compute_option(version, shared + [line for line in lines if line.option_id == opt.pk], opt, extras)
                   for opt in options]
    else:
        results = [compute_option(version, lines, extras=extras)]
    return {
        "currency": version.currency,
        "options": results,
        "shared_lines": [line for line in lines if line.option_id is None] if options else lines,
        "extras": extras,
        "highest_total": max((r["treatments_total"] for r in results), default=ZERO),  # for text suggestions; extras excluded
        "plan_ok": all(r["plan_ok"] for r in results),
    }


def frozen(result):
    """JSON-safe copy of the totals, stored on the version when it is locked."""
    return {
        "currency": result["currency"],
        "options": [{
            "option_id": r["option"].pk if r["option"] else None, "label": r["label"],
            "subtotal": str(r["subtotal"]), "discount": str(r["discount"]), "total": str(r["total"]),
            "treatments_total": str(r["treatments_total"]), "extras_total": str(r["extras_total"]),
            "extras": [{"name": e.name, "amount": str(e.amount)} for e in r["extras"]],
            "standard": None if r["standard"] is None else str(r["standard"]),
            "savings": None if r["savings"] is None else str(r["savings"]),
            "previous_saving": None if r["previous_saving"] is None else str(r["previous_saving"]),
            "visits": [{"visit": v["visit"], "amount": str(v["amount"])} for v in r["visits"]],
            "plan": [{**p, "amount": str(p["amount"])} for p in r["plan"]],
        } for r in result["options"]],
    }
