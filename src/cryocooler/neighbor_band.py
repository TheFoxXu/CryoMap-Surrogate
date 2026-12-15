"""Bounded interpolation between a sampled 0 W fit and its nearest source contour."""
from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import Ridge

from .digitize import arc_sample
from .low_temperature import _extended_edge


@dataclass
class NeighborBand:
    stage: int
    load_W: float
    line: np.ndarray
    source_ranges_K: list
    max_offset_K: float

    def estimate(self, xy, margin):
        other = 1 - self.stage
        temperature = xy[other]
        zero_K = xy[self.stage] - margin
        neighbor_K = np.interp(temperature, self.line[:, other], self.line[:, self.stage])

        def supports(bounds):
            return bounds[0] - self.max_offset_K <= temperature <= bounds[1] + self.max_offset_K

        if not supports(self.source_ranges_K[0]):
            return None, "neighbor_unavailable", "zero_line_support_exceeded"
        if margin <= 1e-9:
            return 0.0, "zeroed", None
        if not supports(self.source_ranges_K[1]):
            return None, "neighbor_unavailable", "neighbor_line_support_exceeded"
        if neighbor_K <= zero_K:
            return None, "neighbor_unavailable", "invalid_neighbor_order"
        if xy[self.stage] > neighbor_K + 1e-9:
            return None, "neighbor_unavailable", "above_neighbor_band"
        return float(self.load_W * min(1, margin / (neighbor_K - zero_K))), "neighbor_estimate", None

    def serialize(self):
        axis = 1 - self.stage
        lo, hi = self.source_ranges_K[1]
        paths = []
        for start, end in [(max(self.line[0, axis], lo - self.max_offset_K), lo),
                           (hi, min(self.line[-1, axis], hi + self.max_offset_K))]:
            nodes = np.array([start, end])
            path = np.column_stack([nodes, np.interp(nodes, self.line[:, axis], self.line[:, self.stage])])
            paths.append((path[:, ::-1] if axis == 1 else path).tolist())
        return {"load_W": self.load_W, "line": self.line.tolist(),
                "source_ranges_K": self.source_ranges_K, "max_offset_K": self.max_offset_K,
                "extensions": paths}


def add_neighbor_bands(domain, curves, axis_spans, tolerance):
    """Keep the existing zero edges when axis_spans is None, otherwise refit them."""
    bands = []
    for i in range(2):
        axis = 1 - i
        stage = [curve for curve in curves if curve["stage"] == i + 1]
        zero = np.asarray(next(curve["xy"] for curve in stage if curve["load_W"] == 0))
        neighbor = min((curve for curve in stage if curve["load_W"] > 0),
                       key=lambda curve: curve["load_W"])
        zero_range = [float(zero[:, axis].min()), float(zero[:, axis].max())]
        if axis_spans is not None:
            points = arc_sample(zero, axis_spans, 50)
            center, scale = points[:, axis].mean(), points[:, axis].std()
            z = (points[:, axis] - center) / scale
            ridge = Ridge(alpha=0.01).fit(np.column_stack([z, z**2]), points[:, i],
                                         sample_weight=np.full(len(points), 1 / len(points)))
            grid = np.unique(np.r_[np.linspace(*domain.bounds[:, axis], 4097), zero_range])
            z = (grid - center) / scale
            value = ridge.predict(np.column_stack([z, z**2]))
            edge = np.column_stack([grid, value])
            domain.cold[i] = edge[:, ::-1] if axis == 1 else edge
            domain.extensions[i] = [domain.cold[i][grid <= zero_range[0]].tolist(),
                                    domain.cold[i][grid >= zero_range[1]].tolist()]
        neighbor_line = np.asarray(neighbor["xy"])
        neighbor_range = [float(neighbor_line[:, axis].min()), float(neighbor_line[:, axis].max())]
        bands.append(NeighborBand(i, neighbor["load_W"],
                                  _extended_edge(neighbor_line, axis, domain.bounds, tolerance),
                                  [zero_range, neighbor_range], float(domain.offsets[axis])))
    return bands
