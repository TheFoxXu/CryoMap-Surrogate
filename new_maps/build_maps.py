"""Build the two map workups using the repository's fitting and solver routines."""
import argparse
from base64 import b64encode
import gzip
from hashlib import sha256
import json
from importlib.metadata import version
from itertools import groupby
import platform
import re
from shutil import copyfile
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from contourpy import contour_generator
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
from numpy.polynomial import Polynomial as UnivariatePolynomial
import pandas as pd
from plotly.offline import get_plotlyjs
from scipy.interpolate import PchipInterpolator, interp1d
from shapely.geometry import LineString, Point, Polygon

from cryocooler.digitize import XY, intersections, sampled
from cryocooler.figures import COLORS, INK, SETTINGS, linear_fit_errorbar_figure, save_figure
from cryocooler.models import Domain, Polynomial, PolynomialPair
from cryocooler.module_data import PUBLISHED_DEGREES
from cryocooler.neighbor_band import add_neighbor_bands
from cryocooler.operating import OperatingMap
from cryocooler.validation import (
    common_support_scores, contour_error_bars, metrics, pool_folds, regional_physics, validate,
)
from digitize_maps import (
    MACHINES, ROOT, STAGE_COLORS, dual_geometry_qa, overlay, read_dual, read_single, read_source,
)
from simulate import forward, reverse

FREQUENCY_COLORS = {50: "#17629b", 60: "#aa4c16"}
SAMPLES_PER_LINE = 50
DOMAIN_TOLERANCE_K = 0.001
CONTOUR_TOLERANCE_K = 0.10
FLEET_MODELS = ("RDE-418D4", "RDK-400B", "RDE-418D4", "RDK-408S", "RDK-408S")
SINGLE_METHODS = {
    "linear_fit": lambda t, q: UnivariatePolynomial.fit(t, q, 1),
    "quadratic_fit": lambda t, q: UnivariatePolynomial.fit(t, q, 2),
    "linear_interpolation": lambda t, q: interp1d(t, q, fill_value="extrapolate"),
    "pchip": lambda t, q: PchipInterpolator(t, q, extrapolate=True),
}


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def single_holdout_figure(folds, path):
    holdouts = folds.query("model == 'pchip' and split == 'interior'")
    with plt.rc_context(SETTINGS):
        fig, ax = plt.subplots(figsize=(5.9, 3.4), layout="constrained")
        ax.axhline(0, color=INK, lw=0.65, ls="--")
        for (frequency, points), marker in zip(holdouts.groupby("frequency_Hz"), ("o", "D"), strict=True):
            ax.scatter(points.observed_W, points.predicted_W - points.observed_W,
                       s=25, marker=marker, color=FREQUENCY_COLORS[frequency], label=f"{frequency} Hz")
        ax.set(title="RDK-400B · PCHIP", xlabel="Held manufacturer load (W)",
               ylabel="Predicted minus reference load (W)")
        ax.legend(loc="lower right")
        save_figure(fig, path)


