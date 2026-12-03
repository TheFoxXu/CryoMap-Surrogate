"""Simulate a steady-state RDK-408S operating point using polynomial regression."""
import argparse
import json
from math import isfinite

from cryocooler import CapacityMap


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frequency", type=int, choices=(50, 60), required=True)
    parser.add_argument("--degree", type=int, choices=range(1, 6), default=2)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--temperatures", type=float, nargs=2, metavar=("T1_K", "T2_K"),
                        help="Predict both cooling powers from temperatures in kelvin.")
    inputs.add_argument("--loads", type=float, nargs=2, metavar=("Q1_W", "Q2_W"),
                        help="Solve for equilibrium temperatures from heat loads in watts.")
    args = parser.parse_args()

    values = args.temperatures if args.temperatures is not None else args.loads
    if not all(map(isfinite, values)):
        parser.error("Temperatures and loads must be finite.")

    chart = CapacityMap(args.frequency)
    model = f"poly{args.degree}"
    if args.temperatures is not None:
        result = chart.predict_load(*values, model=model)
    else:
        result = chart.predict_temperature(*values, model=model)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
