"""Vectorized steady-state surrogate interface, fitted models and temperature domains."""
from dataclasses import dataclass
from math import comb
from typing import Protocol

import numpy as np
from scipy.interpolate import CloughTocher2DInterpolator, LinearNDInterpolator, RBFInterpolator
from scipy.spatial import Delaunay
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
import shapely
from shapely.geometry import Polygon

from .digitize import Array

INTERPOLATORS = ("linear_nd", "clough_tocher", "rbf")


class Surrogate(Protocol):
    """Functions accept (n, 2) arrays in kelvin and return values in watts."""

    def predict(self, temperatures: Array) -> Array: ...
    def jacobian(self, temperatures: Array) -> Array: ...


@dataclass
class Polynomial:
    powers: Array
    coefficients: Array
    center: Array
    scale: Array
    rank: int
    condition: float

    def predict(self, temperatures: Array) -> Array:
        z = (np.atleast_2d(temperatures) - self.center) / self.scale
        return np.prod(z[:, None] ** self.powers[None, :], axis=-1) @ self.coefficients

    def jacobian(self, temperatures: Array) -> Array:
        z = (np.atleast_2d(temperatures) - self.center) / self.scale
        gradient = []
        for axis in range(z.shape[1]):
            derivatives = self.powers[:, axis]
            powers = self.powers.copy()
            powers[:, axis] = np.maximum(derivatives - 1, 0)
            monomials = np.prod(z[:, None] ** powers[None, :], axis=-1)
            gradient.append(monomials @ (derivatives * self.coefficients) / self.scale[axis])
        return np.column_stack(gradient)

    def physical_coefficients(self) -> Array:
        """Expand the standardized polynomial into kelvin monomials."""
        terms = {tuple(power): 0.0 for power in self.powers}
        for (i, j), beta in zip(self.powers, self.coefficients):
            for m in range(i + 1):
                for n in range(j + 1):
                    terms[m, n] += (beta * comb(i, m) * comb(j, n)
                                    * (-self.center[0])**(i-m) * (-self.center[1])**(j-n)
                                    / self.scale[0]**i / self.scale[1]**j)
        return np.array([terms[tuple(power)] for power in self.powers])

    def serialize(self) -> dict:
        return {name: getattr(self, name).tolist() for name in
                ("powers", "coefficients", "center", "scale")} | {
                    "rank": self.rank, "condition": self.condition,
                    "physical_coefficients": self.physical_coefficients().tolist(),
                }

    @classmethod
    def from_dict(cls, value: dict):
        return cls(*(np.asarray(value[name]) for name in
                     ("powers", "coefficients", "center", "scale")),
                   value["rank"], value["condition"])


class UnidentifiablePolynomial(ValueError):
    """The standardized polynomial design lacks full numerical column rank."""

    def __init__(self, rank: int, terms: int, condition: float):
        self.rank, self.terms, self.condition = rank, terms, condition
        super().__init__(f"Design rank {rank}/{terms}, condition={condition:g}")


def fit_polynomial(temperatures: Array, load: Array, degree: int, *,
                   sample_weight: Array | None = None) -> Polynomial:
    """Fit a polynomial by least squares with optional nonnegative weights per row."""
    scaler = StandardScaler().fit(temperatures)
    features = PolynomialFeatures(degree=degree)
    design = features.fit_transform(scaler.transform(temperatures))
    weighted_design = design
    if sample_weight is not None:
        weights = np.asarray(sample_weight)
        if weights.shape != (len(design),) or not np.isfinite(weights).all() or (weights < 0).any():
            raise ValueError("Sample weights must be finite, nonnegative and match the training rows.")
        weighted_design = design * np.sqrt(weights)[:, None]
    singular = np.linalg.svd(weighted_design, compute_uv=False)
    rank = int(np.sum(singular > singular[0] * max(design.shape) * np.finfo(float).eps))
    condition = float(singular[0] / singular[-1]) if rank == design.shape[1] else np.inf
    if rank < design.shape[1]:
        raise UnidentifiablePolynomial(rank, design.shape[1], condition)
    regressor = LinearRegression(fit_intercept=False).fit(design, load, sample_weight=sample_weight)
    return Polynomial(features.powers_, regressor.coef_, scaler.mean_, scaler.scale_, rank, condition)


