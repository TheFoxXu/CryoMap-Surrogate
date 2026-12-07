"""Download, digitize, fit, validate, visualize and report the original RDK-408S chart."""
import argparse
from importlib.metadata import version
import json
import logging
from pathlib import Path
import platform
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
import yaml

from cryocooler.api import CapacityMap
from cryocooler.digitize import XY, inspect_pdf, read_charts
from cryocooler.figures import chart_figures, linear_fit_errorbar_figure, source_figure
from cryocooler.models import INTERPOLATORS, Domain, PolynomialPair, fit_interpolator
from cryocooler.module_data import (
    CURVE_COLUMNS, FIT_COLUMNS, FIT_SAMPLES, INTERSECTIONS, NODE_COLUMNS, RDK408S_DATA,
    RDK408S_DIGITIZATION_QA, RDK408S_PDF, SOURCE_CURVES,
)
from cryocooler.report import linear_fit_report, research_report
from cryocooler.validation import (
    common_support_scores, compare_local_trends, contour_error_bars, extract, monte_carlo, pool_folds,
    regional_physics, validate,
)
from download_data import ROOT, SHA256, download


def write_json(file: Path, data) -> None:
    """Write interoperable JSON, using null for undefined finite-sample statistics."""
    def normalize(value):
        if isinstance(value, dict):
            return {key: normalize(item) for key, item in value.items()}
        if isinstance(value, (tuple, list, np.ndarray)):
            return [normalize(item) for item in value]
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            value = float(value)
        if isinstance(value, float) and not np.isfinite(value):
            return None
        return value

    file.write_text(json.dumps(normalize(data), ensure_ascii=False, indent=2, allow_nan=False)
                    + "\n", encoding="utf-8")


def alignment_callback(auditor: Path | None, qa_dir: Path):
    if auditor is None:
        return None
    sys.path.insert(0, str(auditor))
    from audit_panel_alignment import require_matplotlib_panel_alignment

    directory = qa_dir / "figure_alignment"
    directory.mkdir(exist_ok=True)

    def audit(fig, path):
        axes = [ax for ax in fig.axes if not ax.get_label().startswith("<colorbar")]
        if len(axes) > 1:
            require_matplotlib_panel_alignment(
                fig, axes=axes, json_out=directory / f"{path.parent.name}_{path.name}.json",
            )
    return audit


