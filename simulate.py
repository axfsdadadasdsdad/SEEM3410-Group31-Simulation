"""Paired, finite-horizon experiments for Group 31's two-station shop."""
import argparse
from collections import deque
import csv
from dataclasses import dataclass
from heapq import heappop, heappush
import json
from pathlib import Path
import random
from statistics import mean, stdev


METRICS = ("collection_min", "order_wait_min", "cashier_util_pct",
           "maker_util_pct", "unfinished_at_cutoff")
POLICIES = ("fixed", "flexible")


@dataclass(frozen=True)
class Customer:
    arrival: float
    order: float
    drink: float


@dataclass
class Run:
    order_start: list
    drink_start: list
    drink_done: list
    drink_worker: list
    busy: list
    helper_drinks: int

    def metrics(self, customers, cutoff):
        return {
            "collection_min": mean(done - c.arrival for c, done in zip(customers, self.drink_done)),
            "order_wait_min": mean(start - c.arrival for c, start in zip(customers, self.order_start)),
            "cashier_util_pct": 100 * self.busy[0] / cutoff,
            "maker_util_pct": 100 * self.busy[1] / cutoff,
            "unfinished_at_cutoff": sum(done > cutoff for done in self.drink_done),
        }


def simulate(customers, cutoff, policy, helper_scale=1.0):
    """Serve all listed arrivals, clipping worker busy time to [0, cutoff)."""
    size = len(customers)
    events = []
    for index, customer in enumerate(customers):
        heappush(events, (customer.arrival, "arrival", index, -1))

    order_queue = deque()
    drink_queue = deque()
    available = [True, True]  # Cashier, then drink maker.
    run = Run([None] * size, [None] * size, [None] * size, [None] * size,
              [0.0, 0.0], 0)

    def start(now, task, index, worker, duration):
        available[worker] = False
        end = now + duration
        run.busy[worker] += max(0.0, min(cutoff, end) - now)
        heappush(events, (end, task, index, worker))

    def start_drink(now, worker):
        index = drink_queue.popleft()
        run.drink_start[index] = now
        run.drink_worker[index] = worker
        duration = customers[index].drink
        if worker == 0:
            duration *= helper_scale
            run.helper_drinks += 1
        start(now, "drink_done", index, worker, duration)

    while events:
        now = events[0][0]
        # Update all events at this time before assigning any idle workers.
        while events and events[0][0] == now:
            _, event, index, worker = heappop(events)
            if event == "arrival":
                order_queue.append(index)
            elif event == "order_done":
                available[worker] = True
                drink_queue.append(index)
            else:
                available[worker] = True
                run.drink_done[index] = now

        if available[1] and drink_queue:
            start_drink(now, 1)
        if available[0] and order_queue:
            index = order_queue.popleft()
            run.order_start[index] = now
            start(now, "order_done", index, 0, customers[index].order)
        if policy == "flexible" and available[0] and drink_queue:
            start_drink(now, 0)

    return run


def make_customers(config, seed, rate, case):
    """Generate each customer's inputs once, before either policy runs."""
    rng = random.Random(seed)
    now = 0.0
    customers = []
    while True:
        now += rng.expovariate(rate / 60)
        if now >= config["measurement_minutes"]:
            return customers
        order_low, order_mode, order_high = config["order_triangular_minutes"]
        drink_low, drink_mode, drink_high = config["drink_triangular_minutes"]
        order = rng.triangular(order_low, order_high, order_mode)
        drink = rng.triangular(drink_low, drink_high, drink_mode)
        customers.append(Customer(now, order * case.get("order_scale", 1),
                                  drink * case.get("drink_scale", 1)))


