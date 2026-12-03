"""Evaluate chart reconstruction under contour-level holdouts and digitization perturbations."""
from itertools import product
from time import perf_counter

import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point

from .digitize import Array, Chart, XY, intersections, sampled
from .models import (
    INTERPOLATORS, Domain, PolynomialPair, UnidentifiablePolynomial, fit_interpolator,
    fit_polynomial,
)

DEGREES = range(1, 6)


def metrics(reference: Array, predicted: Array) -> dict:
    valid = np.isfinite(predicted)
    residuals = predicted[valid] - reference[valid]
    total = len(reference)
    result = {"n_test": total, "n_scored": int(valid.sum()), "coverage": valid.mean()}
    if not valid.any():
        return result | dict.fromkeys(("R2", "MAE_W", "RMSE_W", "max_abs_W", "bias_W"), np.nan)
    tss = np.sum((reference[valid] - np.mean(reference[valid])) ** 2)
    return result | {
        "R2": 1 - np.sum(residuals**2) / tss if tss else np.nan,
        "MAE_W": np.mean(np.abs(residuals)), "RMSE_W": np.sqrt(np.mean(residuals**2)),
        "max_abs_W": np.max(np.abs(residuals)), "bias_W": np.mean(residuals),
    }


def extract(chart: Chart, finer: Chart, count: int) -> tuple[dict, pd.DataFrame, dict]:
    data = sampled(chart, count)
    nodes = intersections(chart)
    checks = []
    for a, b in zip(chart.contours, finer.contours):
        curve = LineString(a.pdf_points)
        stations = data[a.stage].query("contour_id == @a.id")[XY].to_numpy()
        station_error = max(curve.distance(Point(p)) for p in chart.axes.pdf(stations))
        convergence = curve.hausdorff_distance(LineString(b.pdf_points))
        label_boxes = [w for w in chart.labels if w[4] == f"{a.load:g}W"]
        distance = min(curve.distance(Point((x0+x1)/2, (y0+y1)/2))
                       for x0, y0, x1, y1, _ in label_boxes)
        checks.append({
            "contour_id": a.id, "path_seq": a.seq, "segment_start": a.start,
            "segment_stop": a.stop, "stroke_width_pt": a.width,
            "distance_to_label_center_pt": distance,
            "subdivision_hausdorff_pt": convergence, "station_centerline_gap_pt": station_error,
        })
    finer_nodes = intersections(finer)
    if not nodes[["Q1_W", "Q2_W"]].equals(finer_nodes[["Q1_W", "Q2_W"]]):
        raise ValueError("Intersection inventory changes under curve refinement.")
    max_shift = (nodes[XY] - finer_nodes[XY]).abs().max().tolist()
    qa = {
        "frequency_Hz": chart.frequency, "page": chart.source_page, "frame_pt": chart.frame,
        "slope_K_per_pt": chart.axes.slopes.tolist(), "offset_K": chart.axes.offsets.tolist(),
        "axis_tick_max_residual_pt": chart.axes.tick_residual_pt.tolist(),
        "plot_limits_K": chart.axes.limits.tolist(), "bounds_K": chart.outline.bounds,
        "contours": checks, "max_intersection_refinement_shift_K": max_shift,
        "maximum_intersection_join_gap_pt": float(nodes.gap_pt.max()),
        "intersection_methods": nodes.intersection_method.value_counts().to_dict(),
    }
    return data, nodes, qa


def rows_for(table: pd.DataFrame) -> tuple[Array, Array]:
    return table[XY].to_numpy(), table.load_W.to_numpy()