def run_single(config, pdf, folder):
    frame, axes, inputs = read_single(config, pdf)
    interim = folder / "data/interim"
    processed = folder / "data/processed"
    figures = folder / "outputs/figures"
    metrics_dir = folder / "outputs/metrics"
    output = {}
    fold_frames, scores, reconstructions, recon_points, overlays = [], [], [], [], []
    qa = {"frame_pt": frame, "axis_scale_K_W_per_pt": axes.slopes.tolist(),
          "axis_offset_K_W": axes.offsets.tolist(),
          "tick_max_residual_pt": axes.tick_residual_pt.tolist(), "panels": {}}
    for frequency, (segments, markers) in inputs.items():
        t, q = markers[["T_K", "grid_load_W"]].to_numpy().T
        marker_data = markers.assign(frequency_Hz=frequency, source_page=config["source_page"])
        marker_data.to_csv(interim / f"markers_{frequency}hz.csv", index=False)
        marker_data.rename(columns={"grid_load_W": "Q_W"})[
            ["T_K", "Q_W", "source_path", "frequency_Hz", "source_page"]
        ].to_csv(processed / f"fit_points_{frequency}hz.csv", index=False)
        segments.assign(frequency_Hz=frequency, source_page=config["source_page"]).to_csv(
            interim / f"segments_{frequency}hz.csv", index=False)
        stations = np.linspace(0, 1, 11)
        start = segments[["T0_K", "Q0_W"]].to_numpy()
        end = segments[["T1_K", "Q1_W"]].to_numpy()
        samples = (start[:, None, :] + stations[None, :, None] * (end - start)[:, None, :])
        trace_t, trace_q = np.unique(samples.reshape(-1, 2), axis=0).T
        for name, fit in SINGLE_METHODS.items():
            pred = np.full(len(t), np.nan)
            stress = np.full(len(t), np.nan)
            for i in range(len(t)):
                keep = np.arange(len(t)) != i
                trained = fit(t[keep], q[keep])
                if t[keep].min() <= t[i] <= t[keep].max():
                    pred[i] = trained(t[i])
                else:
                    stress[i] = trained(t[i])
            split = np.where(np.isfinite(stress), "boundary", "interior")
            fold_frames.append(pd.DataFrame({
                "frequency_Hz": frequency, "model": name, "split": split,
                "held_source_path": markers.source_path, "T_K": t, "observed_W": q,
                "predicted_W": pred, "stress_extrapolation_W": stress,
            }))
            for label in ("interior", "boundary"):
                mask = split == label
                scores.append({"frequency_Hz": frequency, "model": name, "split": label,
                               **metrics(q[mask], pred[mask]),
                               "stress_extrapolation_RMSE_W": metrics(q[mask], stress[mask])["RMSE_W"]})
            model = fit(t, q)
            inside = (trace_t >= t[0]) & (trace_t <= t[-1])
            trace_pred = np.full(len(trace_t), np.nan)
            trace_pred[inside] = model(trace_t[inside])
            reconstructions.append({"frequency_Hz": frequency, "model": name,
                                    **metrics(trace_q, trace_pred)})
            recon_points.append(pd.DataFrame({
                "frequency_Hz": frequency, "model": name, "T_K": trace_t,
                "observed_W": trace_q, "predicted_W": trace_pred,
            }))
        pchip = SINGLE_METHODS["pchip"](t, q)
        slopes = pchip.derivative()(np.linspace(t[0], t[-1], 401))
        if slopes.min() <= 0:
            raise ValueError(f"Non-monotone PCHIP comparison at {frequency} Hz")
        raw_segments = segments[["T0_K", "Q0_W", "T1_K", "Q1_W"]].to_numpy().reshape(-1, 2, 2)
        if (raw_segments[:, 1] < raw_segments[:, 0]).any():
            raise ValueError("Expected increasing PDF segments")
        panel = {"model": "pdf_segments", "raw_segments": raw_segments.tolist(),
                 "domain_K": [t[0], t[-1]], "load_limits_W": [q[0], q[-1]],
                 "knot_T_K": t.tolist(), "knot_Q_W": q.tolist(),
                 "local_cubic_coefficients": pchip.c.tolist()}
        write_json(folder / "outputs/models" / f"capacity_map_{frequency}hz.json", panel)
        # Keep comparison coefficients in the research archive only.
        del panel["local_cubic_coefficients"]
        output[frequency] = panel | {
            "example_T_K": [50.0], "axis_limits": axes.limits.tolist(),
            "digitized_markers": markers[["T_K", "marker_Q_W"]].to_numpy().tolist(),
        }
        color = FREQUENCY_COLORS[frequency]
        for i, point_pair in enumerate(axes.pdf(raw_segments)):
            overlays.append((point_pair, color, f"{frequency} Hz source segments" if i == 0 else None))
        qa["panels"][frequency] = {
            "marker_count": len(markers), "vector_segment_count": len(segments),
            "max_marker_to_nominal_grid_W": float(np.max(np.abs(markers.marker_Q_W - q))),
            "pchip_minimum_dQ_dT_W_per_K_on_grid": float(slopes.min()),
        }
    overlay(pdf, config["source_page"], frame, overlays, figures / "digitization_overlay.png",
            markers=[(t[1][["x_pt", "y_pt"]].to_numpy(), FREQUENCY_COLORS[hz], f"{hz} Hz markers")
                     for hz, t in inputs.items()])
    folds = pd.concat(fold_frames)
    for name, frame in {
        "marker_holdout": folds, "cv_summary": pd.DataFrame(scores),
        "reconstruction": pd.DataFrame(reconstructions),
        "reconstruction_predictions": pd.concat(recon_points),
    }.items():
        frame.to_csv(metrics_dir / f"{name}.csv", index=False)
    write_json(folder / "outputs/qa/digitization_qa.json", qa)
    single_holdout_figure(folds, figures / "holdout_errors")
    return output


