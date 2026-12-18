"""Forward calculations with the same selected models and source priority as Loadmap."""
import csv
from functools import lru_cache
from itertools import pairwise
import json
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
import yaml

from .low_temperature import LowTemperatureDomain, LowTemperatureLimits, _extended_edge, continue_load
from .models import Domain, Polynomial
from .neighbor_band import NeighborBand, add_neighbor_bands

ROOT = Path(__file__).resolve().parents[2]
CONTOUR_TOLERANCES_K = {"RDE-418D4": 0.10, "RDK-408S": 0.001}


@lru_cache(maxsize=1)
def default_low_temperature_limits():
    config = ROOT / "configs/low_temperature.json"
    return LowTemperatureLimits(**json.loads(config.read_text(encoding="utf-8")))


def _source_curves(path, frequency):
    curves = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if int(row["frequency_Hz"]) == frequency:
                stage, load = int(row["stage"]), float(row["load_W"])
                curves.setdefault((stage, load), []).append([float(row["T1_K"]), float(row["T2_K"])])
    return [{"stage": stage, "load_W": load, "xy": path} for (stage, load), path in curves.items()]


def read_single_curve(panel, value, *, inverse=False):
    """Read a vertical (or inverse horizontal) slice of the original PDF strokes."""
    axis = int(inverse)
    other = 1 - axis
    lower, upper = zip(panel["domain_K"], panel["load_limits_W"])
    if value == lower[axis] or value == upper[axis]:
        return (lower if value == lower[axis] else upper)[other], "manufacturer_marker"
    if not lower[axis] < value < upper[axis]:
        raise ValueError("Query outside the single-stage chart")

    # The PDF strokes increase along both axes. In a gap use only its two edges.
    hits, coincident = [], []
    for a, b in panel["raw_segments"]:
        if a[axis] <= value <= b[axis]:
            if a[axis] == b[axis]:
                coincident.extend((a[other], b[other]))
            else:
                fraction = (value - a[axis]) / (b[axis] - a[axis])
                hits.append(a[other] + fraction * (b[other] - a[other]))
        elif lower[axis] <= b[axis] < value and b[other] > lower[other]:
            lower = b
        elif value < a[axis] <= upper[axis] and a[other] < upper[other]:
            upper = a

    # Prefer the vertical stroke itself to tiny overlaps from adjacent strokes.
    hits = coincident or hits
    if hits:
        result = (min(hits) + max(hits)) / 2
        source = "segment_midpoint" if len(hits) > 1 else "manufacturer_curve"
    else:
        fraction = (value - lower[axis]) / (upper[axis] - lower[axis])
        result = lower[other] + fraction * (upper[other] - lower[other])
        source = "segment_gap"
    # The last 60 Hz stroke extends 0.032 W above the nominal 220 W marker.
    if not inverse and result > panel["load_limits_W"][1]:
        return result, "marker_limit"
    return result, source


def _interpolate_chart(xy, curves, i):
    """Intersect a fixed-other-temperature slice with adjacent PDF contours."""
    axis = 1 - i
    low = high = None
    for index, (q, coords) in enumerate(curves):
        for a, b in pairwise(coords):
            if a[axis] == b[axis]:
                continue
            r = (xy[axis] - a[axis]) / (b[axis] - a[axis])
            if not 0 <= r <= 1:
                continue
            t = a[i] + r * (b[i] - a[i])
            if t < xy[i] and (low is None or t > low["t"]):
                low = dict(t=t, q=q, index=index)
            if t > xy[i] and (high is None or t < high["t"]):
                high = dict(t=t, q=q, index=index)
    if low is None or high is None or high["index"] != low["index"] + 1:
        return None
    fraction = (xy[i] - low["t"]) / (high["t"] - low["t"])
    return dict(low=low, high=high, fraction=fraction, load=low["q"] + fraction * (high["q"] - low["q"]))


