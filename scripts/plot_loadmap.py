"""Draw the RDK-408S load map with digitized boundaries and fitted interior contours."""
import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import sys

from contourpy import contour_generator
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from shapely import get_parts
from shapely.geometry import LineString
import yaml

from cryocooler.digitize import Array, Chart, XY, read_charts, sampled
from cryocooler.figures import COLORS, INK, MUTED, SETTINGS, plt
from cryocooler.models import Polynomial, fit_polynomial
from cryocooler.module_data import PUBLISHED_DEGREES, RDK408S_PDF
from download_data import ROOT, download


@dataclass
class LoadContour:
    stage: int
    load: float
    boundary: bool
    paths: list[Array]


def read_loadmap_inputs() -> tuple[dict[int, Chart], dict]:
    config = yaml.safe_load((ROOT / "configs/default.yaml").read_text(encoding="utf-8"))
    pdf = ROOT / RDK408S_PDF
    charts = read_charts(download(pdf, pdf), ROOT / "configs/calibration.yaml",
                         config["bezier_subdivisions"])
    return charts, config


def internal_paths(generator, load, outline):
    """Clip the fitted isoline segments to the original temperature domain."""
    paths = []
    for segment in generator.lines(load):
        clipped = LineString(segment).intersection(outline)
        paths.extend(np.asarray(part.coords) for part in get_parts(clipped)
                     if part.geom_type == "LineString")
    return paths


def fit_loadmap_models(samples: dict[int, pd.DataFrame], *,
                       published_hz: int | None = None) -> dict[int, Polynomial]:
    models = {}
    for stage, data in samples.items():
        degree, weights = 2, None
        if published_hz is not None:
            degree = PUBLISHED_DEGREES["RDK-408S"][published_hz][stage - 1]
        elif stage == 1:
            loads = data.load_W
            weights = np.where(loads.isin((loads.min(), loads.max())), 3., 1.)
        models[stage] = fit_polynomial(data[XY].to_numpy(), data.load_W.to_numpy(), degree,
                                       sample_weight=weights)
    return models


def loadmap_curves(chart: Chart, samples_per_contour: int, *,
                   stage1_cubic: bool = False) -> tuple[dict[int, Polynomial], list[LoadContour]]:
    left, bottom, right, top = chart.outline.bounds
    t1 = np.linspace(left, right, 601)
    t2 = np.linspace(bottom, top, 601)
    xx, yy = np.meshgrid(t1, t2)
    grid = np.column_stack((xx.ravel(), yy.ravel()))
    samples = sampled(chart, samples_per_contour)
    source_paths = {(contour.stage, contour.load): path
                    for contour, path in chart.temperature_curves()}
    models = fit_loadmap_models(samples, published_hz=chart.frequency if stage1_cubic else None)
    curves = []
    for stage, data in samples.items():
        loads = sorted(data.load_W.unique())
        limits = (loads[0], loads[-1])
        model = models[stage]
        generator = contour_generator(x=t1, y=t2, z=model.predict(grid).reshape(xx.shape))
        for load in loads:
            boundary = load in limits
            paths = ([source_paths[stage, load]] if boundary
                     else internal_paths(generator, load, chart.outline))
            if not paths:
                raise ValueError(f"Missing {chart.frequency} Hz stage {stage} isoline at {load:g} W")
            curves.append(LoadContour(stage, load, boundary, paths))
    return models, curves


def contour_label(curve: LoadContour, *, stage1_cubic: bool = False) -> tuple[tuple, tuple, str]:
    stage, load = curve.stage, curve.load
    if stage == 1:
        height = 16.4 if curve.boundary else 14.9
        guide = LineString([(20, height), (100, height)])
        offset = (6, 0) if load == 0 else (-6, 0)
        align = "left" if offset[0] > 0 else "right"
    else:
        temperature = {0: 30 if stage1_cubic else 36, 4: 66, 8: 70, 20: 60}[load]
        guide = LineString([(temperature, 6), (temperature, 22)])
        offset, align = (0, 7.5), "center"
    line = max((LineString(path) for path in curve.paths), key=lambda path: path.length)
    position = line.intersection(guide)
    if position.geom_type != "Point" or position.is_empty:
        position = line.interpolate(.5, normalized=True)
    return (position.x, position.y), offset, align