def common_cv(points):
    shared = ["frequency_Hz", "stage", "split", "contour_id", "T1_K", "T2_K", "observed_W"]
    all_models = points.groupby(shared)["predicted_W"].transform(lambda values: values.notna().all())
    keys = ["frequency_Hz", "stage", "split", "model", "strategy"]
    rows = []
    for values, table in points.assign(shared=all_models).groupby(keys):
        common = table[table.shared]
        scores = (metrics(common.observed_W.to_numpy(), common.predicted_W.to_numpy())
                  if len(common) else {"n_test": 0, "n_scored": 0, "coverage": 0.0})
        rows.append(dict(zip(keys, values)) | {"n_reference": len(table),
                    "fraction_kept": len(common) / len(table)} | scores)
    return pd.DataFrame(rows)


def source_labels(chart):
    """Match the repeated 0 W and 20 W labels to their closest source strokes."""
    labels = {}
    by_load = sorted(chart.contours, key=lambda curve: curve.load)
    for load, group in groupby(by_load, key=lambda curve: curve.load):
        curves = list(group)
        centers = [np.array([(a + c) / 2, (b + d) / 2])
                   for a, b, c, d, name in chart.labels if name == f"{load:g}W"]
        if len(curves) == 2:
            a, b = [LineString(curve.pdf_points) for curve in curves]
            x, y = map(Point, centers)
            if a.distance(y) + b.distance(x) < a.distance(x) + b.distance(y):
                centers.reverse()
        for curve, position in zip(curves, centers, strict=True):
            labels[curve.id] = chart.axes.temperature(position).tolist()
    return labels


def model_contours(pair, domain, loads):
    xx, yy, mask = domain.grid(301)
    zz = pair.predict(np.c_[xx.ravel(), yy.ravel()]).reshape(xx.shape + (2,))
    fitted = []
    for stage, levels in enumerate(loads, start=1):
        generator = contour_generator(x=xx, y=yy,
                                      z=np.ma.array(zz[:, :, stage - 1], mask=~mask))
        for level in levels:
            fitted.append({"stage": stage, "load_W": level,
                           "paths": [line.tolist() for line in generator.lines(level)]})
    return fitted


