"""Validate the city counters written by the WTP recorder before aggregation."""
import re

FIELDS = ("food_checks", "food_low", "food_zero", "food_shortages", "food_missing", "food_first_short")


def check_food(row):
    def number(field):
        raw = row.get(field, "")
        if not re.fullmatch(r"-?[0-9]{1,10}", raw):
            raise ValueError(f"Missing or invalid {field} for city {row.get('city_id')}")
        return int(raw)

    checks = number("food_checks") if row["food_checks"] else 0
    has_balance = bool(row.get("short_stock") or row.get("short_growth_net"))
    if checks == 0:
        if has_balance or any(row[key] for key in FIELDS[1:]):
            raise ValueError("Unexpected food counters without checks")
        return
    low, zero, short, missing = map(number, FIELDS[1:5])
    valid = (zero >= 0 and short >= 0 and zero + short <= checks
             and (low < 0) == (short > 0))
    if short:
        turn = number("food_first_short")
        worst = -low
        valid = valid and 0 <= number("start") <= turn <= number("end")
        minimum, maximum = worst + short - 1, worst * short
        if has_balance:
            # One known event. A later event must attain the minimum balance
            # unless this first one already did. Partial evidence is invalid.
            first = -(number("short_stock") + number("short_growth_net"))
            valid = valid and 1 <= first <= worst and (short > 1 or first == worst)
            minimum = first + short - 1 + (worst - 1 if first < worst else 0)
            maximum = first + (short - 1) * worst
        valid = valid and minimum <= missing <= maximum
    else:
        valid = valid and not has_balance and not row["food_first_short"] and missing == 0 and (low == 0) == (zero > 0)
    if not valid:
        raise ValueError(f"Inconsistent food counters for city {row.get('city_id')}")
