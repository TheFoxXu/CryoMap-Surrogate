"""Publish the same data and results contract for all three cryocoolers."""
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pandas as pd
import yaml

from cryocooler.api import CapacityMap
from cryocooler.figures import COLORS, INK, SETTINGS, plt
from cryocooler.models import Polynomial, PolynomialPair
from cryocooler.module_data import (
    CURVE_COLUMNS, FIT_COLUMNS, FIT_SAMPLES, INTERSECTIONS, NODE_COLUMNS, RDK408S_DIGITIZATION_QA,
    PUBLISHED_DEGREES, RDK408S_PDF, SOURCE_CURVES,
)
from cryocooler.validation import contour_error_bars, regional_physics

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "cryocoolers"
FREQUENCIES = (50, 60)
ORIGINAL = "RDK-408S"
SINGLE = "RDK-400B"
MODELS = (ORIGINAL, SINGLE, "RDE-418D4")


def selected_methods(machine, hz):
    if machine == SINGLE:
        return ("pdf_segments",)
    return tuple(f"poly{degree}" for degree in PUBLISHED_DEGREES[machine][hz])


XY = ["T1_K", "T2_K"]
TEMPERATURE_LABELS = {"T1_K": "一级温度 (K)", "T2_K": "二级温度 (K)"}
METHOD = ["frequency_Hz", "stage", "model", "strategy", "selected_for_module"]
SCORES = ["n_test", "n_scored", "coverage", "R2", "MAE_W", "RMSE_W", "max_abs_W", "bias_W"]
METRIC_COLUMNS = {
    "reconstruction.csv": METHOD + ["status", "rank", "condition"] + SCORES,
    "holdout_summary.csv": METHOD + ["split"] + SCORES + ["stress_extrapolation_RMSE_W"],
    "heldout_predictions.csv.gz": METHOD + ["split", "contour_id", "held_load_W", "held_source_path",
                                            "observed_W", "predicted_W", *XY, "stress_extrapolation_W"],
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, record):
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def concatenate(frames):
    return pd.concat(frames, ignore_index=True)


def single_observations(study):
    interim, processed = study / "data/interim", study / "data/processed"
    curves, samples = [], []
    for hz in FREQUENCIES:
        segments = pd.read_csv(interim / f"segments_{hz}hz.csv")
        for endpoint in (0, 1):
            coords = segments.rename(columns={f"T{endpoint}_K": "T_K", f"Q{endpoint}_W": "Q_W",
                                              f"x{endpoint}_pt": "pdf_x_pt", f"y{endpoint}_pt": "pdf_y_pt"})
            coords = coords[["T_K", "Q_W", "pdf_x_pt", "pdf_y_pt", "source_path", "source_page"]]
            curves.append(coords.rename(columns={"T_K": "T1_K"}).assign(
                frequency_Hz=hz, stage=1, contour_id="path_" + coords.source_path.astype(str),
                vertex=endpoint,
            ))
        points = pd.read_csv(processed / f"fit_points_{hz}hz.csv")
        samples.append(points.rename(columns={"T_K": "T1_K", "Q_W": "load_W"}).assign(
            stage=1, contour_id="marker_" + points.source_path.astype(str),
            sampling_method="manufacturer_marker",
        ))
    geometry = concatenate(curves).sort_values(["frequency_Hz", "source_path", "vertex"])
    return geometry, concatenate(samples), pd.DataFrame(columns=NODE_COLUMNS)


def dual_observations(study):
    curves, samples, nodes = [], [], []
    for hz in FREQUENCIES:
        processed = study / "data/processed" / f"{hz}hz"
        curves.append(pd.read_csv(study / "data/interim" / f"{hz}hz/centerlines.csv"))
        nodes.append(pd.read_csv(processed / "intersections.csv"))
        for stage in (1, 2):
            samples.append(pd.read_csv(processed / f"stage{stage}_contours.csv").assign(stage=stage))
    return concatenate(curves), concatenate(samples), concatenate(nodes)