def run_dual(config, pdf, folder):
    charts = read_dual(config, pdf, 64)
    refined = read_dual(config, pdf, 128)
    panels = {}
    holdout_bars = []
    for frequency, chart in charts.items():
        hz = f"{frequency}hz"
        interim, processed, figures, metrics_dir, qa_dir = (
            folder / path / hz for path in ("data/interim", "data/processed", "outputs/figures",
                                            "outputs/metrics", "outputs/qa")
        )
        for directory in (interim, processed, figures, metrics_dir, qa_dir):
            directory.mkdir(exist_ok=True)
        nodes = intersections(chart)
        fine_nodes = intersections(refined[frequency])
        assert nodes[["Q1_W", "Q2_W"]].equals(fine_nodes[["Q1_W", "Q2_W"]])
        qa = dual_geometry_qa(chart, refined[frequency], nodes)
        qa["max_intersection_refinement_shift_K"] = (nodes[XY] - fine_nodes[XY]).abs().max().tolist()
        lines = {(c.stage, c.load): LineString(c.pdf_points) for c in chart.contours}
        available = set(zip(nodes.Q1_W, nodes.Q2_W))
        qa["omitted_crossings"] = [
            {"Q1_W": q1, "Q2_W": q2, "gap_pt": a.distance(b), "match_limit_pt": 0.317}
            for (stage1, q1), a in lines.items() if stage1 == 1
            for (stage2, q2), b in lines.items() if stage2 == 2 and (q1, q2) not in available
        ]
        write_json(qa_dir / "digitization_qa.json", qa)
        nodes.to_csv(processed / "intersections.csv", index=False)
        labels = source_labels(chart)
        centers, curves, overlay_curves = [], [], []
        for curve, tem in chart.temperature_curves():
            centers.append(pd.DataFrame({
                "stage": curve.stage, "load_W": curve.load, "contour_id": curve.id,
                "vertex": np.arange(len(tem)), XY[0]: tem[:, 0], XY[1]: tem[:, 1],
                "pdf_x_pt": curve.pdf_points[:, 0], "pdf_y_pt": curve.pdf_points[:, 1],
                "frequency_Hz": frequency, "source_page": config["source_page"],
                "source_path": curve.seq, "item_start": curve.start, "item_stop_exclusive": curve.stop,
            }))
            curves.append({"stage": curve.stage, "load_W": curve.load, "xy": tem.tolist(),
                           "label_K": labels[curve.id]})
            color = STAGE_COLORS[curve.stage - 1]
            first = curve.load == 0
            overlay_curves.append((curve.pdf_points, color, f"Stage {curve.stage}" if first else None))
        pd.concat(centers).to_csv(interim / "centerlines.csv", index=False)
        overlay(pdf, config["source_page"], chart.frame, overlay_curves,
                figures / "digitization_overlay.png", nodes=nodes[["pdf_x_pt", "pdf_y_pt"]].to_numpy())

        data = sampled(chart, SAMPLES_PER_LINE)
        for stage, table in data.items():
            table.to_csv(processed / f"stage{stage}_contours.csv", index=False)
        polynomials, full, folds, points, density = validate(chart, data, nodes, [25, 50, 100, 200])
        cv = pool_folds(points)
        bars = contour_error_bars(points)
        holdout_bars.append(bars.query("strategy == 'contours' and model in ['poly1', 'poly2']"))
        for name, frame in {
            "reconstruction": full, "contour_folds": folds, "cv_summary": cv,
            "cv_common_support": common_cv(points),
            "reconstruction_common_support": common_support_scores(chart, polynomials, nodes),
            "contour_residuals": bars, "sampling_density": density,
        }.items():
            frame.to_csv(metrics_dir / f"{name}.csv", index=False)
        with (metrics_dir / "heldout_predictions.csv.gz").open("wb") as target:
            with gzip.GzipFile(fileobj=target, mode="wb", mtime=0) as compressed:
                compressed.write(points.to_csv(index=False).encode("utf-8"))

        degrees = PUBLISHED_DEGREES["RDE-418D4"][frequency]
        pair = PolynomialPair(polynomials[1][degrees[0]], polynomials[2][degrees[1]])
        selected = [f"poly{degree}" for degree in degrees]
        method = "_".join(selected)
        interior = cv.query("strategy == 'contours' and split == 'interior'").set_index(["stage", "model"])
        rmse = cv.query("model == 'poly2' and strategy == 'contours' and split == 'interior'")
        domain = Domain(chart.outline, DOMAIN_TOLERANCE_K)
        model = {
            "manufacturer_model": config["manufacturer_model"], "frequency_Hz": frequency,
            "compressor": config["compressor"], "helium_lines_m": config["helium_lines_m"],
            "source_sha256": config["sha256"], "source_page": config["source_page"],
            "selected_model": method,
            "selected_interior_cv_rmse_W": [interior.loc[(i, name), "RMSE_W"]
                                             for i, name in enumerate(selected, 1)],
            "outline_K": list(chart.outline.exterior.coords),
            "geometry_tolerance_K": domain.tolerance_K,
            "polynomials": {f"poly{degree}": [polynomials[stage][degree].serialize() for stage in (1, 2)]
                            for degree in sorted(polynomials[1].keys() & polynomials[2].keys())},
            "intersection_temperatures_K": nodes[XY].to_numpy().tolist(),
            "intersection_loads_W": nodes[["Q1_W", "Q2_W"]].to_numpy().tolist(),
            "poly2_interior_cv_rmse_W": rmse.sort_values("stage").RMSE_W.tolist(),
            "poly2_mc_coefficients": [],
        }
        model["polynomials"][method] = [model["polynomials"][name][i] for i, name in enumerate(selected)]
        write_json(folder / "outputs/models" / f"capacity_map_{frequency}hz.json", model)
        write_json(qa_dir / "physics_audit.json", regional_physics(pair, domain, 151))
        fitted = model_contours(pair, domain, (range(10, 80, 20), (3, 7.5, 12.5, 17.5)))
        panels[frequency] = {
            "model": method, "outline_K": model["outline_K"], "source_curves": curves,
            "fit_curves": fitted, "polynomials": model["polynomials"][method],
            "geometry_tolerance_K": domain.tolerance_K,
            "contour_tolerance_K": CONTOUR_TOLERANCE_K,
            "load_limits_W": [[0, 80], [0, 20]], "axis_limits": chart.axes.limits.tolist(),
            "example_T_K": [65, 12],
        }
        pd.DataFrame(
            ((curve["stage"], curve["load_W"], line, i, x, y)
             for curve in fitted for line, path in enumerate(curve["paths"])
             for i, (x, y) in enumerate(path)),
            columns=["stage", "load_W", "segment", "vertex", *XY],
        ).to_csv(figures / "additional_contours.csv", index=False)
    linear_fit_errorbar_figure(pd.concat(holdout_bars), folder / "outputs/figures/contour_holdout_errors")
    return panels


