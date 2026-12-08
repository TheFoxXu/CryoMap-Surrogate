"""Bounded continuation of the manufacturer's two-stage zero-load edges."""
from dataclasses import dataclass
import math

import numpy as np
from shapely.affinity import scale
from shapely.geometry import LineString, Point, Polygon, box


@dataclass(frozen=True)
class LowTemperatureLimits:
    """Engineering limits in K. Offsets are scaled axes of the distance to the chart."""

    max_T1_offset_K: float = 6.0
    max_T2_offset_K: float = 1.5
    transition_K: float = 0.5

    def __post_init__(self):
        if any(not math.isfinite(value) or value <= 0 for value in
               (self.max_T1_offset_K, self.max_T2_offset_K, self.transition_K)):
            raise ValueError("Low-temperature limits and transition must be finite and positive.")


def _extended_edge(points, axis, bounds, tolerance):
    """Extend a chart edge using a secant over up to 2 K at each end."""
    points = np.asarray(points)
    if points[0, axis] > points[-1, axis]:
        points = points[::-1]
    # Remove millikelvin digitization reversals from the classification graph.
    keep = np.r_[True, points[1:, axis] > np.maximum.accumulate(points[:-1, axis])]
    if not keep[-1] or np.any(np.maximum.accumulate(points[:, axis]) - points[:, axis] > 2 * tolerance):
        raise ValueError("The capacity boundary is not a graph in its transverse temperature.")
    points = points[keep]
    u, v = points[:, axis], points[:, 1 - axis]
    span = min(2.0, u[-1] - u[0])
    lo, hi = bounds[:, axis]
    left = v[0] + (lo - u[0]) * (np.interp(u[0] + span, u, v) - v[0]) / span
    right = v[-1] + (hi - u[-1]) * (v[-1] - np.interp(u[-1] - span, u, v)) / span
    path = np.column_stack((np.r_[lo, u, hi], np.r_[left, v, right]))
    return path[:, ::-1] if axis == 1 else path


def _less_than(path, axis, bound):
    a, b = path[[0, -1]].copy()
    a[axis] = b[axis] = bound
    return Polygon([*path, b, a])


def _parts(geometry, kind):
    if geometry.geom_type == kind:
        if not geometry.is_empty:
            yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from _parts(part, kind)


class LowTemperatureDomain:
    """Use cold-side signs, warm-side limits, and a finite anisotropic distance."""

    def __init__(self, domain, curves, load_limits, limits):
        self.limits = limits
        self.outline = domain.boundary
        self.offsets = np.array([limits.max_T1_offset_K, limits.max_T2_offset_K])
        self.scaled_outline = scale(self.outline, *(1 / self.offsets), origin=(0, 0))
        self.bounds = np.asarray(self.outline.bounds).reshape(2, 2) + [-self.offsets, self.offsets]
        self.cold = []
        self.warm = []
        self.extensions = []
        for index, loads in enumerate(load_limits):
            for load, edges in zip(loads, (self.cold, self.warm), strict=True):
                (curve,) = [c for c in curves if c["stage"] == index + 1 and c["load_W"] == load]
                edge = _extended_edge(curve["xy"], 1 - index, self.bounds, domain.tolerance_K)
                edges.append(edge)
                if load == 0:
                    self.extensions.append([edge[:2].tolist(), edge[-2:].tolist()])

    def margins(self, xy, edges):
        return [xy[i] - np.interp(xy[1 - i], edge[:, 1 - i], edge[:, i])
                for i, edge in enumerate(edges)]

    def classify(self, xy, cold_margins):
        first, second = (margin < -1e-9 for margin in cold_margins)
        if (not (first or second) or np.any(xy <= 0)
                or any(margin > 1e-9 for margin in self.margins(xy, self.warm))
                or self.scaled_outline.distance(Point(xy / self.offsets)) > 1 + 1e-12):
            return None
        return "C" if first and second else "A" if first else "B"

    def display(self):
        """Polygons for the viewer and the scientific schematic."""
        all_edges = [*self.cold, *self.warm]
        floor = np.minimum(self.bounds[0], np.min(np.concatenate(all_edges), axis=0)) - 1
        first, second, warm1, warm2 = [_less_than(edge, i % 2, floor[i % 2])
                                      for i, edge in enumerate(all_edges)]
        buffer = scale(self.scaled_outline.buffer(1, quad_segs=64), *self.offsets, origin=(0, 0))
        positive = box(*np.maximum(self.bounds[0], 0), *self.bounds[1])
        extension = buffer.intersection(positive).intersection(warm1).intersection(warm2).difference(self.outline)
        regions = {name: extension.intersection(shape) for name, shape in
                   [("A", first.difference(second)), ("B", second.difference(first)),
                    ("C", first.intersection(second))]}
        return {name: [list(p.exterior.coords) for p in _parts(geometry, "Polygon")]
                for name, geometry in regions.items()}

    def serialize(self):
        regions = self.display()
        # Draw extension segments only over the bounded preview area.
        bounds = box(*np.maximum(self.bounds[0], 0), *self.bounds[1])
        allowed = scale(self.scaled_outline.buffer(1, quad_segs=64), *self.offsets, origin=(0, 0))
        allowed = allowed.intersection(bounds)
        extensions = [[list(line.coords) for path in paths
                       for line in _parts(LineString(path).intersection(allowed), "LineString")]
                      for paths in self.extensions]
        return {"offsets_K": self.offsets.tolist(), "transition_K": self.limits.transition_K,
                "cold": [edge.tolist() for edge in self.cold], "warm": [edge.tolist() for edge in self.warm],
                "extensions": extensions, "regions": regions}


def smoothstep(value):
    t = min(1.0, max(0.0, value))
    return t * t * (3 - 2 * t)


def continue_load(raw, boundary_load, margin, depth, width):
    """Blend the retained stage from the old domain edge and taper to its own 0 W line."""
    if margin <= 1e-9:
        return 0.0
    weight = smoothstep(depth / width)
    fit = max(0.0, raw) * smoothstep(margin / width)
    anchor = max(0.0, boundary_load) * smoothstep(margin / min(width, depth))
    return (1 - weight) * anchor + weight * fit