def plot_panel(ax, chart: Chart, samples_per_contour: int, *, stage1_cubic: bool = False) -> list[tuple]:
    ax.set(xlim=(20, 100), ylim=(6, 22),
           xticks=np.arange(20, 101, 10), yticks=np.arange(6, 23, 2))
    ax.grid(False)
    ax.fill(*chart.outline.exterior.xy, color="#F0F5F9", zorder=0)
    models, curves = loadmap_curves(chart, samples_per_contour, stage1_cubic=stage1_cubic)
    vertices = []
    for curve in curves:
        stage, load, boundary = curve.stage, curve.load, curve.boundary
        curve_source = "manufacturer_boundary" if boundary else "fitted_interior"
        fit_degree = None if boundary else int(models[stage].powers.sum(axis=1).max())
        for segment_id, path in enumerate(curve.paths, 1):
            ax.plot(*path.T, color=COLORS[stage], linewidth=1.65 if boundary else 1.35,
                    linestyle="-" if boundary else (0, (4, 2.1)),
                    solid_capstyle="round", zorder=3 if boundary else 2)
            vertices.extend(
                (chart.frequency, stage, load, curve_source, fit_degree, segment_id, index, t1_k, t2_k)
                for index, (t1_k, t2_k) in enumerate(path, 1)
            )
        point, offset, align = contour_label(curve, stage1_cubic=stage1_cubic)
        ax.annotate(f"{load:g} W", xy=point, xytext=offset, textcoords="offset points",
                    fontsize=8, color=COLORS[stage], ha=align, va="center", zorder=4)
    return vertices


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage1-cubic", action="store_true",
                        help="Use the published fits (cubic stage 1 at 50 Hz, otherwise quadratic).")
    parser.add_argument("--alignment-auditor", type=Path, help="Optional figure QA scripts directory.")
    args = parser.parse_args()

    charts, config = read_loadmap_inputs()
    filename = "18_cubic_stage1_loadmap" if args.stage1_cubic else "17_weighted_loadmap"
    destination = ROOT / "outputs/figures" / filename
    destination.parent.mkdir(parents=True, exist_ok=True)

    settings = SETTINGS | {"font.family": "sans-serif", "pdf.fonttype": 42, "svg.fonttype": "none"}
    with plt.rc_context(settings):
        fig, axes = plt.subplots(1, 2, figsize=(183 / 25.4, 4.4), sharex=True, sharey=True)
        fig.subplots_adjust(left=.112, right=.966, bottom=.245, top=.765, wspace=.17)
        fig.text(.112, .949, "RDK-408S load map", fontsize=16, fontweight="bold",
                 color=INK, va="top")
        fig.text(.112, .878, "F-50 compressor  ·  6 m helium lines",
                 fontsize=9, color=MUTED, va="top")
        vertices = []
        for ax, frequency, panel in zip(axes, (50, 60), ("a", "b")):
            vertices.extend(plot_panel(ax, charts[frequency], config["samples_per_contour"],
                                       stage1_cubic=args.stage1_cubic))
            ax.text(0, 1.055, panel, transform=ax.transAxes, fontweight="bold", fontsize=11,
                    color=INK, va="bottom")
            ax.text(.071, 1.055, f"{frequency} Hz", transform=ax.transAxes, fontsize=11,
                    color=INK, va="bottom")
        axes[0].set_ylabel("Second-stage temperature, T₂ (K)", labelpad=8)
        fig.supxlabel("First-stage temperature, T₁ (K)", x=.539, y=.153, fontsize=9)
        fig.legend(handles=[
            Line2D([], [], color=COLORS[1], linewidth=2, label="First-stage load (Q₁)"),
            Line2D([], [], color=COLORS[2], linewidth=2, label="Second-stage load (Q₂)"),
            Line2D([], [], color=INK, linewidth=1.65, label="Digitized boundary"),
            Line2D([], [], color=INK, linewidth=1.35, linestyle=(0, (4, 2.1)),
                   label="Fitted interior contour"),
        ], loc="lower left", bbox_to_anchor=(.103, .073), ncols=4,
            handlelength=1.9, columnspacing=1.15, fontsize=7)
        caption = "Based on the SHI Cryogenics Group RDK-408S capacity map (2021)."
        if args.stage1_cubic:
            caption = "50 Hz: cubic Q₁, quadratic Q₂. 60 Hz: both quadratic. Source: SHI Cryogenics Group (2021)."
        fig.text(.112, .038, caption, fontsize=6.8, color=MUTED)

        if args.alignment_auditor:
            sys.path.insert(0, str(args.alignment_auditor))
            from audit_panel_alignment import require_matplotlib_panel_alignment

            alignment = ROOT / "outputs/qa/figure_alignment" / f"{filename}.json"
            alignment.parent.mkdir(parents=True, exist_ok=True)
            require_matplotlib_panel_alignment(fig, json_out=alignment, strict=True)
        fig.savefig(destination.with_suffix(".pdf"))
        fig.savefig(destination.with_suffix(".svg"))
        fig.savefig(destination.with_suffix(".png"), dpi=600)
        plt.close(fig)

    with destination.with_suffix(".csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("frequency_Hz", "stage", "load_W", "curve_source", "fit_degree",
                         "segment_id", "point_index", "T1_K", "T2_K"))
        writer.writerows(vertices)


if __name__ == "__main__":
    main()