def metric_tables(study, model):
    metrics = study / "outputs/metrics"
    if model == ORIGINAL:
        files = ["reconstruction.csv", "contour_cv.csv", "heldout_predictions.csv"]
        return [pd.read_csv(metrics / name) for name in files]
    if model == SINGLE:
        files = ["reconstruction.csv", "cv_summary.csv", "marker_holdout.csv"]
        tables = [pd.read_csv(metrics / name).assign(stage=1, strategy="markers") for name in files]
        tables[-1] = tables[-1].rename(columns={"T_K": "T1_K"}).assign(
            contour_id="marker_" + tables[-1].held_source_path.astype(str),
            held_load_W=tables[-1].observed_W,
        )
        return tables
    files = ["reconstruction.csv", "cv_summary.csv", "heldout_predictions.csv.gz"]
    return [concatenate(pd.read_csv(metrics / f"{hz}hz" / name) for hz in FREQUENCIES)
            for name in files]


def model_record(study, machine, hz):
    archived = read_json(study / "outputs/models" / f"capacity_map_{hz}hz.json")
    methods = selected_methods(machine, hz)
    method = "_".join(dict.fromkeys(methods))
    if machine == SINGLE:
        domain = {"type": "interval", "temperature_K": archived["domain_K"], "tolerance_K": 0}
        parameters = [{"type": method, "raw_segments": archived["raw_segments"],
                       "load_limits_W": archived["load_limits_W"]}]
        candidates = {"pchip": [dict(type="pchip", **{key: archived[key] for key in
                                ("knot_T_K", "knot_Q_W", "local_cubic_coefficients", "load_limits_W")})]}
    else:
        domain = {"type": "polygon", "temperature_K": archived["outline_K"],
                  "tolerance_K": archived["geometry_tolerance_K"]}
        candidates = {name: [dict(type="polynomial", **stage) for stage in pair]
                      for name, pair in archived["polynomials"].items()}
        parameters = [candidates[name][stage] for stage, name in enumerate(methods)]
        candidates[method] = parameters
    return {"machine": machine, "frequency_Hz": hz, "stages": len(parameters),
            "selected_method": method, "selected_method_by_stage": methods,
            "domain": domain, "parameters_by_stage": parameters,
            "candidate_parameters": candidates}


def record_checks(study, machine, hz):
    if machine == ORIGINAL:
        digitization = read_json(study / RDK408S_DIGITIZATION_QA / f"digitization_qa_{hz}hz.json")
        stability = read_json(study / "outputs/metrics" / f"physical_audit_{hz}hz.json")
    elif machine == SINGLE:
        digitization = read_json(study / "outputs/qa/digitization_qa.json")
        stability = {"pchip_minimum_dQ_dT_W_per_K_on_grid":
                     digitization["panels"][str(hz)]["pchip_minimum_dQ_dT_W_per_K_on_grid"]}
        digitization["panels"] = {str(hz): digitization["panels"][str(hz)]}
    else:
        directory = study / "outputs/qa" / f"{hz}hz"
        digitization = read_json(directory / "digitization_qa.json")
        stability = read_json(directory / "physics_audit.json")
    return {"digitization": digitization, "model_stability": stability}


def solve_cases(study, machine, hz):
    metrics = study / "outputs/metrics"
    if machine == ORIGINAL:
        archived = read_json(metrics / f"solver_examples_{hz}hz.json")
        forward, inverse, roundtrip = ("forward", "inverse", "roundtrip")
    else:
        archived = read_json(metrics / "solver_examples.json")[str(hz)]
        forward, inverse, roundtrip = ("forward", "reverse", "model_roundtrip")
    return {"forward": archived.pop(forward), "inverse": archived.pop(inverse),
            "roundtrip": archived.pop(roundtrip), "additional_cases": archived}


