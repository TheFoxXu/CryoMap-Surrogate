from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cryocooler import CapacityMap, predict_load, predict_temperature
from cryocooler.models import UnidentifiablePolynomial, fit_interpolator, fit_polynomial
from cryocooler.module_data import INTERSECTIONS, RDK408S_DATA
from cryocooler.validation import contour_error_bars, metrics

ROOT = Path(__file__).resolve().parents[1]


def test_polynomial_conversion_and_derivatives():
    rng = np.random.default_rng(2)
    xy = rng.uniform([24, 7], [80, 21], (100, 2))
    t1, t2 = xy.T
    actual = 1.5 + 3*t1 - 4*t2 + .05*t1**2 + .02*t1*t2 - .1*t2**2
    model = fit_polynomial(xy, actual, 2)
    np.testing.assert_allclose(model.physical_coefficients(), [1.5, 3, -4, .05, .02, -.1],
                               atol=1e-9)
    np.testing.assert_allclose(model.jacobian(xy),
                               np.column_stack([3+.1*t1+.02*t2, -4+.02*t1-.2*t2]))
    np.testing.assert_allclose(model.predict(xy), actual)


def test_rank_deficiency_and_constant_r2():
    xy = np.column_stack((np.arange(10), np.ones(10)))
    with pytest.raises(UnidentifiablePolynomial):
        fit_polynomial(xy, xy[:, 0], 2)
    result = metrics(np.array([0, 0]), np.array([1, np.nan]))
    assert np.isnan(result["R2"])
    assert result["RMSE_W"] == 1 and result["coverage"] == .5


@pytest.mark.parametrize("model", ["linear_nd", "clough_tocher", "rbf"])
def test_scattered_models_interpolate_nodes_and_refuse_extrapolation(model):
    nodes = pd.read_csv(ROOT / RDK408S_DATA / INTERSECTIONS).query("frequency_Hz == 50")
    temperatures = nodes[["T1_K", "T2_K"]].to_numpy()
    load = nodes[["Q1_W", "Q2_W"]].to_numpy()
    fitted = fit_interpolator(model, temperatures, load)
    np.testing.assert_allclose(fitted.predict(temperatures), load, atol=1e-8)
    assert np.isnan(fitted.predict([[12, 30]])).all()


@pytest.mark.parametrize("frequency", [50, 60])
def test_chart_domain_and_forward_inverse_roundtrip(frequency):
    chart = CapacityMap(frequency)
    minimum_t1, _, _, maximum_t2 = chart.domain.boundary.bounds
    assert predict_load(minimum_t1 + .1, maximum_t2 - .1, frequency)["status"] == (
        "outside_calibration_domain"
    )
    load = predict_load(55, 12, frequency)
    assert load["status"] == "ok"
    assert np.asarray(load["digitization_p05_p95_W"]).shape == (2, 2)
    result = predict_temperature(load["Q1_W"], load["Q2_W"], frequency)
    assert result["status"] == "ok"
    assert result["starts_tried"] > 16
    assert not result["multiple_solutions_found"]
    np.testing.assert_allclose([result["T1_K"], result["T2_K"]], [55, 12], atol=1e-6)
    assert max(map(abs, result["residual_W"])) < 1e-6


def test_inverse_failure_statuses_and_negative_forward():
    model = CapacityMap(50)
    assert model.predict_temperature(90, 8)["status"] == "outside_load_range"
    missing = model.predict_temperature(0, 0)
    assert missing["status"] == "no_in_domain_root_found"
    assert missing["best_attempt"] is not None and missing["T1_K"] is None
    xx, yy, mask = model.domain.grid(70)
    t = np.column_stack([xx[mask], yy[mask]])
    q2 = model.surrogate("poly2").predict(t)[:, 1]
    result = model.predict_load(*t[q2.argmin()])
    assert result["Q2_W"] < 0
    assert result["warnings"]
    with pytest.raises(ValueError, match="Frequency"):
        CapacityMap(55)


def test_inverse_reports_both_synthetic_roots():
    """Exercise branch reporting with an analytic test double."""
    class Folded:
        def predict(self, x):
            a, b = np.atleast_2d(x).T
            return np.column_stack(((a - 55)**2 / 20 + 20, b))

        def jacobian(self, x):
            n = len(np.atleast_2d(x))
            out = np.zeros((n, 2, 2))
            out[:, 0, 0] = (np.atleast_2d(x)[:, 0] - 55) / 10
            out[:, 1, 1] = 1
            return out

    chart = CapacityMap(50)
    chart.polynomials["test"] = Folded()
    solution = chart.predict_temperature(21.25, 12, "test")
    assert solution["multiple_solutions_found"]
    assert solution["T1_K"] is None
    np.testing.assert_allclose([r["T1_K"] for r in solution["solutions"]], [50, 60], atol=1e-6)


def test_whole_contour_validation_summary_matches_exported_predictions():
    path = ROOT / "outputs/metrics"
    rows = pd.read_csv(path / "heldout_predictions.csv")
    cv = pd.read_csv(path / "contour_cv.csv")
    partial = rows.query("stage == 2 and frequency_Hz == 60 and model == 'poly2' "
                         "and strategy == 'contours' and split == 'interior'")
    assert partial.groupby("contour_id").size().to_list() == [401, 401]
    assert partial.held_load_W.equals(partial.observed_W)
    expected = cv.query("stage == 2 and frequency_Hz == 60 and model == 'poly2' "
                        "and strategy == 'contours' and split == 'interior'").iloc[0].RMSE_W
    assert metrics(partial.observed_W.to_numpy(), partial.predicted_W.to_numpy())["RMSE_W"] == pytest.approx(expected)


def test_error_bars_separate_contour_bias_and_spread():
    folds = pd.DataFrame({
        "frequency_Hz": 50, "stage": 2, "model": "poly1", "strategy": "contours",
        "split": ["boundary", "boundary", "interior", "interior"],
        "held_load_W": [0, 0, 8, 8], "contour_id": ["Q2_0W", "Q2_0W", "Q2_8W", "Q2_8W"],
        "observed_W": [0, 0, 8, 8], "predicted_W": [2, 4, 7, 7],
    })
    bars = contour_error_bars(folds).set_index("held_load_W")
    np.testing.assert_allclose(bars.loc[[0, 8], "mean_predicted_W"], [3, 7])
    np.testing.assert_allclose(bars.loc[[0, 8], "bias_W"], [3, -1])
    np.testing.assert_allclose(bars.loc[[0, 8], "residual_sd_W"], [1, 0])
    np.testing.assert_allclose(bars.RMSE_W**2, bars.bias_W**2 + bars.residual_sd_W**2)