def validate(chart: Chart, samples: dict, nodes: pd.DataFrame, dens: list[int]):
    """Score all models on a fixed high-resolution digitized reference."""
    frequency = chart.frequency
    dense = sampled(chart, 401)
    node_t = nodes[XY].to_numpy()
    node_q = nodes[["Q1_W", "Q2_W"]].to_numpy()
    polynomials = {}
    full, fold_records, fold_points, density = [], [], [], []
    for stage, data in samples.items():
        truth, loads = rows_for(dense[stage])
        xy, q = rows_for(data)
        group = dense[stage].contour_id.to_numpy()
        load_levels = np.unique(loads)
        base = {"frequency_Hz": frequency, "stage": stage}
        polynomials[stage] = {}
        for degree in DEGREES:
            name = f"poly{degree}"
            try:
                p = fit_polynomial(xy, q, degree)
            except UnidentifiablePolynomial as error:
                full.append(base | {"model": name, "strategy": "contours", "status": "rank_deficient",
                                    "rank": error.rank, "condition": error.condition})
                continue
            polynomials[stage][degree] = p
            full.append(base | {"model": name, "strategy": "contours", "status": "ok",
                                "rank": p.rank, "condition": p.condition}
                        | metrics(loads, p.predict(truth)))
        node_poly = fit_polynomial(node_t, node_q[:, stage-1], 2)
        full.append(base | {"model": "poly2", "strategy": "intersections", "status": "ok",
                            "rank": node_poly.rank, "condition": node_poly.condition}
                    | metrics(loads, node_poly.predict(truth)))
        for name in INTERPOLATORS:
            interpolator = fit_interpolator(name, node_t, node_q)
            full.append(base | {"model": name, "strategy": "intersections", "status": "ok"}
                        | metrics(loads, interpolator.predict(truth)[:, stage-1]))
        for load in load_levels:
            test = loads == load
            label = "boundary" if load in (load_levels[0], load_levels[-1]) else "interior"
            train = q != load
            keep_nodes = node_q[:, stage-1] != load
            fitters = [(f"poly{d}", "contours", xy[train], q[train], d) for d in DEGREES]
            fitters.append(("poly2", "intersections", node_t[keep_nodes],
                            node_q[keep_nodes, stage-1], 2))
            fitters.extend((name, "intersections", node_t[keep_nodes],
                            node_q[keep_nodes], None) for name in INTERPOLATORS)
            for name, strategy, t_train, q_train, degree in fitters:
                record = base | {"model": name, "strategy": strategy, "split": label,
                                 "held_load_W": load, "contour_id": group[test][0]}
                try:
                    if degree is None:
                        model = fit_interpolator(name, t_train, q_train)
                        predicted = model.predict(truth[test])[:, stage-1]
                        diagnostic = {}
                    else:
                        model = fit_polynomial(t_train, q_train, degree)
                        predicted = model.predict(truth[test])
                        diagnostic = {"rank": model.rank, "condition": model.condition}
                except UnidentifiablePolynomial as error:
                    diagnostic = {"rank": error.rank, "condition": error.condition,
                                  "status": "rank_deficient"}
                    predicted = np.full(test.sum(), np.nan)
                fold_records.append(record | {"status": "ok"} | diagnostic
                                    | metrics(loads[test], predicted))
                fold_points.append(pd.DataFrame({
                    **record, "observed_W": loads[test], "predicted_W": predicted,
                    XY[0]: truth[test, 0], XY[1]: truth[test, 1],
                }))
        reference = fit_polynomial(*rows_for(sampled(chart, max(dens))[stage]), 2)
        for n in dens:
            t_n, q_n = rows_for(sampled(chart, n)[stage])
            timings = []
            for _ in range(7):
                start = perf_counter()
                model = fit_polynomial(t_n, q_n, 2)
                timings.append((perf_counter() - start) * 1000)
            coefficient_delta = model.physical_coefficients() - reference.physical_coefficients()
            label = np.isin(loads, load_levels[1:-1])
            held_out = np.full(len(loads), np.nan)
            for load in load_levels:
                fold = fit_polynomial(t_n[q_n != load], q_n[q_n != load], 2)
                held_out[loads == load] = fold.predict(truth[loads == load])
            density.append(base | {
                "n_per_contour": n, "condition": model.condition,
                "fit_ms_median_7_runs": np.median(timings),
                "max_prediction_delta_vs_max_density_W": np.max(
                    np.abs(model.predict(truth) - reference.predict(truth))),
                "cv_interior_RMSE_W": metrics(loads[label], held_out[label])["RMSE_W"],
                "cv_boundary_RMSE_W": metrics(loads[~label], held_out[~label])["RMSE_W"],
            } | {f"delta_T1p{i}_T2p{j}": d for (i, j), d in zip(model.powers, coefficient_delta)}
                | metrics(loads, model.predict(truth)))
    return polynomials, pd.DataFrame(full), pd.DataFrame(fold_records), pd.concat(fold_points), pd.DataFrame(density)