def mixed_408s_cases(study, hz, model, cases, interior_rmse):
    capacity = CapacityMap(hz, study / "outputs/models")
    method = model["selected_method"]
    pair = PolynomialPair(*(Polynomial.from_dict(stage) for stage in model["parameters_by_stage"]))
    capacity.polynomials[method] = pair

    def forward(entry):
        return capacity.predict_load(entry["T1_K"], entry["T2_K"], model=method)

    def inverse(entry):
        return capacity.predict_temperature(entry["Q1_W"], entry["Q2_W"], model=method)

    estimated = forward(cases["forward"])
    estimated["interior_contour_cv_rmse_W"] = interior_rmse
    additional = cases["additional_cases"]
    solved = {
        "forward": estimated, "inverse": inverse(cases["inverse"]), "roundtrip": inverse(estimated),
        "additional_cases": additional | {
            "corner_load_requests": [inverse(entry) for entry in additional["corner_load_requests"]],
            "outside_example": forward(additional["outside_example"]),
        },
    }
    grid = yaml.safe_load((study / "configs/default.yaml").read_text(encoding="utf-8"))["domain_grid"]
    return solved, regional_physics(pair, capacity.domain, grid)


def selected_error_figure(machine, predictions, destination):
    bars = contour_error_bars(predictions[predictions.selected_for_module])
    with plt.rc_context(SETTINGS):
        fig, axes = plt.subplots(2, 2, figsize=(7.1, 5.1), sharey="col", layout="constrained")
        for ax, ((hz, stage), points) in zip(axes.flat, bars.groupby(["frequency_Hz", "stage"]), strict=True):
            points = points.sort_values("held_load_W")
            positions = list(range(len(points)))
            for position, split in zip(positions, points.split):
                if split == "boundary":
                    ax.axvspan(position - .32, position + .32, color="#E9EDF1", lw=0)
            ax.axhline(0, color=INK, lw=.65, ls="--")
            ax.errorbar(positions, points.bias_W, yerr=points.residual_sd_W, fmt="o",
                        color=COLORS[stage], ms=3.6, capsize=3, lw=1)
            degree = {2: "quadratic", 3: "cubic", 4: "quartic"}[PUBLISHED_DEGREES[machine][hz][stage - 1]]
            ax.set(xticks=positions, xticklabels=[f"{q:g}" for q in points.held_load_W],
                   xlim=(-.48, len(points) - .52))
            ax.set_title(f"{hz} Hz  |  Stage {stage} ({degree})", loc="left")
        fig.suptitle(f"{machine}  |  Held-out contour mean error ± 1 SD")
        fig.supylabel("Predicted minus reference load (W)")
        fig.supxlabel("Held contour load (W)")
        fig.savefig(destination, dpi=300)
        plt.close(fig)


def figure_sources(study, machine):
    figures = study / "outputs/figures"
    if machine == ORIGINAL:
        return {"loadmap.png": figures / "18_cubic_stage1_loadmap.png",
                "loadmap.html": figures / "18_cubic_stage1_loadmap_interactive.html"}
    sources = {"loadmap.png": figures / "loadmap.png", "loadmap.html": study / "loadmap.html"}
    if machine == SINGLE:
        sources["holdout_errors.png"] = figures / "holdout_errors.png"
    return sources


def write_pdf_points(data, single):
    source = FIT_SAMPLES if single else INTERSECTIONS
    points = pd.read_csv(data / source, dtype=str)
    columns = ["T1_K", "Q1_W"] if single else [*XY, "Q1_W", "Q2_W"]
    points = points.rename(columns={"load_W": "Q1_W"})
    for hz in FREQUENCIES:
        points.loc[points.frequency_Hz == str(hz), columns].to_csv(
            data / "processed" / f"pdf_points_{hz}hz.csv", index=False)


def format_point_table(points, labels, load_columns):
    for column in points.columns.intersection(XY):
        points[column] = points[column].map(lambda value: f"{float(value):.3f}")
    for column in load_columns:
        points[column] = points[column].str.replace(r"\.0+$", "", regex=True)
    return points.rename(columns=labels).to_markdown(
        index=False, disable_numparse=True, stralign="right")


def fit_point_details(samples, hz):
    labels = {"stage": "负荷级别", "load_W": "该级负荷 (W)", **TEMPERATURE_LABELS}
    points = samples.loc[samples.frequency_Hz == str(hz), list(labels)].copy()
    points["stage"] = points["stage"].map({"1": "一级", "2": "二级"})
    table = format_point_table(points, labels, ["load_W"])
    return (
        f'<a name="fit-points-{hz}-hz"></a>\n\n'
        f"<details>\n<summary>沿线拟合取点（{len(points)} 个）</summary>\n\n"
        "每行的负荷是该级原厂等负荷线的标注值。温度显示三位小数，"
        f"完整精度见[拟合样本 CSV](data/{FIT_SAMPLES.as_posix()})。\n\n"
        f"{table}\n\n</details>"
    )