def read_viewer_data(source, tag):
    match = re.search(rf'<script id="{tag}" type="application/json">(.*?)</script>',
                      source.read_text(encoding="utf-8"), re.DOTALL)
    if match is None:
        raise ValueError(f"Missing capacity map data in {source}")
    return json.loads(match[1])


def existing_408s_panel(figures, frequency=50):
    """Reuse the published viewer's original curves and off-contour models."""
    source = figures / "18_cubic_stage1_loadmap_interactive.html"
    payload = read_viewer_data(source, "loadmap-data")
    panel = payload["charts"][str(frequency)]
    polynomials = [panel["models"][str(stage)] for stage in (1, 2)]
    pair = PolynomialPair(*(Polynomial.from_dict(model) for model in polynomials))
    domain = Domain(Polygon(panel["outline_K"]), payload["tolerance_K"])
    source_curves = [
        {"stage": curve["stage"], "load_W": curve["load_W"], "xy": np.array(path).T.tolist(),
         "label_K": [curve["label"]["x"], curve["label"]["y"]],
         "label_offset": {name: curve["label"][name] for name in ("xshift", "yshift", "xanchor")}}
        for curve in panel["contours"] for path in curve["paths"]
    ]
    levels = [sorted({curve["load_W"] for curve in source_curves if curve["stage"] == stage})
              for stage in (1, 2)]
    intermediate = [[(a + b) / 2 for a, b in zip(loads, loads[1:])] for loads in levels]
    return {
        "outline_K": panel["outline_K"], "source_curves": source_curves,
        "fit_curves": model_contours(pair, domain, intermediate), "polynomials": polynomials,
        "geometry_tolerance_K": domain.tolerance_K, "contour_tolerance_K": domain.tolerance_K,
        "load_limits_W": [[loads[0], loads[-1]] for loads in levels], "axis_limits": [[20, 100], [6, 22]],
        "example_T_K": [55, 12],
    }


def write_viewer(destination, template, plotly, payload):
    html = template.replace("__MAP_DATA__", json.dumps(payload, separators=(",", ":"), allow_nan=False))
    destination.write_text(html.replace("/*__PLOTLY_SOURCE__*/", plotly), encoding="utf-8")