class OperatingMap:
    """Estimate nonnegative available power on the bounded cold side of a published map."""

    def __init__(self, machine: str, frequency: int, *, limits: LowTemperatureLimits | None = None):
        if machine not in (*CONTOUR_TOLERANCES_K, "RDK-400B") or frequency not in (50, 60):
            raise ValueError("Choose a supported cryocooler and 50 or 60 Hz.")
        self.machine, self.frequency = machine, int(frequency)
        self.limits = limits or default_low_temperature_limits()
        self.neighbor_bands = []
        folder = ROOT / "cryocoolers" / machine
        path = folder / "outputs/models" / f"capacity_map_{self.frequency}hz.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        domain = record["domain"]
        self.stages = record["stages"]
        self.method_name = record["selected_method"]
        parameters = record["parameters_by_stage"]
        if self.stages == 1:
            self.temperature_limits = domain["temperature_K"]
            self.single_panel = parameters[0] | {"domain_K": self.temperature_limits}
            return
        self.domain = Domain(Polygon(domain["temperature_K"]), domain["tolerance_K"])
        self.contour_tolerance = CONTOUR_TOLERANCES_K[machine]
        curves = _source_curves(folder / "data/interim/source_curves.csv", self.frequency)
        self.source_curves = curves
        self.contours = [sorted((c["load_W"], c["xy"]) for c in curves if c["stage"] == stage)
                         for stage in (1, 2)]
        self.models = [Polynomial.from_dict(model) for model in parameters]
        self.curves = [[(curve["load_W"], LineString(curve["xy"])) for curve in curves
                        if curve["stage"] == stage] for stage in (1, 2)]
        self.load_limits = [(min(load for load, _ in stage), max(load for load, _ in stage))
                            for stage in self.curves]
        self.cold_side = LowTemperatureDomain(self.domain, curves, self.load_limits, self.limits)
        if self.machine == "RDE-418D4" or self.frequency == 60:
            calibration = yaml.safe_load((folder / "configs/calibration.yaml").read_text(encoding="utf-8"))
            source = calibration["source_calibration"]
            panel = source.get("panels", source)[self.frequency]
            spans = np.ptp([panel["T1_limits"], panel["T2_limits"]], axis=1)
            self.neighbor_bands = add_neighbor_bands(self.cold_side, curves, spans, self.domain.tolerance_K)

        self.interpolation_bands = self.neighbor_bands or add_neighbor_bands(
            self.cold_side, curves, None, self.domain.tolerance_K)

        if machine == "RDK-408S" and frequency == 50:
            line = _extended_edge(dict(self.contours[1])[8.0], 0, self.cold_side.bounds, self.domain.tolerance_K)
            self.interpolation_bands[1].upper = NeighborBand(1, 8.0, line)

    def _raw_load(self, xy):
        return [float(model.predict(xy)[0]) for model in self.models]

    def _read_chart(self, point, raw):
        loads, sources = raw.copy(), ["in_domain_fit"] * 2
        for i, curves in enumerate(self.curves):
            best = self.contour_tolerance
            for load, line in curves:
                distance = line.distance(point)
                if distance <= best:
                    best = distance
                    loads[i], sources[i] = load, "manufacturer_curve"
        return loads, sources

    def predict_load(self, T1: float, T2: float | None = None, *, method: str = "interpolate") -> dict:
        if method not in ("interpolate", "fit", "legacy"):
            raise ValueError("method must be 'interpolate', 'fit' or 'legacy'.")
        if (T2 is None) != (self.stages == 1):
            raise ValueError(f"{self.machine} requires {self.stages} temperature(s).")
        xy = np.array([T1] if T2 is None else [T1, T2], dtype=float)
        result = {
            "machine": self.machine, "frequency_Hz": self.frequency,
            "T1_K": float(xy[0]), "T2_K": None if T2 is None else float(xy[1]),
            "Q1_raw_W": None, "Q2_raw_W": None, "Q1_W": None, "Q2_W": None,
            "region": None, "status": "outside_calibration_domain",
            "in_calibration_domain": False, "extrapolated": False,
            "clipped": [False] * self.stages, "sources": [None] * self.stages, "warnings": [],
        }
        if not np.isfinite(xy).all():
            raise ValueError("Temperatures must be finite.")
        if self.stages == 1:
            lo, hi = self.temperature_limits
            if lo <= xy[0] <= hi:
                q, source = read_single_curve(self.single_panel, float(xy[0]))
                return result | {"Q1_raw_W": q, "Q1_W": min(q, self.single_panel["load_limits_W"][1]),
                                 "status": "ok",
                                 "in_calibration_domain": True, "sources": [source],
                                 "clipped": [source == "marker_limit"]}
            if 0 < xy[0] < lo and lo - xy[0] <= self.limits.max_T1_offset_K:
                return result | {"Q1_W": 0.0, "status": "low_temperature_zero",
                                 "clipped": [True], "sources": ["zeroed"]}
            return result

        point = Point(xy)
        tolerance = self.domain.tolerance_K
        distance = self.domain.boundary.distance(point)
        if distance <= tolerance:
            raw = self._raw_load(xy)
            loads, sources = self._read_chart(point, raw)
            result.update(status="ok", in_calibration_domain=True)
            if method == "interpolate":
                result["spans"] = [None, None]
                for i, source in enumerate(sources):
                    if source == "manufacturer_curve":
                        continue
                    span = _interpolate_chart(xy.tolist(), self.contours[i], i)
                    result["spans"][i] = span
                    loads[i] = span["load"] if span else None
                    sources[i] = "chart_interpolation" if span else "neighbor_unavailable"
                    if not span:
                        result["warnings"].append(f"Q{i+1}_missing_contours")
            for i, source in enumerate(sources):
                if source == "in_domain_fit" and self.models[i].jacobian(xy)[0, i] < -1e-8:
                    result["warnings"].append(f"Q{i+1}_negative_slope")
        else:
            margins = self.cold_side.margins(xy, self.cold_side.cold)
            region = self.cold_side.classify(xy, margins)
            if region is None:
                return result
            raw = self._raw_load(xy)
            result.update(status="extrapolated", region=region, extrapolated=True)
            result["warnings"].extend(f"Q{i}_boundary_model_conflict" for i, (margin, q) in
                                      enumerate(zip(margins, raw, strict=True), 1)
                                      if (margin < -1e-9 and q > 1e-8) or
                                      (margin > 1e-9 and q < -1e-8) or
                                      (abs(margin) <= 1e-9 and abs(q) > 1e-8))
            if method == "fit":
                clipped = [q < 0 or bool(m <= 1e-9) for q, m in zip(raw, margins, strict=True)]
                for i, q in enumerate(raw):
                    if q < 0:
                        result["warnings"].append(f"Q{i+1}_negative_fit")
                    if margins[i] > 1e-9 and q > self.load_limits[i][1]:
                        result["warnings"].append(f"Q{i+1}_outside_chart_load")
                for i, zero in enumerate(clipped):
                    if not zero and self.models[i].jacobian(xy)[0, i] < -1e-8:
                        result["warnings"].append(f"Q{i+1}_negative_slope")
                return result | {"Q1_raw_W": raw[0], "Q2_raw_W": raw[1], "clipped": clipped,
                                 "Q1_W": 0.0 if clipped[0] else raw[0], "Q2_W": 0.0 if clipped[1] else raw[1],
                                 "sources": ["zeroed" if zero else "outside_fit" for zero in clipped]}
            if method == "interpolate" or self.neighbor_bands:
                stages = [band.estimate(xy, margin)
                          for band, margin in zip(self.interpolation_bands, margins, strict=True)]
                if method == "interpolate":
                    result["spans"] = [stage[3] for stage in stages]
                for i, (_, _, warning, _) in enumerate(stages, 1):
                    if warning:
                        result["warnings"].append(f"Q{i}_{warning}")
                return result | {"Q1_raw_W": raw[0], "Q2_raw_W": raw[1],
                                 "Q1_W": stages[0][0], "Q2_W": stages[1][0],
                                 "clipped": [stage[1] == "zeroed" for stage in stages],
                                 "sources": [stage[1] for stage in stages]}
            depth = distance - tolerance
            width = self.limits.transition_K
            boundary_loads = [0.0, 0.0]
            if depth < width and region != "C":
                edge = self.domain.boundary.exterior
                closest = np.asarray(edge.interpolate(edge.project(point)).coords[0])
                anchor = closest + (xy - closest) * (tolerance / distance)
                boundary_loads, _ = self._read_chart(Point(anchor), self._raw_load(anchor))
            loads = [continue_load(q, anchor, margin, depth, width)
                     for q, anchor, margin in zip(raw, boundary_loads, margins, strict=True)]
            clipped = [load == 0 for load in loads]
            sources = ["zeroed" if zero else "outside_estimate" for zero in clipped]
            result["clipped"] = clipped
            result["warnings"].extend(f"Q{i}_negative_legacy_edge" for i, (margin, anchor) in
                                      enumerate(zip(margins, boundary_loads, strict=True), 1)
                                      if margin > 1e-9 and anchor < -1e-8)
        result["warnings"].extend(f"Q{i}_outside_chart_load" for i, (q, (lo, hi)) in
                                  enumerate(zip(loads, self.load_limits, strict=True), 1)
                                  if q is not None and (q < lo - 1e-8 or q > hi + 1e-8))
        return result | {"Q1_raw_W": raw[0], "Q2_raw_W": raw[1],
                         "Q1_W": loads[0], "Q2_W": loads[1], "sources": sources}


@lru_cache(maxsize=12)
def _operating_map(machine, frequency, limits):
    return OperatingMap(machine, frequency, limits=limits)


def predict_operating_load(machine: str, frequency: int, T1: float, T2: float | None = None, *,
                           method: str = "interpolate", limits: LowTemperatureLimits | None = None) -> dict:
    """Match the viewer's interpolation or fit, or use legacy for historical Python results."""
    return _operating_map(machine, frequency, limits).predict_load(T1, T2, method=method)