def fit_comparison(folder):
    metrics = folder / "outputs/metrics"
    key = ["frequency_Hz", "stage", "model", "selected_for_module"]
    holdout = pd.read_csv(metrics / "holdout_summary.csv", dtype={"RMSE_W": str})
    reconstruction = pd.read_csv(metrics / "reconstruction.csv", dtype={"RMSE_W": str})
    errors = holdout.query("strategy == 'contours'").pivot(index=key, columns="split", values="RMSE_W")
    errors["reconstruction"] = reconstruction.query("strategy == 'contours'").set_index(key).RMSE_W
    return errors.rename(columns=lambda split: f"{split}_rmse_W").reset_index()


def write_fit_exports():
    comparisons, coefficients = [], []
    for machine in PUBLISHED_DEGREES:
        folder = MODULES / machine
        comparison = fit_comparison(folder)
        comparison.insert(0, "machine", machine)
        comparisons.append(comparison)
        for hz in FREQUENCIES:
            model = read_json(folder / "outputs/models" / f"capacity_map_{hz}hz.json")
            for stage, params in enumerate(model["parameters_by_stage"], 1):
                method = model["selected_method_by_stage"][stage - 1]
                for (i, j), c in zip(params["powers"], params["physical_coefficients"], strict=True):
                    coefficients.append((machine, hz, stage, method, i, j, c))
    pd.concat(comparisons).to_csv(MODULES / "fit_comparison.csv", index=False)
    columns = ["machine", "frequency_Hz", "stage", "model", "T1_power", "T2_power", "coefficient"]
    pd.DataFrame(coefficients, columns=columns).to_csv(MODULES / "fit_coefficients.csv", index=False)