def run(root: Path, config_path: Path, local_pdf: Path | None, auditor: Path | None,
        digitize_only: bool = False) -> None:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    data = root / RDK408S_DATA
    digitization_qa = root / RDK408S_DIGITIZATION_QA
    dirs = ("figures", "models", "metrics", "reports", "qa", "run_records")
    figs, models, metrics, reports, qa_dir, run_records = (root / "outputs" / name for name in dirs)
    for directory in (data / SOURCE_CURVES.parent, data / FIT_SAMPLES.parent, digitization_qa,
                      figs, models, metrics, reports, qa_dir, run_records):
        directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(
                            run_records / "pipeline.log", mode="w", encoding="utf-8")])
    logging.getLogger("fontTools").setLevel(logging.WARNING)
    logging.info("Python %s on %s", platform.python_version(), platform.platform())
    logging.info("Parameters %s", config)
    pdf = download(root / RDK408S_PDF, local_pdf)
    write_json(digitization_qa / "pdf_inventory.json", inspect_pdf(pdf))
    calibration = root / "configs/calibration.yaml"
    divisions = config["bezier_subdivisions"]
    charts = read_charts(pdf, calibration, divisions)
    refined = read_charts(pdf, calibration, divisions * 2)
    paths = {}
    centerlines = []
    for frequency, chart in charts.items():
        samples, nodes, qa = extract(chart, refined[frequency], config["samples_per_contour"])
        logging.info("%s Hz: %s contours, %s intersections, %s digitized samples",
                     frequency, len(chart.contours), len(nodes), sum(map(len, samples.values())))
        centerlines.extend(pd.DataFrame(xy, columns=XY).assign(
            contour_id=contour.id, stage=contour.stage, load_W=contour.load,
            source_path=contour.seq, vertex=lambda frame: np.arange(len(frame)),
            frequency_Hz=frequency, source_page=chart.source_page,
        ) for contour, xy in chart.temperature_curves())
        write_json(digitization_qa / f"digitization_qa_{frequency}hz.json", qa)
        paths[frequency] = (samples, nodes, qa)
    fit_samples = [frame.assign(stage=stage) for samples, _, _ in paths.values()
                   for stage, frame in samples.items()]
    for frames, columns, filename in (
        (centerlines, CURVE_COLUMNS, SOURCE_CURVES),
        (fit_samples, FIT_COLUMNS, FIT_SAMPLES),
        ([nodes for _, nodes, _ in paths.values()], NODE_COLUMNS, INTERSECTIONS),
    ):
        pd.concat(frames, ignore_index=True).reindex(columns=columns).to_csv(data / filename, index=False)
    if digitize_only:
        return

    alignment = alignment_callback(auditor, qa_dir)
    source_figure(pdf, figs)
    tables = {name: [] for name in ("reconstruction", "contour_folds", "contour_cv",
                                   "heldout_predictions", "sampling_density",
                                   "matched_reconstruction_support", "local_derivative_trends",
                                   "mc_physical_coefficients", "mc_example_predictions")}
    results = {}
    for frequency, chart in charts.items():
        samples, nodes, qa = paths[frequency]
        logging.info("Fitting and validating %s Hz", frequency)
        polynomials, full, folds, fold_points, density = validate(
            chart, samples, nodes, config["density_sweep"])
        pooled = pool_folds(fold_points)
        common = common_support_scores(chart, polynomials, nodes)
        pair = PolynomialPair(polynomials[1][2], polynomials[2][2])
        domain = Domain(chart.outline, config["geometry_tolerance_K"])
        trends = compare_local_trends(pair, nodes).assign(frequency_Hz=frequency)
        node_t = nodes[XY].to_numpy()
        node_q = nodes[["Q1_W", "Q2_W"]].to_numpy()
        pairs = {f"poly{d}": PolynomialPair(polynomials[1][d], polynomials[2][d])
                 for d in polynomials[1].keys() & polynomials[2].keys()}
        audit_models = pairs | {name: fit_interpolator(name, node_t, node_q)
                                for name in INTERPOLATORS}
        physics = {name: regional_physics(model, domain, config["domain_grid"])
                   for name, model in audit_models.items()}
        write_json(metrics / f"physical_audit_{frequency}hz.json", physics)
        draws = monte_carlo(chart, samples, config["monte_carlo_draws"],
                            config["axis_systematic_pt"], config["seed"])
        term_names = [f"T1p{i}_T2p{j}" for i, j in pair.first.powers]
        draw_frame = pd.concat([pd.DataFrame(draws[:, index], columns=term_names).assign(
            frequency_Hz=frequency, stage=index + 1, draw=np.arange(len(draws)),
        ) for index in range(2)])
        example_points = np.array([[55., 12.], *node_t])
        terms = np.prod(example_points[:, None, :] ** pair.first.powers[None], axis=-1)
        estimates = np.einsum("dsc,pc->dps", draws, terms)
        limits = np.percentile(estimates, [5, 50, 95], axis=0)
        mc_examples = pd.concat([pd.DataFrame({
            "frequency_Hz": frequency, "stage": stage+1,
            "T1_K": example_points[:, 0], "T2_K": example_points[:, 1],
            "p05_W": limits[0, :, stage], "p50_W": limits[1, :, stage],
            "p95_W": limits[2, :, stage],
        }) for stage in range(2)])
        cv_rmse = pooled.query("model == 'poly2' and strategy == 'contours' and split == 'interior'")
        write_json(models / f"capacity_map_{frequency}hz.json", {
            "schema_version": 1, "frequency_Hz": frequency, "source_sha256": SHA256,
            "geometry_tolerance_K": config["geometry_tolerance_K"],
            "outline_K": list(chart.outline.exterior.coords),
            "intersection_temperatures_K": node_t, "intersection_loads_W": node_q,
            "polynomials": {name: [model.first.serialize(), model.second.serialize()]
                            for name, model in pairs.items()},
            "poly2_interior_cv_rmse_W": cv_rmse.sort_values("stage").RMSE_W.to_list(),
            "poly2_mc_coefficients": draws,
        })
        capacity = CapacityMap(frequency, models)
        forward = capacity.predict_load(55, 12)
        inverse = capacity.predict_temperature(60, 8)
        landmark = nodes.query("Q1_W == 60 and Q2_W == 8").iloc[0]
        roundtrip = capacity.predict_temperature(forward["Q1_W"], forward["Q2_W"])
        boundary = [capacity.predict_temperature(*q) for q in ((0, 0), (80, 0), (0, 20), (80, 20))]
        examples = {
            "forward": forward, "inverse": inverse,
            "manufacturer_Q60W_Q8W_T1_T2_K": landmark[XY].tolist(),
            "roundtrip": roundtrip, "corner_load_requests": boundary,
            "outside_example": capacity.predict_load(99, 25),
        }
        write_json(metrics / f"solver_examples_{frequency}hz.json", examples)
        for name, table in zip(tables, (full, folds, pooled, fold_points, density,
                                       common, trends, draw_frame, mc_examples)):
            tables[name].append(table)
        results[frequency] = {
            "qa": qa, "node_count": len(nodes), "poly1": pairs["poly1"], "poly2": pair,
            "sample_count": {stage: len(table) for stage, table in samples.items()},
            "physics": physics, "trends": trends, "examples": examples,
        }
        logging.info("Rendering figures for %s Hz", frequency)
        chart_figures(chart, samples, nodes, pair, full, folds, pooled, density, figs,
                      config["domain_grid"], alignment)

    combined = {name: pd.concat(frames, ignore_index=True) for name, frames in tables.items()}
    for name, table in combined.items():
        table.to_csv(metrics / f"{name}.csv", index=False)
    matched = combined["heldout_predictions"].query('strategy == "contours" and model in ["poly1", "poly2"]')
    bars = contour_error_bars(matched)
    bars.to_csv(metrics / "linear_fit_errorbars.csv", index=False)
    linear_fit_errorbar_figure(bars, figs / "16_linear_fit_errorbars", alignment)
    (reports / "linear_fit_comparison.md").write_text(
        linear_fit_report(config, results, combined, bars), encoding="utf-8")
    write_json(run_records / "run_manifest.json", {
        "source_sha256": SHA256, "config": config, "platform": platform.platform(),
        "python": platform.python_version(),
        "versions": {package: version(package) for package in (
            "numpy", "scipy", "scikit-learn", "pandas", "pymupdf", "PyYAML", "shapely",
            "matplotlib", "plotly", "tabulate",
        )},
    })
    (reports / "research_report.md").write_text(
        research_report(config, results, combined), encoding="utf-8")
    logging.info("Completed report at %s", reports / "research_report.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/default.yaml")
    parser.add_argument("--local-pdf", type=Path, help="Use a checksum-matched copy if offline.")
    parser.add_argument("--alignment-auditor", type=Path, help="Optional scientific figure QA scripts.")
    parser.add_argument("--digitize-only", action="store_true")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(ROOT, args.config, args.local_pdf, args.alignment_auditor, args.digitize_only)