def pool_folds(folds: pd.DataFrame) -> pd.DataFrame:
    key = ["frequency_Hz", "stage", "model", "strategy", "split"]
    rows = []
    for values, frame in folds.groupby(key):
        rows.append(dict(zip(key, values)) | metrics(frame.observed_W.to_numpy(),
                                                     frame.predicted_W.to_numpy()))
    return pd.DataFrame(rows)


def contour_error_bars(folds: pd.DataFrame) -> pd.DataFrame:
    """Summarize bias and descriptive spread across sites on each held contour."""
    key = ["frequency_Hz", "stage", "model", "strategy", "split", "held_load_W", "contour_id"]
    rows = []
    for values, frame in folds.groupby(key):
        reference = frame.observed_W.to_numpy()
        predicted = frame.predicted_W.to_numpy()
        scores = metrics(reference, predicted)
        valid = np.isfinite(predicted)
        sd = np.std(predicted[valid] - reference[valid]) if valid.any() else np.nan
        rows.append(dict(zip(key, values)) | {
            "n_test": scores["n_test"], "n_scored": scores["n_scored"],
            "mean_predicted_W": predicted[valid].mean() if valid.any() else np.nan,
            "bias_W": scores["bias_W"], "residual_sd_W": sd, "RMSE_W": scores["RMSE_W"],
        })
    return pd.DataFrame(rows)


def monte_carlo(chart: Chart, data: dict, draws: int, axis_error: float, seed: int):
    """Propagate bounded shared axis and smooth correlated contour line placement errors."""
    rng = np.random.default_rng(seed + chart.frequency)
    k = chart.frame
    axis_corners = np.array(k[:2]), np.array(k[2:])
    left_top, right_bottom = axis_corners
    jitter = rng.uniform(-axis_error, axis_error, (draws, 2, 2))
    coefficients = {}
    for stage, table in data.items():
        xy, q = rows_for(table)
        xy_pdf = chart.axes.pdf(xy)
        groups = []
        for contour in chart.contours:
            if contour.stage != stage:
                continue
            idx = np.flatnonzero(table.contour_id.to_numpy() == contour.id)
            derivative = np.gradient(xy_pdf[idx], axis=0)
            normals = derivative[:, ::-1] * [-1, 1]
            normals /= np.linalg.norm(normals, axis=1, keepdims=True)
            groups.append((idx, normals, contour.width / 2))
        coefficients[stage] = []
        for endpoints in jitter:
            perturbed = xy_pdf.copy()
            for idx, normals, bound in groups:
                amplitude = np.interp(np.linspace(0, 1, len(idx)), np.linspace(0, 1, 6),
                                      rng.uniform(-bound, bound, 6))
                perturbed[idx] += amplitude[:, None] * normals
            new_left_top, new_right_bottom = left_top + endpoints[0], right_bottom + endpoints[1]
            calibrated_pdf = (left_top + (perturbed - new_left_top)
                              * (right_bottom - left_top) / (new_right_bottom - new_left_top))
            model = fit_polynomial(chart.axes.temperature(calibrated_pdf), q, 2)
            coefficients[stage].append(model.physical_coefficients())
    return np.stack([coefficients[1], coefficients[2]], axis=1)


