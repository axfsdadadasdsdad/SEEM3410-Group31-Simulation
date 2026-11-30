# SEEM3410 Group 31 Simulation

This project compares fixed staff roles with a flexible-help policy in a two-employee bubble tea shop.

## Requirements

- Python 3.10 or later
- Pillow is only required for regenerating the figure

## Files

- `simulate.py`: runs the main simulation
- `robustness.py`: runs the additional sensitivity checks
- `make_figure.py`: generates the result figure
- `config.json`: contains the model assumptions and experiment settings
- `results/`: contains the simulation outputs

## Run

Run the model checks:

    python3 simulate.py --check-only

Run the main simulation:

    python3 simulate.py --out results

Run the additional checks:

    python3 robustness.py

Generate the figure:

    python3 -m pip install Pillow
    python3 make_figure.py --summary results/summary.csv --output baseline.png

## Configuration

The main experiment uses 201 replications for each policy and arrival rate. Seeds start from `34103100`. Both policies use the same random inputs within each pair.

The arrival and service-time distributions in `config.json` are assumed inputs for scenario analysis rather than observed shop data.
