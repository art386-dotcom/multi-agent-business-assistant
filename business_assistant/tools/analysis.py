from decimal import ROUND_HALF_UP, Decimal


def percent(numerator, denominator):
    if denominator == 0:
        return "미확인(분모 0)"
    return str((Decimal(numerator) * 100 / Decimal(denominator)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def totals(rows):
    if not rows or any(type(r.get(k)) is not int or r[k] < 0 for r in rows for k in ("plan", "actual")):
        raise ValueError("계획/실적은 음수가 아닌 정수이며 누락 불가")
    plan = sum(r["plan"] for r in rows)
    actual = sum(r["actual"] for r in rows)
    return {"plan": plan, "actual": actual, "variance": plan - actual, "rate": percent(actual, plan)}