@dataclass
class PolynomialPair:
    first: Polynomial
    second: Polynomial

    def predict(self, temperatures: Array) -> Array:
        return np.column_stack([self.first.predict(temperatures), self.second.predict(temperatures)])

    def jacobian(self, temperatures: Array) -> Array:
        return np.stack([self.first.jacobian(temperatures),
                         self.second.jacobian(temperatures)], axis=1)


@dataclass
class ScatteredInterpolator:
    name: str
    origin: Array
    span: Array
    hull: Delaunay
    function: object
    affine: Array | None
    reference: Array

    def contains(self, temperatures: Array) -> Array:
        z = (np.atleast_2d(temperatures) - self.origin) / self.span
        return self.hull.find_simplex(z, tol=1e-10) >= 0

    def predict(self, temperatures: Array) -> Array:
        z = (np.atleast_2d(temperatures) - self.origin) / self.span
        predictions = self.function(z)
        predictions[self.hull.find_simplex(z, tol=1e-10) < 0] = np.nan
        return predictions

    def jacobian(self, temperatures: Array) -> Array:
        points = np.atleast_2d(temperatures)
        if self.affine is not None:
            idx = self.hull.find_simplex((points - self.origin) / self.span, tol=1e-10)
            out = self.affine[idx].copy()
            out[idx < 0] = np.nan
            return out
        base = self.predict(points)
        gradients = []
        for axis, step in enumerate(self.span * 1e-5):
            delta = np.eye(2)[axis] * step
            before, after = self.predict(points - delta), self.predict(points + delta)
            gradients.append(np.where(
                np.isfinite(before) & np.isfinite(after), (after - before) / (2 * step),
                np.where(np.isfinite(after), (after - base) / step, (base - before) / step),
            ))
        return np.stack(gradients, axis=-1)


def fit_interpolator(name: str, temperatures: Array, loads: Array) -> ScatteredInterpolator:
    origin = temperatures.min(axis=0)
    span = np.ptp(temperatures, axis=0)
    z = (temperatures - origin) / span
    hull = Delaunay(z)
    affine = None
    if name == "linear_nd":
        function = LinearNDInterpolator(hull, loads)
        vertices = hull.simplices
        delta_load = loads[vertices[:, :2]] - loads[vertices[:, 2:]]
        affine = (delta_load.transpose(0, 2, 1) @ hull.transform[:, :2]) / span
    elif name == "clough_tocher":
        function = CloughTocher2DInterpolator(hull, loads)
    elif name == "rbf":
        function = RBFInterpolator(z, loads, kernel="thin_plate_spline")
    else:
        raise ValueError(f"Unknown interpolator {name!r}")
    return ScatteredInterpolator(name, origin, span, hull, function, affine, temperatures)


@dataclass
class Domain:
    boundary: Polygon
    tolerance_K: float = 0.001

    def contains(self, temperatures: Array, *, tolerance: bool = True) -> Array:
        points = shapely.points(np.atleast_2d(temperatures))
        if tolerance:
            return shapely.dwithin(self.boundary, points, self.tolerance_K)
        return shapely.covers(self.boundary, points)

    def grid(self, count: int) -> tuple[Array, Array, Array]:
        x0, y0, x1, y1 = self.boundary.bounds
        xx, yy = np.meshgrid(np.linspace(x0, x1, count), np.linspace(y0, y1, count))
        points = np.column_stack((xx.ravel(), yy.ravel()))
        return xx, yy, self.contains(points, tolerance=False).reshape(xx.shape)