def build_low_temperature_preview(figures, template, plotly):
    """Build new deployable HTML from the frozen map artifacts without refitting."""
    destination = figures / "low_temperature"
    destination.mkdir(parents=True, exist_ok=True)
    stage_colors = [COLORS[1], COLORS[2]]
    originals = {
        "RDK-408S": {"stages": 2, "compressor": "F-50", "helium_lines_m": 6,
                     "panels": {str(hz): existing_408s_panel(figures, hz) for hz in (50, 60)}},
        **{name: read_viewer_data(ROOT / name / "loadmap.html", "map-data") for name in MACHINES},
    }
    fleet = {}
    names = ["combined_loadmap_50hz.html"]
    for machine, original in originals.items():
        for frequency, panel in original["panels"].items():
            operating = OperatingMap(machine, int(frequency))
            if operating.stages == 1:
                panel["low_temperature"] = {"offsets_K": [operating.limits.max_T1_offset_K]}
                continue
            panel["low_temperature"] = operating.cold_side.serialize()
            bands = operating.neighbor_bands
            if not bands:
                # 408S 50 Hz keeps its original zero edges for both calculation methods.
                bands = add_neighbor_bands(operating.cold_side, panel["source_curves"], None,
                                           operating.domain.tolerance_K)
            key = "neighbor_bands" if operating.neighbor_bands else "interpolation_bands"
            cold = panel["low_temperature"]
            cold[key] = [band.serialize(cold["regions"]) for band in bands]
            points = np.array([p for paths in panel["low_temperature"]["regions"].values()
                               for path in paths for p in path])
            ranges = np.asarray(panel["axis_limits"])
            if len(points):
                ranges = np.column_stack((np.minimum(ranges[:, 0], np.floor(points.min(axis=0))),
                                          np.maximum(ranges[:, 1], np.ceil(points.max(axis=0)))))
            panel["preview_axis_limits"] = ranges.tolist()
        rig = {key: original[key] for key in ("stages", "compressor", "helium_lines_m")}
        fleet[machine] = rig | {"panels": original["panels"]}
        names.append(f"{machine}.html")
        write_viewer(destination / names[-1], template, plotly,
                     rig | {"name": machine, "panels": original["panels"], "stage_colors": stage_colors})
    write_viewer(destination / names[0], template, plotly,
                 {"machines": fleet, "fleet": FLEET_MODELS, "default_frequency_Hz": 50, "stage_colors": stage_colors})
    copyfile(destination / names[0], figures / names[0])
    with ZipFile(destination / "loadmaps.zip", "w") as archive:
        for name in names:
            archive.writestr(ZipInfo(name), (destination / name).read_bytes(), compress_type=ZIP_DEFLATED)


