"""Decode verified PDF paths, calibrate their axes and sample the original geometry."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

import numpy as np
from numpy.typing import NDArray
import pandas as pd
import pymupdf
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points
import yaml

XY = ["T1_K", "T2_K"]
Array = NDArray[np.float64]


@dataclass
class Axes:
    slopes: Array
    offsets: Array
    limits: Array
    tick_residual_pt: Array

    def temperature(self, points: Array) -> Array:
        return np.asarray(points) * self.slopes + self.offsets

    def pdf(self, temperature: Array) -> Array:
        return (np.asarray(temperature) - self.offsets) / self.slopes


@dataclass
class Contour:
    stage: int
    load: float
    seq: int
    start: int
    stop: int
    width: float
    pdf_points: Array

    @property
    def id(self) -> str:
        return f"Q{self.stage}_{self.load:g}W"


@dataclass
class Chart:
    frequency: int
    source_page: int
    frame: tuple
    axes: Axes
    contours: list[Contour]
    outline: Polygon
    labels: list[tuple]
    raw_path: Path

    def temperature_curves(self):
        for contour in self.contours:
            yield contour, self.axes.temperature(contour.pdf_points)


def calibrate(paths: dict, mapping: dict) -> Axes:
    frame = paths[mapping["frame"]]["rect"]
    limits = np.asarray([mapping["T1_limits"], mapping["T2_limits"]])
    slopes, offsets, residuals = [], [], []
    ticks = [
        [frame.x0, *[paths[i]["rect"].x0 for i in mapping["x_ticks"][1:-1]], frame.x1],
        [frame.y1, *[paths[i]["rect"].y0 for i in mapping["y_ticks"][1:-1]], frame.y0],
    ]
    for points, values in zip(ticks, limits):
        temperatures = np.linspace(*values, len(points))
        slope, offset = np.polyfit(points, temperatures, 1)
        slopes.append(slope)
        offsets.append(offset)
        residuals.append(np.max(np.abs((temperatures - offset) / slope - points)))
    return Axes(np.array(slopes), np.array(offsets), limits, np.array(residuals))


def sample_path(items: list, subdivisions: int) -> Array:
    """Evaluate PDF cubic Bézier control points and preserve linear segments."""
    parameter = np.linspace(0, 1, subdivisions + 1)
    weights = np.array([(1-parameter)**3, 3*parameter*(1-parameter)**2,
                        3*parameter**2*(1-parameter), parameter**3]).T
    sections = []
    for op, *points in items:
        vertices = np.asarray([tuple(p) for p in points])
        if op == "l":
            section = vertices
        elif op == "c":
            section = weights @ vertices
        else:
            raise ValueError(f"Unsupported path operator {op!r}")
        if sections and np.linalg.norm(sections[-1][-1] - section[0]) > 0.005:
            raise ValueError("Contour contains a discontinuity")
        sections.append(section if not sections else section[1:])
    return np.concatenate(sections)


def blue_stroke(path: dict) -> bool:
    return (path["color"] is not None
            and np.allclose(path["color"], (0.220, 0.493, 0.757), atol=0.003)
            and 0.63 < path["width"] < 0.67 and path["dashes"] == "[] 0")


def read_charts(pdf: Path, calibration: Path, subdivisions: int) -> dict[int, Chart]:
    mapping = yaml.safe_load(calibration.read_text(encoding="utf-8"))
    result = {}
    with pymupdf.open(pdf) as document:
        for frequency, panel in mapping.items():
            page = document[panel["page"] - 1]
            paths = {p["seqno"]: p for p in page.get_drawings()}
            axes = calibrate(paths, panel)
            frame = tuple(paths[panel["frame"]]["rect"])
            labels = [w[:5] for w in page.get_text("words")
                      if re.fullmatch(r"\d+W", w[4]) and frame[1] <= w[1] <= frame[3]]
            contours = []
            for stage, load, seq, start, stop in panel["contours"]:
                path = paths[seq]
                if not blue_stroke(path):
                    raise ValueError(f"Review calibration for {frequency} Hz path {seq}")
                contours.append(Contour(stage, load, seq, start, stop, path["width"],
                                        sample_path(path["items"][start:stop], subdivisions)))
            if Counter(f"{c.load:g}W" for c in contours) != Counter(w[4] for w in labels):
                raise ValueError(f"Label inventory changed for {frequency} Hz")
            outline = Polygon(axes.temperature(sample_path(paths[panel["outline"]]["items"],
                                                           subdivisions)))
            if not outline.is_valid:
                raise ValueError(f"Invalid chart boundary at {frequency} Hz")
            result[frequency] = Chart(frequency, panel["page"], frame, axes, contours,
                                      outline, labels, pdf)
    return result


def arc_sample(points: Array, axis_spans: Array, count: int) -> Array:
    lengths = np.linalg.norm(np.diff(points, axis=0) / axis_spans, axis=1)
    distance = np.r_[0, np.cumsum(lengths)]
    keep = np.r_[True, np.diff(distance) > 0]
    stations = np.linspace(0, distance[-1], count)
    return np.column_stack([np.interp(stations, distance[keep], coordinate[keep])
                            for coordinate in points.T])


def sampled(chart: Chart, count: int) -> dict[int, pd.DataFrame]:
    if count < 2:
        raise ValueError("Sample count must be at least 2")
    groups = {1: [], 2: []}
    for contour, temperatures in chart.temperature_curves():
        locations = arc_sample(temperatures, np.ptp(chart.axes.limits, axis=1), count)
        rows = pd.DataFrame(locations, columns=XY)
        groups[contour.stage].append(rows.assign(
            load_W=contour.load, contour_id=contour.id, frequency_Hz=chart.frequency,
            source_page=chart.source_page, sampling_method="normalized_equal_arc_length",
        ))
    return {stage: pd.concat(tables, ignore_index=True) for stage, tables in groups.items()}


def intersections(chart: Chart) -> pd.DataFrame:
    """Find centerline intersections; reconcile near-miss joins within half a stroke."""
    rows = []
    lines = [(c, LineString(c.pdf_points)) for c in chart.contours]
    for first, a in lines:
        if first.stage != 1:
            continue
        for second, b in lines:
            if second.stage != 2:
                continue
            overlap = a.intersection(b)
            candidates = list(shapely.get_parts(overlap))
            tolerance = (first.width + second.width) / 4
            if len(candidates) == 1 and isinstance(candidates[0], Point):
                xy = np.array(candidates[0].coords[0])
                method, gap = "centerline", 0.0
            elif overlap.is_empty:
                u, v = nearest_points(a, b)
                gap = u.distance(v)
                if gap > tolerance:
                    continue
                xy = (np.array(u.coords[0]) + np.array(v.coords[0])) / 2
                method = "within_half_stroke"
            elif all(isinstance(point, Point) for point in candidates):
                gap = max(u.distance(v) for u in candidates for v in candidates)
                if gap > tolerance:
                    raise ValueError(f"Review separated crossings: {first.id}, {second.id}")
                xy = np.mean([point.coords[0] for point in candidates], axis=0)
                method = "stroke_cluster"
            else:
                raise ValueError(f"Review ambiguous intersection {first.id}, {second.id}: {overlap}")
            temperature = chart.axes.temperature(xy)
            rows.append(dict(zip(XY, temperature)) | {
                "Q1_W": first.load, "Q2_W": second.load, "frequency_Hz": chart.frequency,
                "source_page": chart.source_page, "intersection_method": method,
                "gap_pt": gap, "pdf_x_pt": xy[0], "pdf_y_pt": xy[1],
            })
    return pd.DataFrame(rows)


def inspect_pdf(pdf: Path) -> dict:
    with pymupdf.open(pdf) as document:
        return {
            "sha256": sha256(pdf.read_bytes()).hexdigest(),
            "pages": [{
                "page": page.number + 1, "size_pt": tuple(page.rect)[2:],
                "images": len(page.get_image_info()), "text": page.get_text(),
                "drawings": [{
                    "seqno": p["seqno"], "type": p["type"], "stroke": p["color"],
                    "fill": p["fill"], "width_pt": p["width"], "dashes": p["dashes"],
                    "bbox_pt": tuple(p["rect"]),
                    "operators": dict(Counter(item[0] for item in p["items"])),
                    "items": [[op, *[tuple(v) if isinstance(
                        v, (pymupdf.Point, pymupdf.Rect)) else v for v in values]]
                              for op, *values in p["items"] if op != "qu"],
                } for p in page.get_drawings()],
            } for page in document],
        }
