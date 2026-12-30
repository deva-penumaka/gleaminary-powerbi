"""Optional numerical cross-check using the upstream public daily aggregates."""
import argparse
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path


def totals(rows):
    def total(key):
        return sum(Decimal(row[key]) for row in rows)

    actual = total("actual")
    return (int(total("rows_scored")), 100 * total("abs_error") / actual,
            100 * total("error") / actual, total("error"))


def reconcile(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    model = [r for r in rows if r["model"] == "Gradient boosting"]
    count, wape, bias, _ = totals(model)
    base_count, baseline, _, _ = totals([r for r in rows if r["model"] == "4-week average"])
    if count != 1750000 or base_count != count:
        raise ValueError("Expected 1,750,000 observations per method for this backtest")
    print(f"Gradient boosting {wape:.3f}% WAPE, {bias:.3f}% bias. Baseline {baseline:.3f}% WAPE.")
    print(f"Gain {baseline-wape:.3f} pp, {100*(baseline-wape)/baseline:.2f}% relative.")
    affected = sum(int(r["rows_scored"]) for r in model if r["outage"] != "No recorded outage")
    print(f"Affected observations {affected:,} of {count:,} ({100*affected/count:.2f}%).")
    for offset in range(7):
        group = [r for r in model if (date.fromisoformat(r["day"]) - date.fromisoformat(r["week"])).days == offset]
        size, error, _, _ = totals(group)
        print(f"Day {offset+1} ({size:,} observations) WAPE {error:.3f}%")
    week = [r for r in model if r["week"] == "2024-06-19"]
    _, _, weekly_bias, _ = totals(week)
    days = [totals([r for r in week if r["day"] == day]) for day in sorted({r["day"] for r in week})]
    high = sum(abs(b) >= 10 for _, _, b, _ in days)
    review = sum(5 <= abs(b) < 10 for _, _, b, _ in days)
    signed = [d[3] for d in days]
    print(f"June 19 week {weekly_bias:.3f}% bias, {high} high, {review} review, {len(days)-high-review} routine.")
    print(f"Largest daily underforecast {max(0, -min(signed)):,.2f}, overforecast {max(0, max(signed)):,.2f}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forecast_csv", type=Path)
    reconcile(parser.parse_args().forecast_csv)