def fit_table(folder):
    rows = ["| 频率 | 冷头 | 一次 | 二次 | 三次 | 四次 | 五次 | 所选模型边界 RMSE |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    scores = fit_comparison(folder).astype({"interior_rmse_W": float, "boundary_rmse_W": float})
    for (hz, stage), group in scores.groupby(["frequency_Hz", "stage"]):
        errors = [f"**{r.interior_rmse_W:.3f}**" if r.selected_for_module else f"{r.interior_rmse_W:.3f}"
                  for r in group.sort_values("model").itertuples()]
        boundary = group.loc[group.selected_for_module, "boundary_rmse_W"].item()
        label = "一级" if stage == 1 else "二级"
        rows.append(f"| {hz} Hz | {label} | " + " | ".join(errors) + f" | {boundary:.3f} |")
    return "\n".join(rows)


def write_readme(folder, machine, study, stages):
    labels = {"pdf_segments": "原厂线段直读", "poly2": "二次", "poly3": "三次", "poly4": "四次"}
    point_labels = {"Q1_W": "一级负荷 (W)", "Q2_W": "二级负荷 (W)", **TEMPERATURE_LABELS}
    load_columns = ["Q1_W", "Q2_W"][:stages]
    temperature_columns = XY[:stages]
    fit_samples = pd.read_csv(folder / "data" / FIT_SAMPLES, dtype=str) if stages == 2 else None
    point_sections = []
    for hz in FREQUENCIES:
        path = f"data/processed/pdf_points_{hz}hz.csv"
        points = pd.read_csv(folder / path, dtype=str)[load_columns + temperature_columns]
        table = format_point_table(points, point_labels, load_columns)
        section = f"### {hz} Hz\n\n{table}\n\n[下载 CSV]({path})"
        if fit_samples is not None:
            section += "\n\n" + fit_point_details(fit_samples, hz)
        point_sections.append(section)
    point_tables = "\n\n".join(point_sections)
    fit_point_entry = ""
    if fit_samples is not None:
        links = " · ".join(f"[{hz} Hz](#fit-points-{hz}-hz)" for hz in FREQUENCIES)
        fit_point_entry = f"| 沿线拟合取点 | {links} |\n"
    description = "按内部整线留出 RMSE 选择拟合阶数。" + "。".join(
        f"{hz} Hz " + "、".join(f"{stage}级{labels[method]}" for stage, method in
                               zip("一二", selected_methods(machine, hz))) for hz in FREQUENCIES) + "。"
    if machine == SINGLE:
        description = ("按原厂 PDF 线段直接读取制冷量，50 Hz 共 115 段，60 Hz 共 116 段。"
                       "图谱只显示原厂线段和标记。PCHIP 仅保留在研究对照中。"
                       "[断段、竖线与端点规则](../../new_maps/README.md#rdk-400b-单级图)")
    else:
        description += (
            "\n\n### 拟合阶数与误差（W）\n\n"
            "一次至五次列为内部整线留出 RMSE，**粗体**为发布模型。末列单独报告留出最低或最高负荷线时的误差。\n\n"
            + fit_table(folder) +
            "\n\n[各阶误差 CSV](../fit_comparison.csv) · [发布系数 CSV](../fit_coefficients.csv) · "
            "[适用范围与负斜率说明](../../docs/limitations.md)\n\n### 数据文件"
        )
    folder.joinpath("README.md").write_text(
        f"""# {machine}

{stages} 级制冷机 · 50 Hz 和 60 Hz

{description}

| 资料 | 文件 |
| --- | --- |
| 原始数据 | [原厂 PDF](data/raw/capacity_map.pdf) · [来源与标定](configs/calibration.yaml) |
| PDF 取点结果 | [50 Hz](#50-hz) · [60 Hz](#60-hz) |
{fit_point_entry}| 数字化 | [原厂曲线坐标](data/interim/source_curves.csv) · [拟合样本](data/processed/fit_samples.csv) · [交点](data/processed/intersections.csv) |
| 拟合 | [50 Hz 模型](outputs/models/capacity_map_50hz.json) · [60 Hz 模型](outputs/models/capacity_map_60hz.json) · [{"原厂曲线图" if machine == SINGLE else "拟合图"}](outputs/figures/loadmap.png) |
| 误差 | [重建](outputs/metrics/reconstruction.csv) · [留出汇总](outputs/metrics/holdout_summary.csv) · [逐点预测](outputs/metrics/heldout_predictions.csv.gz) · [误差图](outputs/figures/holdout_errors.png) |
| 求解 | [正算、反解与回算](outputs/metrics/solver_examples.json) · [离线交互图](outputs/figures/loadmap.html) |
| 核验 | [数字化与模型检查](outputs/qa/checks.json) · [运行清单](outputs/run_records/manifest.json) |

[统一字段和复算入口](../README.md) · [完整研究与扩展图件]({study})

## 原厂 PDF 取点结果

{point_tables}
""", encoding="utf-8")


def build_module(machine):
    original, single = machine == ORIGINAL, machine == SINGLE
    study = ROOT if original else ROOT / "new_maps" / machine
    folder = MODULES / machine
    paths = ("configs", "data/raw", "data/interim", "data/processed", "outputs/models",
             "outputs/figures", "outputs/metrics", "outputs/qa", "outputs/run_records")
    for path in paths:
        (folder / path).mkdir(parents=True, exist_ok=True)
    config_path = study / "configs/calibration.yaml"
    calibration = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    prior_manifest_path = study / "outputs/run_records/run_manifest.json"
    prior_manifest = read_json(prior_manifest_path)
    original_pdf = ("RDK-408S_RoHS_Capacity_Map.pdf" if original else calibration["source"])
    raw_path = ROOT / RDK408S_PDF if original else study / "data/raw" / original_pdf
    pdf_sha256 = sha256(raw_path.read_bytes()).hexdigest()
    expected_sha256 = prior_manifest["source_sha256"] if original else calibration["sha256"]
    if pdf_sha256 != expected_sha256:
        raise ValueError(f"Unrecognized manufacturer PDF for {machine}: {raw_path.name}")
    if not original:
        shutil.copyfile(raw_path, folder / "data/raw/capacity_map.pdf")
    source_pages = {hz: calibration[hz]["page"] if original else calibration["source_page"]
                    for hz in FREQUENCIES}
    source_record = {"machine": machine, "stages": 1 if single else 2, "frequency_Hz": list(FREQUENCIES),
                     "original_filename": original_pdf, "source_pdf": "data/raw/capacity_map.pdf",
                     "sha256": pdf_sha256, "source_pages": source_pages, "compressor": "F-50",
                     "helium_lines_m": 6 if original else calibration["helium_lines_m"]}
    (folder / "configs/calibration.yaml").write_text(
        yaml.safe_dump(source_record | {"source_calibration": calibration}, sort_keys=False), encoding="utf-8")
    if original:
        for filename in (SOURCE_CURVES, FIT_SAMPLES, INTERSECTIONS):
            if not (folder / "data" / filename).is_file():
                raise FileNotFoundError(f"Missing {filename}. Run scripts/run_pipeline.py --digitize-only.")
    else:
        geometry, samples, nodes = single_observations(study) if single else dual_observations(study)
        for frame, columns, filename in (
            (geometry, CURVE_COLUMNS, SOURCE_CURVES),
            (samples, FIT_COLUMNS, FIT_SAMPLES),
            (nodes, NODE_COLUMNS, INTERSECTIONS),
        ):
            frame.reindex(columns=columns).to_csv(folder / "data" / filename, index=False)
    write_pdf_points(folder / "data", single)
    tables = dict(zip(METRIC_COLUMNS, metric_tables(study, machine), strict=True))
    methods = {(hz, stage): method for hz in FREQUENCIES
               for stage, method in enumerate(selected_methods(machine, hz), 1)}
    strategy = "markers" if single else "contours"
    for name, table in tables.items():
        keys = pd.MultiIndex.from_frame(table[["frequency_Hz", "stage"]])
        table["selected_for_module"] = (table.strategy == strategy) & table.model.eq(keys.map(methods))
        compression = {"method": "gzip", "mtime": 0} if name.endswith(".gz") else None
        table.reindex(columns=METRIC_COLUMNS[name]).to_csv(folder / "outputs/metrics" / name,
                                                          index=False, compression=compression)
    cases, checks = {}, {}
    summary = tables["holdout_summary.csv"]
    for hz in FREQUENCIES:
        model = model_record(study, machine, hz)
        write_json(folder / "outputs/models" / f"capacity_map_{hz}hz.json", model)
        cases[hz] = solve_cases(study, machine, hz)
        checks[hz] = record_checks(study, machine, hz)
        if original:
            rmse = summary.query("frequency_Hz == @hz and split == 'interior' and selected_for_module")
            cases[hz], stability = mixed_408s_cases(
                study, hz, model, cases[hz], rmse.sort_values("stage").RMSE_W.tolist())
            checks[hz]["model_stability"][model["selected_method"]] = stability
    write_json(folder / "outputs/metrics/solver_examples.json", cases)
    write_json(folder / "outputs/qa/checks.json",
               {"intersections_applicable": not single, "by_frequency_Hz": checks})
    for after, before in figure_sources(study, machine).items():
        shutil.copyfile(before, folder / "outputs/figures" / after)
    if not single:
        selected_error_figure(machine, tables["heldout_predictions.csv.gz"],
                              folder / "outputs/figures/holdout_errors.png")
    write_readme(folder, machine, "../../" if original else f"../../new_maps/{machine}/",
                 source_record["stages"])
    manifest = "outputs/run_records/manifest.json"
    entries = {path.relative_to(folder).as_posix(): sha256(path.read_bytes()).hexdigest()
               for path in sorted(folder.rglob("*"))
               if path.is_file() and path.relative_to(folder).as_posix() != manifest}
    write_json(folder / manifest, {
        "source": source_record, "validation_unit": "marker" if single else "whole_contour",
        "module_builder_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "archived_run_manifest": prior_manifest, "file_sha256": entries,
    })
    return {*entries, manifest}


def main():
    inventories = {machine: build_module(machine) for machine in MODELS}
    write_fit_exports()
    baseline = inventories[ORIGINAL]
    for machine, files in inventories.items():
        if files != baseline:
            raise ValueError(f"{machine} has a different module layout: {sorted(files ^ baseline)}")
        print(f"{machine}: {len(files)} files")


if __name__ == "__main__":
    main()