def static_map(config, panels, destination):
    single = config["stages"] == 1
    fig, axes = plt.subplots(1, 1 if single else 2,
                             figsize=(7.6, 5.6) if single else (12.6, 5.9), layout="constrained")
    axes = np.atleast_1d(axes)
    for index, (frequency, panel) in enumerate(panels.items()):
        ax = axes[0 if single else index]
        if single:
            color = FREQUENCY_COLORS[frequency]
            for segment in panel["raw_segments"]:
                ax.plot(*np.array(segment).T, color=color, lw=1.5)
            ax.scatter(*np.array(panel["digitized_markers"]).T, color=color, s=14,
                       label=f"{frequency} Hz · source")
            ax.set(xlabel="Temperature (K)", ylabel="Cooling power (W)")
        else:
            ax.fill(*np.array(panel["outline_K"]).T, color="#eff3f5", zorder=0)
            fit = panel["fit_curves"]
            for curve in fit:
                for line in curve["paths"]:
                    ax.plot(*np.array(line).T, "--", color=STAGE_COLORS[curve["stage"] - 1], lw=0.9)
            for curve in panel["source_curves"]:
                color = STAGE_COLORS[curve["stage"] - 1]
                ax.plot(*np.array(curve["xy"]).T, color=color, lw=1.3)
                ax.text(*curve["label_K"], f"{curve['load_W']:g} W", color=color, fontsize=8,
                        ha="center", va="center", bbox={"fc": "white", "ec": "none", "alpha": 0.9, "pad": 1})
            handles = [Line2D([], [], color=color, label=f"Stage {stage} · source")
                       for stage, color in enumerate(STAGE_COLORS, start=1)]
            handles.append(Line2D([], [], color="#52616c", ls="--", label="Model contours"))
            ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.13),
                      ncol=3, frameon=False, fontsize=8)
            ax.set(title=f"{frequency} Hz", xlabel="Stage 1 temperature (K)",
                   ylabel="Stage 2 temperature (K)")
        ax.grid(alpha=0.25)
        ax.set_axisbelow(True)
    if single:
        axes[0].legend(frameon=False)
    fig.suptitle(f"{config['manufacturer_model']} capacity map  ·  F-50 compressor, 20 m He lines")
    fig.savefig(destination, dpi=195)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--low-temperature-preview", action="store_true",
                        help="Build the offline preview from the existing published map artifacts.")
    args = parser.parse_args()
    template = (ROOT / "loadmap_template.html").read_text(encoding="utf-8")
    template = template.replace("/*__VIEWER_STYLE__*/", (ROOT / "loadmap.css").read_text(encoding="utf-8"))
    icon = (ROOT.parent / "docs/images/cryomap.svg").read_bytes()
    template = template.replace("__ICON__", "data:image/svg+xml;base64," + b64encode(icon).decode())
    template = template.replace("/*__OPERATING_LOAD_SOURCE__*/",
                                (ROOT / "operating_load.js").read_text(encoding="utf-8"))
    stage_colors = [COLORS[1], COLORS[2]]
    plotly = get_plotlyjs()
    figures = ROOT.parent / "outputs" / "figures"
    if args.low_temperature_preview:
        build_low_temperature_preview(figures, template, plotly)
        return
    for machine in MACHINES:
        config, pdf = read_source(machine)
        folder = ROOT / machine
        for path in ("data/interim", "data/processed", "outputs/figures", "outputs/metrics",
                     "outputs/models", "outputs/qa", "outputs/run_records"):
            (folder / path).mkdir(parents=True, exist_ok=True)
        panels = (run_single if config["stages"] == 1 else run_dual)(config, pdf, folder)
        static_map(config, panels, folder / "outputs/figures/loadmap.png")
        rig = {key: config[key] for key in ("stages", "compressor", "helium_lines_m")}
        write_viewer(folder / "loadmap.html", template, plotly,
                     rig | {"name": machine, "panels": panels, "stage_colors": stage_colors})
        examples = {}
        for frequency, panel in panels.items():
            temperatures = panel["example_T_K"]
            loads = [100] if config["stages"] == 1 else [50, 8]
            prediction = forward(machine, frequency, temperatures)
            roundtrip_q = [prediction["Q_W"]] if config["stages"] == 1 else [prediction["Q1_W"], prediction["Q2_W"]]
            examples[frequency] = {
                "forward": prediction, "reverse": reverse(machine, frequency, loads),
                "model_roundtrip": reverse(machine, frequency, roundtrip_q),
                "outside_temperature": forward(machine, frequency, [0.0] * config["stages"]),
                "outside_load": reverse(machine, frequency, [-1.0] * config["stages"]),
            }
            example = examples[frequency]
            if config["stages"] == 2:
                example["no_in_domain_root"] = reverse(machine, frequency, [0.0, 20.0])
                assert example["no_in_domain_root"]["status"] == "no_in_domain_root_found"
            assert example["forward"]["status"] == example["reverse"]["status"] == "ok"
            assert example["outside_temperature"]["status"] == "outside_calibration_domain"
            assert example["outside_load"]["status"] == "outside_load_range"
            root = examples[frequency]["model_roundtrip"]
            recovered = [root["T_K"]] if config["stages"] == 1 else [root["T1_K"], root["T2_K"]]
            np.testing.assert_allclose(recovered, temperatures, atol=1e-5, rtol=0)
        write_json(folder / "outputs/metrics/solver_examples.json", examples)
        write_json(folder / "outputs/run_records/run_manifest.json", {
            **{k: v for k, v in config.items() if k != "panels"},
            "frequency_Hz": list(panels), "python": platform.python_version(),
            "dependencies": {name: version(name) for name in
                             ("numpy", "scipy", "scikit-learn", "pandas", "PyMuPDF",
                              "matplotlib", "shapely", "contourpy", "plotly", "PyYAML")},
            "repository_base_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "workflow_file_sha256": {name: sha256((ROOT / name).read_bytes()).hexdigest()
                                     for name in ("build_maps.py", "digitize_maps.py", "simulate.py",
                                                  "loadmap_template.html", "loadmap.css", "../docs/images/cryomap.svg")},
            "calibration_config": "configs/calibration.yaml",
            "source_path": f"data/raw/{config['source']}",
            "regenerate_from_repository_root": ".venv/bin/python new_maps/build_maps.py",
        })
    build_low_temperature_preview(figures, template, plotly)


if __name__ == "__main__":
    main()