def regional_physics(model, domain: Domain, count: int) -> dict:
    xx, yy, mask = domain.grid(count)
    temperatures = np.column_stack([xx[mask], yy[mask]])
    load = model.predict(temperatures)
    valid = np.isfinite(load).all(axis=1)
    load = load[valid]
    j = model.jacobian(temperatures[valid])
    j = j[np.isfinite(j).all(axis=(1, 2))]
    determinant = np.linalg.det(j)
    condition = np.linalg.cond(j)
    scaled = j * np.ptp(np.array(domain.boundary.bounds).reshape(2, 2), axis=0) / np.array([80, 20])[None, :, None]
    return {
        "grid_n": int(len(temperatures)), "n_covered": int(valid.sum()),
        "n_with_finite_jacobian": len(j), "load_min_W": load.min(axis=0).tolist(),
        "load_max_W": load.max(axis=0).tolist(), "negative_count": (load < -1e-8).sum(axis=0).tolist(),
        "derivative_min_W_per_K": j.min(axis=0).tolist(),
        "derivative_max_W_per_K": j.max(axis=0).tolist(),
        "negative_derivative_count": (j < -1e-8).sum(axis=0).tolist(),
        "determinant_min": float(determinant.min()), "determinant_max": float(determinant.max()),
        "determinant_nonpositive_count": int((determinant <= 0).sum()),
        "condition_p50_p95_max": [*np.percentile(condition, [50, 95]), float(condition.max())],
        "condition_scaled_p50_p95_max": [*np.percentile(np.linalg.cond(scaled), [50, 95]),
                                         float(np.linalg.cond(scaled).max())],
    }


def compare_local_trends(model: PolynomialPair, nodes: pd.DataFrame) -> pd.DataFrame:
    """Estimate two-variable finite-difference trends at chart-cell centers."""
    node = {(r.Q1_W, r.Q2_W): np.array([r.T1_K, r.T2_K]) for r in nodes.itertuples()}
    u, v = (sorted(nodes[q].unique()) for q in ("Q1_W", "Q2_W"))
    rows = []
    for (a, b), (c, d) in product(zip(u[:-1], u[1:]), zip(v[:-1], v[1:])):
        p00, p10, p01, p11 = (node[key] for key in ((a, c), (b, c), (a, d), (b, d)))
        center = (p00 + p10 + p01 + p11) / 4
        dt_dq = np.column_stack([(p10-p00+p11-p01)/(2*(b-a)), (p01-p00+p11-p10)/(2*(d-c))])
        reference = np.linalg.solve(dt_dq, np.eye(2))
        estimates = model.jacobian(center)[0]
        for stage, axis in product(range(2), repeat=2):
            rows.append({
                "Q1_low_W": a, "Q1_high_W": b, "Q2_low_W": c, "Q2_high_W": d,
                "T1_K": center[0], "T2_K": center[1], "stage": stage+1, "axis": axis+1,
                "map_finite_difference_W_per_K": reference[stage, axis],
                "model_derivative_W_per_K": estimates[stage, axis],
                "same_sign": np.sign(reference[stage, axis]) == np.sign(estimates[stage, axis]),
            })
    return pd.DataFrame(rows)


def common_support_scores(chart: Chart, polynomials: dict, nodes: pd.DataFrame) -> pd.DataFrame:
    """Compare full-data reconstructions where all interpolation methods have support."""
    xy = nodes[XY].to_numpy()
    q = nodes[["Q1_W", "Q2_W"]].to_numpy()
    interpolators = {name: fit_interpolator(name, xy, q) for name in INTERPOLATORS}
    rows = []
    for stage, data in sampled(chart, 401).items():
        t, load = rows_for(data)
        predictions = {name: interp.predict(t)[:, stage - 1] for name, interp in interpolators.items()}
        predictions["poly2_intersections"] = fit_polynomial(xy, q[:, stage - 1], 2).predict(t)
        predictions.update({f"poly{d}": p.predict(t) for d, p in polynomials[stage].items()})
        mask = np.isfinite(np.column_stack(list(predictions.values()))).all(axis=1)
        for name, guess in predictions.items():
            rows.append({"frequency_Hz": chart.frequency, "stage": stage, "model": name,
                         "original_n": len(load), "fraction_kept": mask.mean()}
                        | metrics(load[mask], guess[mask]))
    return pd.DataFrame(rows)
