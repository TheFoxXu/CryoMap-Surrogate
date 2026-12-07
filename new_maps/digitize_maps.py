"""Extract the verified SHI vector graphics and save their source alignment."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pymupdf
from shapely.geometry import LineString, Polygon
import yaml

from cryocooler.digitize import Chart, Contour, blue_stroke, calibrate, sample_path

ROOT = Path(__file__).resolve().parent
MACHINES = ("RDK-400B", "RDE-418D4")
STAGE_COLORS = ("#d95821", "#008472")


def read_source(machine):
    folder = ROOT / machine
    config = yaml.safe_load((folder / "configs/calibration.yaml").read_text(encoding="utf-8"))
    pdf = folder / "data/raw" / config["source"]
    if sha256(pdf.read_bytes()).hexdigest() != config["sha256"]:
        raise ValueError(f"Unexpected source PDF: {pdf}")
    return config, pdf


def read_dual(config, pdf, subdivisions):
    charts = {}
    with pymupdf.open(pdf) as document:
        page = document[config["source_page"] - 1]
        paths = {item["seqno"]: item for item in page.get_drawings()}
        for frequency, panel in config["panels"].items():
            frame = tuple(paths[panel["frame"]]["rect"])
            axes = calibrate(paths, panel)
            labels = [word[:5] for word in page.get_text("words")
                      if re.fullmatch(r"[\d.]+W", word[4]) and frame[1] <= word[1] <= frame[3]]
            curves = []
            for stage, load, seq, start, stop in panel["contours"]:
                path = paths[seq]
                if not blue_stroke(path):
                    raise ValueError(f"Unexpected stroke on path {seq}")
                points = sample_path(path["items"][start:stop], subdivisions)
                curves.append(Contour(stage, load, seq, start, stop, path["width"], points))
            if Counter(word[4] for word in labels) != Counter(f"{c.load:g}W" for c in curves):
                raise ValueError(f"Load label inventory changed at {frequency} Hz")
            outline = axes.temperature(sample_path(paths[panel["outline"]]["items"], subdivisions))
            boundary = Polygon(outline)
            if not boundary.is_valid:
                raise ValueError(f"Invalid boundary at {frequency} Hz")
            charts[frequency] = Chart(frequency, config["source_page"], frame, axes,
                                      curves, boundary, labels, pdf)
    return charts


def read_single(config, pdf):
    panels = {}
    with pymupdf.open(pdf) as document:
        page = document[config["source_page"] - 1]
        paths = {path["seqno"]: path for path in page.get_drawings()}
        frame = tuple(paths[config["frame"]]["rect"])
        axes = calibrate(paths, config | {"T1_limits": config["T_limits"], "T2_limits": config["Q_limits"]})
        for frequency, panel in config["panels"].items():
            rows = []
            for start, stop in panel["path_ranges"]:
                for seq in range(start, stop + 1):
                    path = paths[seq]
                    if path["items"][0][0] != "l" or len(path["items"]) != 1:
                        raise ValueError(f"Unexpected line operator on {seq}")
                    points = sample_path(path["items"], 1)
                    coords = axes.temperature(points)
                    rows.append([seq, *points.ravel(), *coords.ravel(), path["width"]])
            names = ["source_path", "x0_pt", "y0_pt", "x1_pt", "y1_pt",
                     "T0_K", "Q0_W", "T1_K", "Q1_W", "stroke_width_pt"]
            segments = pd.DataFrame(rows, columns=names)
            rows = []
            for seq, load in zip(panel["marker_paths"], panel["marker_loads_W"], strict=True):
                x0, y0, x1, y1 = paths[seq]["rect"]
                xy = [(x0 + x1) / 2, (y0 + y1) / 2]
                t, q = axes.temperature(xy)
                rows.append([seq, *xy, t, q, load])
            markers = pd.DataFrame(rows, columns=["source_path", "x_pt", "y_pt", "T_K",
                                                  "marker_Q_W", "grid_load_W"])
            if (np.abs(markers.marker_Q_W - markers.grid_load_W) > 2.5).any():
                raise ValueError(f"Marker far from assigned load at {frequency} Hz")
            panels[frequency] = (segments, markers)
    return frame, axes, panels


def overlay(pdf, page_number, frame, curves, destination, markers=(), nodes=()):
    clip = pymupdf.Rect(frame[0] - 43, frame[1] - 7, frame[2] + 16, frame[3] + 36)
    with pymupdf.open(pdf) as document:
        pixmap = document[page_number - 1].get_pixmap(matrix=pymupdf.Matrix(4, 4), clip=clip)
    extent = np.array([pixmap.x, pixmap.x + pixmap.width,
                       pixmap.y + pixmap.height, pixmap.y]) / 4
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3)
    fig, ax = plt.subplots(figsize=(10, 10 * pixmap.height / pixmap.width), layout="constrained")
    ax.imshow(image, extent=extent)
    for points, color, label in curves:
        ax.plot(*points.T, "--", color=color, lw=0.9, label=label)
    for points, color, label in markers:
        ax.scatter(*points.T, marker="+", color=color, s=27, label=label)
    if len(nodes):
        ax.scatter(*np.asarray(nodes).T, s=12, facecolors="none", edgecolors="#633b89",
                   linewidths=0.7, label="Load intersections")
    ax.set(xlim=extent[:2], ylim=extent[2:])
    ax.axis("off")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.065), ncol=3, frameon=False)
    fig.savefig(destination, dpi=180)
    plt.close(fig)


def dual_geometry_qa(chart, finer, nodes):
    shift = []
    for curve, fine in zip(chart.contours, finer.contours, strict=True):
        shift.append(LineString(curve.pdf_points).hausdorff_distance(LineString(fine.pdf_points)))
    return {"frame_pt": chart.frame, "axis_slope_K_per_pt": chart.axes.slopes.tolist(),
            "axis_offset_K": chart.axes.offsets.tolist(),
            "tick_max_residual_pt": chart.axes.tick_residual_pt.tolist(),
            "temperature_bounds_K": chart.outline.bounds, "contour_count": len(chart.contours),
            "max_bezier_refinement_shift_pt": max(shift), "intersections": len(nodes),
            "intersection_methods": nodes.intersection_method.value_counts().to_dict(),
            "max_join_gap_pt": float(nodes.gap_pt.max())}
