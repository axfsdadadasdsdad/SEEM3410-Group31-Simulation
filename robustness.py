"""Reproduce the extra rush-length, combined-input and queue-tail checks."""
from pathlib import Path
from statistics import mean, quantiles

from simulate import POLICIES, load_config, make_customers, simulate, write_csv


def compare(config, name, rate, minutes, changes):
    config = {**config, "measurement_minutes": minutes}
    runs = {policy: [] for policy in POLICIES}
    waits = {policy: [] for policy in POLICIES}
    seed = config["first_seed"]
    for _ in range(config["replications"]):
        customers = make_customers(config, seed, rate, changes)
        while not customers:
            seed += 1
            customers = make_customers(config, seed, rate, changes)
        seed += 1
        for policy in POLICIES:
            result = simulate(customers, minutes, policy, changes.get("helper_scale", 1))
            runs[policy].append(result.metrics(customers, minutes))
            waits[policy].extend(start - c.arrival for c, start in zip(customers, result.order_start))
    row = {"scenario": name, "arrivals_per_hour": rate, "rush_minutes": minutes}
    for metric in ("collection_min", "order_wait_min"):
        a, b = (mean(r[metric] for r in runs[policy]) for policy in POLICIES)
        row.update({f"{metric}_fixed": a, f"{metric}_flexible": b, f"{metric}_delta": b-a})
    for policy in POLICIES:
        row[f"order_wait_p90_{policy}"] = quantiles(waits[policy], n=10, method="inclusive")[8]
    return row


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    config = load_config(here / "config.json")
    rows = [compare(config, "rush_length", 36, duration, {}) for duration in (30, 60, 120)]
    combined = {"drink_scale": 0.75, "helper_scale": 1.50}
    rows += [compare(config, "faster_prep_slower_helper", rate, 120, combined) for rate in (15, 24, 36)]
    (here / "results").mkdir(exist_ok=True)
    write_csv(here / "results/robustness.csv", rows)
