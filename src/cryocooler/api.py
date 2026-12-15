"""Research solvers and the forward API for the interactive Loadmap."""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import Polygon

from .digitize import Array
from .models import Domain, Polynomial, PolynomialPair, fit_interpolator
from .operating import OperatingMap, predict_operating_load

__all__ = ["CapacityMap", "predict_load", "predict_temperature", "OperatingMap", "predict_operating_load"]

DEFAULT_DIRECTORY = Path(__file__).resolve().parents[2] / "outputs/models"


class CapacityMap:
    """Load the serialized model for one frequency from a completed pipeline run."""

    def __init__(self, frequency: int, model_directory: Path = DEFAULT_DIRECTORY):
        if frequency not in (50, 60):
            raise ValueError("Frequency must be 50 or 60 Hz.")
        self.frequency = int(frequency)
        artifact = Path(model_directory) / f"capacity_map_{self.frequency}hz.json"
        record = json.loads(artifact.read_text(encoding="utf-8"))
        self.domain = Domain(Polygon(record["outline_K"]), record["geometry_tolerance_K"])
        self.polynomials = {
            name: PolynomialPair(*(Polynomial.from_dict(entry) for entry in pair))
            for name, pair in record["polynomials"].items()
        }
        self.node_temperatures = np.asarray(record["intersection_temperatures_K"])
        self.node_loads = np.asarray(record["intersection_loads_W"])
        self.load_limits = np.column_stack((self.node_loads.min(0), self.node_loads.max(0)))
        self.selected_model = record.get("selected_model", "poly2")
        self.selected_rmse = record.get("selected_interior_cv_rmse_W")
        self.chart_cv_rmse = record["poly2_interior_cv_rmse_W"]
        self.coefficient_draws = np.asarray(record["poly2_mc_coefficients"])
        self.interpolators = {}

    def surrogate(self, name: str):
        if name in self.polynomials:
            return self.polynomials[name]
        if name not in self.interpolators:
            self.interpolators[name] = fit_interpolator(name, self.node_temperatures, self.node_loads)
        return self.interpolators[name]

    def predict_load(self, T1: float, T2: float, model: str | None = None) -> dict:
        model = model or self.selected_model
        xy = np.array([T1, T2], dtype=float)
        if not np.isfinite(xy).all():
            raise ValueError("Temperatures must be finite.")
        surrogate = self.surrogate(model)
        inside = bool(self.domain.contains(xy)[0])
        result = {
            "T1_K": float(xy[0]), "T2_K": float(xy[1]), "frequency_Hz": self.frequency,
            "model": model, "in_calibration_domain": inside, "in_model_domain": False,
            "Q1_W": None, "Q2_W": None, "digitization_p05_p95_W": None, "warnings": [],
            "interior_contour_cv_rmse_W": (self.chart_cv_rmse if model == "poly2" else
                                           self.selected_rmse if model == self.selected_model else None),
        }
        if not inside:
            return result | {"status": "outside_calibration_domain"}
        q = surrogate.predict(xy)[0]
        if not np.isfinite(q).all():
            return result | {"status": "outside_model_domain"}
        if (q < self.load_limits[:, 0] - 1e-8).any() or (q > self.load_limits[:, 1] + 1e-8).any():
            result["warnings"].append("Model prediction is outside the chart's marked load range.")
        if model == "poly2" and len(self.coefficient_draws):
            terms = np.prod(xy[None, :] ** surrogate.first.powers, axis=1)
            result["digitization_p05_p95_W"] = np.percentile(
                self.coefficient_draws @ terms, [5, 95], axis=0).T.tolist()
        return result | {"status": "ok", "in_model_domain": True,
                         "Q1_W": float(q[0]), "Q2_W": float(q[1])}

    def predict_temperature(self, Q1: float, Q2: float, model: str | None = None) -> dict:
        """Search multiple bounded starts, retaining only roots within the chart polygon."""
        model = model or self.selected_model
        target = np.array([Q1, Q2], dtype=float)
        if not np.isfinite(target).all():
            raise ValueError("Loads must be finite.")
        if model not in self.polynomials:
            raise ValueError("Temperature inversion is implemented for fitted polynomial pairs.")
        result = {
            "Q1_W": float(target[0]), "Q2_W": float(target[1]), "frequency_Hz": self.frequency,
            "model": model, "converged": False, "in_calibration_domain": False,
            "multiple_solutions_found": False, "solutions": [], "best_attempt": None,
            "starts_tried": 0, "T1_K": None, "T2_K": None, "residual_W": None,
            "jacobian_condition": None, "jacobian_scaled_condition": None, "warnings": [],
        }
        if (target < self.load_limits[:, 0]).any() or (target > self.load_limits[:, 1]).any():
            return result | {"status": "outside_load_range"}
        surrogate = self.polynomials[model]
        lower, upper = np.array(self.domain.boundary.bounds).reshape(2, 2)
        span_t = upper - lower
        span_q = np.ptp(self.load_limits, axis=1)
        gx, gy = np.meshgrid(*(np.linspace(a, b, 7) for a, b in zip(lower, upper)))
        grid = np.column_stack([gx.ravel(), gy.ravel()])
        starts = np.vstack((self.node_temperatures, grid[self.domain.contains(grid)]))
        tolerance = self.domain.tolerance_K
        residual_limit_W = 1e-6

        def residual(temperature: Array) -> Array:
            return (surrogate.predict(temperature)[0] - target) / span_q

        def jac(temperature: Array) -> Array:
            return surrogate.jacobian(temperature)[0] / span_q[:, None]

        def candidate(temperature: Array, optimizer_success: bool) -> dict:
            j = surrogate.jacobian(temperature)[0]
            condition = np.linalg.cond(j)
            scaled_condition = np.linalg.cond(j * span_t / span_q[:, None])
            return {
                "T1_K": float(temperature[0]), "T2_K": float(temperature[1]),
                "residual_W": (residual(temperature) * span_q).tolist(),
                "optimizer_success": bool(optimizer_success),
                "in_calibration_domain": bool(self.domain.contains(temperature)[0]),
                "jacobian_condition": float(condition) if np.isfinite(condition) else None,
                "jacobian_scaled_condition": float(scaled_condition) if np.isfinite(scaled_condition) else None,
                "ill_conditioned": bool(scaled_condition >= 100 or not np.isfinite(scaled_condition)),
            }

        roots = []
        best = np.inf
        for start in starts:
            outcome = least_squares(
                residual, start, jac=jac, bounds=(lower - tolerance, upper + tolerance),
                x_scale=span_t, ftol=1e-13, xtol=1e-13, gtol=1e-14, max_nfev=200,
            )
            error = np.max(np.abs(outcome.fun * span_q))
            if error < best:
                best = error
                result["best_attempt"] = candidate(outcome.x, outcome.success)
            if (outcome.success and error <= residual_limit_W and self.domain.contains(outcome.x)[0]
                    and all(np.linalg.norm(outcome.x - root) > 1e-4 for root in roots)):
                roots.append(outcome.x)
        result["starts_tried"] = len(starts)
        solutions = [candidate(xy, True) for xy in sorted(roots, key=lambda root: tuple(root))]
        result["solutions"] = solutions
        if not solutions:
            return result | {"status": "no_in_domain_root_found",
                             "warnings": ["Multistart search found no admissible root."]}
        picked = solutions[0]
        if len(solutions) > 1:
            result["warnings"].append("Multiple in-domain solutions found. Inspect all candidates.")
        if any(solution["ill_conditioned"] for solution in solutions):
            result["warnings"].append("At least one root has a scaled Jacobian condition number ≥ 100.")
        return result | {
            "status": "ok", "converged": True, "in_calibration_domain": True,
            "multiple_solutions_found": len(solutions) > 1,
            **{key: picked[key] if len(solutions) == 1 else None for key in
               ("T1_K", "T2_K", "residual_W", "jacobian_condition", "jacobian_scaled_condition")},
        }


@lru_cache(maxsize=2)
def _default_map(frequency: int) -> CapacityMap:
    return CapacityMap(frequency)


def predict_load(T1: float, T2: float, frequency: int, *, model: str = "poly2") -> dict:
    return _default_map(frequency).predict_load(T1, T2, model)


def predict_temperature(Q1: float, Q2: float, frequency: int, *, model: str = "poly2") -> dict:
    return _default_map(frequency).predict_temperature(Q1, Q2, model)
