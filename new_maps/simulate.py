"""Evaluate or invert the selected capacity map within its calibrated domain."""
import argparse
import json

import numpy as np
from cryocooler.operating import read_single_curve

from cryocooler.api import CapacityMap
from digitize_maps import MACHINES, ROOT


def model_directory(machine):
    return ROOT / machine / "outputs/models"


def single_model(machine, frequency):
    path = model_directory(machine) / f"capacity_map_{frequency}hz.json"
    return json.loads(path.read_text(encoding="utf-8"))


def forward(machine, frequency, temperatures):
    if machine == "RDE-418D4":
        return CapacityMap(frequency, model_directory(machine)).predict_load(*temperatures)
    (t,) = temperatures
    if not np.isfinite(t):
        raise ValueError("Temperature must be finite.")
    meta = single_model(machine, frequency)
    lo, hi = meta["domain_K"]
    result = {"frequency_Hz": frequency, "model": meta["model"], "T_K": t, "Q_W": None}
    if not lo <= t <= hi:
        return result | {"status": "outside_calibration_domain"}
    power, source = read_single_curve(meta, t)
    return result | {"status": "ok", "Q_W": min(power, meta["load_limits_W"][1]), "source": source}


def reverse(machine, frequency, loads):
    if machine == "RDE-418D4":
        return CapacityMap(frequency, model_directory(machine)).predict_temperature(*loads)
    (q,) = loads
    if not np.isfinite(q):
        raise ValueError("Load must be finite.")
    meta = single_model(machine, frequency)
    lo, hi = meta["load_limits_W"]
    result = {"frequency_Hz": frequency, "model": meta["model"], "Q_W": q, "T_K": None}
    if not lo <= q <= hi:
        return result | {"status": "outside_load_range"}
    t, source = read_single_curve(meta, q, inverse=True)
    recovered, forward_source = read_single_curve(meta, t)
    return result | {"status": "ok", "T_K": t, "source": source,
                     "forward_source": forward_source, "residual_W": min(recovered, hi) - q}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("machine", choices=MACHINES)
    parser.add_argument("--frequency", required=True, type=int, choices=(50, 60))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--temperatures", nargs="+", type=float, metavar="K")
    group.add_argument("--loads", nargs="+", type=float, metavar="W")
    args = parser.parse_args()
    values = args.temperatures or args.loads
    stage_count = 1 if args.machine == "RDK-400B" else 2
    if len(values) != stage_count or not np.isfinite(values).all():
        parser.error(f"{args.machine} requires exactly {stage_count} finite value(s)")
    run = forward if args.temperatures is not None else reverse
    print(json.dumps(run(args.machine, args.frequency, values), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