def student_critical_95(pairs):
    """Approximate the two-sided 95% Student t critical value for df >= 30."""
    df = pairs - 1
    if df < 30:
        raise ValueError("Use at least 31 paired replications.")
    z = 1.959963984540054
    return (z + (z**3 + z) / (4 * df)
            + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)
            + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * df**3))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def experiment(config, destination):
    replications = config["replications"]
    t_critical = student_critical_95(replications)
    cutoff = config["measurement_minutes"]
    cases = {"baseline": {}, **config["sensitivity_cases"]}
    runs = []
    summary = []
    for label, case in cases.items():
        for rate in config["arrival_rates_per_hour"]:
            pairs = []
            excluded = 0
            seed = config["first_seed"]
            while len(pairs) < replications:
                customers = make_customers(config, seed, rate, case)
                seed += 1
                if not customers:
                    excluded += 1
                    continue
                values = []
                for policy in POLICIES:
                    run = simulate(customers, cutoff, policy, case.get("helper_scale", 1))
                    metrics = run.metrics(customers, cutoff)
                    values.append(metrics)
                    runs.append({
                        "scenario": label, "arrivals_per_hour": rate, "pair": len(pairs) + 1,
                        "seed": seed - 1, "policy": policy, "customers": len(customers),
                        "helper_drinks": run.helper_drinks, **metrics,
                    })
                pairs.append(values)
            for metric in METRICS:
                fixed = [pair[0][metric] for pair in pairs]
                flexible = [pair[1][metric] for pair in pairs]
                differences = [b - a for a, b in zip(fixed, flexible)]
                delta = mean(differences)
                half_width = t_critical * stdev(differences) / replications**0.5
                summary.append({
                    "scenario": label, "arrivals_per_hour": rate, "metric": metric,
                    "pairs": replications, "empty_pairs_skipped": excluded,
                    "fixed_mean": mean(fixed), "flexible_mean": mean(flexible),
                    "delta_flex_minus_fixed": delta, "ci95_low": delta - half_width,
                    "ci95_high": delta + half_width,
                })
    destination.mkdir(parents=True, exist_ok=True)
    write_csv(destination / "replications.csv", runs)
    write_csv(destination / "summary.csv", summary)


def verify():
    """Small deterministic traces and conservation checks."""
    customers = [Customer(0, .5, 3), Customer(.75, .5, 3), Customer(2, .5, 3)]
    fixed = simulate(customers, 4, "fixed")
    flexible = simulate(customers, 4, "flexible")
    assert fixed.order_start == [0, .75, 2]
    assert fixed.drink_done == [3.5, 6.5, 9.5]
    assert flexible.order_start == [0, .75, 4.25]
    assert flexible.drink_start == [.5, 1.25, 4.75]
    assert flexible.drink_done == [3.5, 4.25, 7.75]
    assert flexible.drink_worker == [1, 0, 1]
    assert flexible.busy == [3.75, 3.0]
    assert fixed.metrics(customers, 4)["unfinished_at_cutoff"] == 2
    assert flexible.metrics(customers, 4)["unfinished_at_cutoff"] == 2
    # The new arrival at minute 1 takes priority over helping with drink B.
    tied = simulate([Customer(0, .5, 4), Customer(.5, .5, 1),
                     Customer(1, .5, 1)], 6, "flexible")
    assert tied.order_start == [0, .5, 1]
    assert tied.drink_start[1] == 1.5
    assert simulate([], 4, "flexible").drink_done == []
    # A single order has the same path for both policies.
    single = [Customer(.5, 1, 2)]
    assert simulate(single, 4, "fixed") == simulate(single, 4, "flexible")

    config = load_config(Path(__file__).with_name("config.json"))
    for seed in range(40):
        inputs = make_customers(config, seed, 36, {})
        for policy in POLICIES:
            result = simulate(inputs, 120, policy)
            assert result.order_start == sorted(result.order_start)
            assert result.drink_start == sorted(result.drink_start)
            for i, customer in enumerate(inputs):
                assert customer.arrival <= result.order_start[i]
                assert result.order_start[i] + customer.order <= result.drink_start[i]
                assert result.drink_done[i] == result.drink_start[i] + customer.drink
            assert all(0 <= busy <= 120 for busy in result.busy)
        assert simulate(inputs, 120, "fixed").helper_drinks == 0


def load_config(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=directory / "config.json")
    parser.add_argument("--out", type=Path, default=directory / "results")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    verify()
    print("Model checks passed.")
    if not args.check_only:
        experiment(load_config(args.config), args.out)
        print(f"Results written to {args.out}")


if __name__ == "__main__":
    main()
