import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile

import numpy as np
import pytest

from cryocooler import LowTemperatureLimits, OperatingMap, predict_operating_load


ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "outputs/figures"
PREVIEW = FIGURES / "low_temperature"
DUAL = ("RDK-408S", "RDE-418D4")
FREQUENCIES = (50, 60)
NEIGHBOR_POWERS = {
    ("RDE-418D4", 50): [(0, 0.814984369), (11.511244486, 0), (0, 0)],
    ("RDE-418D4", 60): [(0, 0.1853712924), (12.2331732033, 0), (0, 0)],
    ("RDK-408S", 60): [(0, 1.1091256863), (20.1453933191, 0), (0, 0)],
}
CASES = {
    ("RDK-408S", 50): [(25, 14.3), (49, 6.5), (22, 7)],
    ("RDK-408S", 60): [(22, 8), (30, 6.5), (20.5, 6.5)],
    ("RDE-418D4", 50): [(28.682, 3.2), (35, 1.6), (28.682, 2.0)],
    ("RDE-418D4", 60): [(29, 2.5), (35, 1.6), (29.5, 1.6)],
}


def payload(path, tag="map-data"):
    html = path.read_text(encoding="utf-8")
    return json.loads(re.search(rf'<script id="{tag}" type="application/json">(.*?)</script>', html, re.S)[1])


@pytest.mark.parametrize("machine,hz", CASES)
def test_regions_and_rejection(machine, hz):
    m = OperatingMap(machine, hz)
    for region, xy, expected in zip("ABC", CASES[machine, hz],
                                    [[True, False], [False, True], [True, True]], strict=True):
        result = m.predict_load(*xy)
        assert result["status"] == "extrapolated"
        assert result["region"] == region
        assert result["extrapolated"] and result["clipped"] == expected
        if (machine, hz) in NEIGHBOR_POWERS:
            powers = NEIGHBOR_POWERS[machine, hz]["ABC".index(region)]
            assert [result["Q1_W"], result["Q2_W"]] == pytest.approx(powers, abs=1e-8)
        else:
            for i, clipped in enumerate(expected, 1):
                q = result[f"Q{i}_W"]
                assert q == 0 if clipped else q == pytest.approx(max(0, result[f"Q{i}_raw_W"]))
    if machine == "RDE-418D4":
        assert result["Q1_raw_W"] < 0 and result["Q2_raw_W"] < 0
        assert result["warnings"] == []
    (xlo, ylo), (xhi, yhi) = np.asarray(m.domain.boundary.bounds).reshape(2, 2)
    warm_corner = max((p for q, line in m.curves[0] if q == 0 for p in line.coords), key=lambda p: p[1])
    high_load_corner = max((p for q, line in m.curves[1] if q == 0 for p in line.coords), key=lambda p: p[0])
    for xy in [(xlo - 8, ylo), (xlo + 10, yhi + 0.5), (xhi + 1, yhi),
               (warm_corner[0] - 0.2, warm_corner[1] + 0.6),
               (high_load_corner[0] + 1.5, high_load_corner[1] - 0.1)]:
        rejected = m.predict_load(*xy)
        assert rejected["status"] == "outside_calibration_domain", xy
        assert rejected["Q1_raw_W"] is rejected["Q1_W"] is None
        assert not rejected["extrapolated"]


@pytest.mark.parametrize("machine,hz", [case for case in CASES if case not in NEIGHBOR_POWERS])
def test_zero_lines_and_continuity(machine, hz):
    m = OperatingMap(machine, hz)
    zero_edges = m.cold_side.cold
    intersection = zero_edges[0][1]
    result = m.predict_load(*intersection)
    assert result["status"] == "ok"
    assert result["sources"] == ["manufacturer_curve"] * 2
    assert [result["Q1_W"], result["Q2_W"]] == [0, 0]
    for i, edge in enumerate(zero_edges):
        for fraction in (0.2, 0.45, 0.7):
            xy = edge[1] + (edge[-2] - edge[1]) * fraction
            j = 1 - i
            xy[i] = np.interp(xy[j], edge[:, j], edge[:, i])
            at = m.predict_load(*xy)
            assert at["status"] == "ok" and at[f"Q{i + 1}_W"] == 0
            # Locate the legacy tolerance edge along the same outward transect.
            inside, outside = 0.0, 0.01
            direction = np.eye(2)[i]
            for _ in range(22):
                mid = (inside + outside) / 2
                if m.predict_load(*(xy - mid * direction))["status"] == "ok":
                    inside = mid
                else:
                    outside = mid
            before = m.predict_load(*(xy - (inside - 1e-5) * direction))
            after = m.predict_load(*(xy - (outside + 1e-5) * direction))
            assert after["region"] == "AB"[i]
            for stage in (1, 2):
                assert after[f"Q{stage}_W"] == pytest.approx(before[f"Q{stage}_W"], abs=0.002)

        # The cold-end extension splits C from the region retaining this stage.
        on_extension = edge[1] + 0.35 * (edge[0] - edge[1])
        delta = np.eye(2)[i] * 1e-5
        warm = m.predict_load(*(on_extension + delta))
        cold = m.predict_load(*(on_extension - delta))
        assert [warm["region"], cold["region"]] == ["BA"[i], "C"]
        assert warm[f"Q{i + 1}_W"] == pytest.approx(cold[f"Q{i + 1}_W"], abs=0.002)
    near_corner = m.predict_load(*(intersection - [0.002, 0.002]))
    assert near_corner["region"] == "C"
    assert [near_corner["Q1_W"], near_corner["Q2_W"]] == [0, 0]


@pytest.mark.parametrize("machine,limits,above", [
    ("RDE-418D4", [20, 2], [(34, 14.6), (48, 1.6)]),
    ("RDK-408S", [40, 4], [(24, 15.8), (44, 6.4)]),
])
def test_60hz_neighbor_interpolation(machine, limits, above):
    m = OperatingMap(machine, 60)
    assert [band.load_W for band in m.neighbor_bands] == limits
    for i, band in enumerate(m.neighbor_bands):
        j = 1 - i
        xy = list(CASES[machine, 60][j])
        zero = xy[i] - m.cold_side.margins(xy, m.cold_side.cold)[i]
        upper = np.interp(xy[j], band.line[:, j], band.line[:, i])
        for fraction in np.linspace(0, 1, 21):
            xy[i] = zero + fraction * (upper - zero)
            result = m.predict_load(*xy)
            assert result["extrapolated"]
            assert result[f"Q{i+1}_W"] == pytest.approx(fraction * limits[i], abs=1e-8)
        rejected = m.predict_load(*above[j])
        assert rejected[f"Q{i+1}_W"] is None
        assert f"Q{i+1}_above_neighbor_band" in rejected["warnings"]
    if machine == "RDE-418D4":
        result = m.predict_load(29, 2.5)
        assert result["Q2_raw_W"] < 0 < result["Q2_W"]
        assert result["sources"] == ["zeroed", "neighbor_estimate"]
        assert "Q2_boundary_model_conflict" in result["warnings"]
        assert m.predict_load(27, 3.1)["Q2_W"] == pytest.approx(0.7950737813)


def test_neighbor_band_limits_and_continuity():
    m = OperatingMap("RDE-418D4", 50)
    point = [28.682, 3.2]
    neighbor = m.neighbor_bands[1]
    lower = point[1] - m.cold_side.margins(point, m.cold_side.cold)[1]
    upper = np.interp(point[0], neighbor.line[:, 0], neighbor.line[:, 1])
    assert [lower, upper] == pytest.approx([2.19680588, 4.41249183], abs=1e-8)
    outputs = [m.predict_load(point[0], t)["Q2_W"] for t in np.linspace(lower, upper, 21)]
    assert outputs == pytest.approx(np.linspace(0, 1.8, 21), abs=1e-8)
    for t in (lower - 1e-5, lower + 1e-5):
        assert m.predict_load(point[0], t)["Q2_W"] == pytest.approx(0, abs=1e-5)
    query = m.predict_load(*point)
    assert query["Q2_raw_W"] == pytest.approx(0.52344769)
    assert query["sources"] == ["zeroed", "neighbor_estimate"]
    assert query["warnings"] == []

    above = m.predict_load(point[0], upper + 0.01)
    assert above["Q1_W"] == 0 and above["Q2_W"] is None
    assert "Q2_above_neighbor_band" in above["warnings"]
    assert m.predict_load(27, 3.1)["Q2_W"] == pytest.approx(0.7296851639)
    assert m.predict_load(32.57490360518766, 2.212742720094127)["sources"] == ["manufacturer_curve"] * 2


@pytest.mark.parametrize("hz", FREQUENCIES)
def test_single_stage(hz):
    m = OperatingMap("RDK-400B", hz)
    lo, hi = m.temperature_limits
    assert m.predict_load(lo)["Q1_W"] == 0
    assert m.predict_load(lo + 1e-5)["Q1_W"] == pytest.approx(0, abs=1e-3)
    zero = m.predict_load(lo - 1e-5)
    assert zero["status"] == "low_temperature_zero" and zero["clipped"] == [True]
    assert zero["Q1_W"] == 0 and zero["Q1_raw_W"] is zero["Q2_W"] is zero["region"] is None
    assert not zero["extrapolated"]
    for value in (0, hi + 0.01, lo - 6.01):
        assert m.predict_load(value)["status"] == "outside_calibration_domain"


@pytest.mark.parametrize("hz, count, gap", [(50, 115, 73.5), (60, 116, 20.2)])
def test_single_pdf_segments(hz, count, gap):
    from cryocooler.operating import read_single_curve

    m = OperatingMap("RDK-400B", hz)
    segments = m.single_panel["raw_segments"]
    assert len(segments) == count
    for (t0, q0), (t1, q1) in segments:
        t = (t0 + t1) / 2
        result = m.predict_load(t)
        if t0 == t1:
            ends = [q for a, b in segments if a[0] == b[0] == t for _, q in (a, b)]
            assert result["sources"] == ["segment_midpoint"]
            assert result["Q1_W"] == pytest.approx((min(ends) + max(ends)) / 2)
        else:
            assert result["sources"] == ["manufacturer_curve"]
            assert result["Q1_W"] == pytest.approx((q0 + q1) / 2)
        recovered, _ = read_single_curve(m.single_panel, (q0 + q1) / 2, inverse=True)
        assert recovered == pytest.approx(t)
    assert m.predict_load(gap)["sources"] == ["segment_gap"]
    assert m.predict_load(m.temperature_limits[1])["Q1_W"] == m.single_panel["load_limits_W"][1]
    if hz == 60:
        capped = m.predict_load(105.6)
        assert capped["Q1_raw_W"] > capped["Q1_W"] == 220 and capped["clipped"] == [True]


def test_configurable_reach():
    assert predict_operating_load("RDK-408S", 50, 25, 14.3)["region"] == "A"
    limits = LowTemperatureLimits(max_T1_offset_K=0.1, max_T2_offset_K=0.1)
    result = predict_operating_load("RDK-408S", 50, 25, 14.3, limits=limits)
    assert result["status"] == "outside_calibration_domain"
    with pytest.raises(ValueError):
        LowTemperatureLimits(max_T1_offset_K=float("inf"))


def test_legacy_negative_edge_remains_visible_and_is_warned():
    result = predict_operating_load("RDK-408S", 50, 24.626, 7.857)
    assert result["region"] == "A"
    assert result["Q2_raw_W"] < 0 and result["Q2_W"] == 0
    assert result["warnings"] == ["Q1_boundary_model_conflict", "Q2_boundary_model_conflict",
                                  "Q2_negative_legacy_edge"]


@pytest.fixture(scope="module")
def check_javascript():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for browser calculation parity.")
    checker = r"""
const fs = require("node:fs");
const vm = require("node:vm");
const {calculateOperatingLoad} = require("./new_maps/operating_load.js");
const {path, jobs} = JSON.parse(fs.readFileSync(0, "utf8"));
const html = fs.readFileSync(path, "utf8");
const section = html.match(/<script id="map-data" type="application\/json">(.*?)<\/script>/s)[1];
const data = JSON.parse(section);
const source = html.match(/<script>\s*(\/\* Loadmap forward calculations\.[\s\S]*?)<\/script>/)[1];
const emitted = vm.runInNewContext(source + "\ncalculateOperatingLoad");
const answers = jobs.map(({machine, hz, point, unit, method}) => {
  const panel = unit ? data.machines[data.fleet[unit - 1]].panels[hz] : data.panels[hz];
  if (unit && machine !== data.fleet[unit - 1]) throw Error("incorrect fleet order");
  const result = emitted(point, panel, machine, hz, method);
  if (JSON.stringify(result) !== JSON.stringify(calculateOperatingLoad(point, panel, machine, hz, method))) {
    throw Error("the generated HTML uses a stale JavaScript calculator");
  }
  return result;
});
console.log(JSON.stringify(answers));
"""

    def run(path, jobs):
        batch = json.dumps({"path": str(path), "jobs": jobs})
        return json.loads(subprocess.run([node, "-e", checker], input=batch, text=True,
                                         capture_output=True, check=True, cwd=ROOT).stdout)
    return run


def assert_equivalent(actual, expected):
    for key in expected:
        if key in {"Q1_W", "Q2_W", "Q1_raw_W", "Q2_raw_W"} and expected[key] is not None:
            assert actual[key] == pytest.approx(expected[key], abs=1e-9, rel=0)
        else:
            assert actual[key] == expected[key], key


@pytest.mark.parametrize("machine", (*DUAL, "RDK-400B"))
def test_python_javascript_and_published_loads(machine, check_javascript):
    path = PREVIEW / f"{machine}.html"
    panels = payload(path)["panels"]
    jobs, expectations = [], []
    for hz in FREQUENCIES:
        m = OperatingMap(machine, hz)
        panel = panels[str(hz)]
        if m.stages == 1:
            points = [[t] for t in [0, 18, 20.2, 30, 73.5, 105.6, *np.linspace(*m.temperature_limits, 60), 120]]
            for a, b in panel["raw_segments"]:
                points.extend([[a[0]], [b[0]], [(a[0] + b[0]) / 2]])
        else:
            lo, hi = np.asarray(m.domain.boundary.bounds).reshape(2, 2)
            xx, yy = np.meshgrid(*[np.linspace(a, b, 17) for a, b in zip(lo - [7, 2], hi + [2, 2])])
            points = np.column_stack((xx.ravel(), yy.ravel())).tolist()
            points.extend(CASES[machine, hz])
            if (machine, hz) in NEIGHBOR_POWERS:
                points.extend([(28.682, 4.5), (27, 3.1)])
            points.extend(panel["outline_K"][::7])
            points.extend(p for curve in panel["source_curves"] for p in curve["xy"][::17])
            for i, line in enumerate(m.cold_side.cold):
                step = np.eye(2)[i] * 0.02
                points.extend((line[2:-1:5] - step).tolist())
        jobs.extend({"machine": machine, "hz": hz, "point": list(xy)} for xy in points)
        expectations.extend(m.predict_load(*xy) for xy in points)
    for actual, expected in zip(check_javascript(path, jobs), expectations, strict=True):
        assert_equivalent(actual, expected)
    if machine != "RDK-400B":
        verify_legacy(machine, jobs, expectations)


def verify_legacy(machine, jobs, expectations):
    # Execute the original browser calculations against the original frozen payload.
    original = (FIGURES / "18_cubic_stage1_loadmap_interactive.html" if machine == "RDK-408S"
                else ROOT / "new_maps" / machine / "loadmap.html")
    node = shutil.which("node")
    checker = r"""
const fs = require("node:fs");
const vm = require("node:vm");
const {path, jobs, original408} = JSON.parse(fs.readFileSync(0, "utf8"));
const text = fs.readFileSync(path, "utf8");
const tag = original408 ? "loadmap-data" : "map-data";
const data = JSON.parse(text.split('<script id="' + tag + '" type="application/json">')[1].split('</script>')[0]);
const source = original408
  ? text.slice(text.indexOf("function segmentDistanceSquared"), text.indexOf("function fillCoefficients"))
  : fs.readFileSync("tests/fixtures/legacy_loadmap.js", "utf8");
const evaluate = original408 ? `(point, hz) => {
  const panel = data.charts[hz];
  if (!contains(point, panel.outline_K, data.tolerance_K)) return null;
  return [1, 2].map(stage => contourLoad(point, panel.contours, stage, data.tolerance_K) ??
    predict(point, panel.models[stage]));
}` : "(point, hz) => evaluate(point, data.panels[hz], data.stages === 1).loads ?? null";
const run = vm.runInNewContext(source + "\n" + evaluate,
  {data, degreeNames: ["", "一次", "二次", "三次"], report: x => x});
console.log(JSON.stringify(jobs.map(({point, hz}) => run(point, hz))));
"""
    batch = json.dumps({"path": str(original), "jobs": jobs, "original408": machine == "RDK-408S"})
    old = json.loads(subprocess.run([node, "-e", checker], input=batch, text=True, capture_output=True,
                                    check=True, cwd=ROOT).stdout)
    for job, previous, new in zip(jobs, old, expectations, strict=True):
        assert (previous is not None) == new["in_calibration_domain"], job
        if previous is not None:
            assert [new[f"Q{i}_W"] for i in range(1, len(previous) + 1)] == pytest.approx(previous, abs=1e-9, rel=0), job


@pytest.mark.parametrize("hz", FREQUENCIES)
def test_fleet_frequency_matches_individual_maps(hz, check_javascript):
    path = PREVIEW / "combined_loadmap_50hz.html"
    fleet = payload(path)
    for name, machine in fleet["machines"].items():
        assert machine["panels"][str(hz)] == payload(PREVIEW / f"{name}.html")["panels"][str(hz)]
    points = [[40, 4.2], [30], [28.682, 3.2], [55, 12], [60, 10]]
    jobs = [{"unit": i, "machine": name, "hz": hz, "point": point}
            for i, (name, point) in enumerate(zip(fleet["fleet"], points, strict=True), 1)]
    for job, result in zip(jobs, check_javascript(path, jobs), strict=True):
        assert_equivalent(result, predict_operating_load(job["machine"], hz, *job["point"]))


@pytest.mark.parametrize("machine,hz,inside,outside,expected", [
    ("RDE-418D4", 50, [65, 12], [28.682, 3.2], 0.814984369),
    ("RDE-418D4", 60, [65, 12], [29, 2.5], 0.185371292),
    ("RDK-408S", 50, [55, 12], [22, 8], 0.546413952),
    ("RDK-408S", 60, [55, 12], [22, 8], 1.109125686),
])
def test_viewer_methods(machine, hz, inside, outside, expected, check_javascript):
    jobs = [dict(machine=machine, hz=hz, point=point, method=method)
            for point in (inside, outside) for method in ("interpolate", "fit")]
    chart, fit, cold, cold_fit = check_javascript(PREVIEW / f"{machine}.html", jobs)
    assert chart["sources"] == ["chart_interpolation"] * 2
    assert fit["sources"] == ["in_domain_fit"] * 2
    assert cold["Q1_W"] == 0 and cold["Q2_W"] == pytest.approx(expected)
    for result, point in [(chart, inside), (cold, outside)]:
        for i, span in enumerate(result["spans"]):
            if span is None:
                assert result["sources"][i] == "zeroed"
                continue
            low, high = span["low"], span["high"]
            ratio = (point[i] - low["t"]) / (high["t"] - low["t"])
            assert 0 < ratio < 1 and span["fraction"] == pytest.approx(ratio)
            assert result[f"Q{i+1}_W"] == pytest.approx(low["q"] + ratio * (high["q"] - low["q"]))
    assert cold_fit["Q1_W"] == 0
    assert cold_fit["Q2_W"] == max(0, cold_fit["Q2_raw_W"])
    assert ("Q2_negative_fit" in cold_fit["warnings"]) == (cold_fit["Q2_raw_W"] < 0)


@pytest.mark.parametrize("machine,hz,point,expected", [
    ("RDE-418D4", 60, [27.801, 3.136], 0.8316559306),
    ("RDE-418D4", 50, [27, 3.1], 0.7296851639),
    ("RDK-408S", 60, [18.6, 8], 0.9338882951),
    ("RDK-408S", 50, [19.3, 8], 0.6238209109),
])
def test_neighbor_extension_uses_joint_envelope(machine, hz, point, expected, check_javascript):
    # Inside A, but more than 6 K from the first positive Q2 contour.
    jobs = [dict(machine=machine, hz=hz, point=xy, method="interpolate")
            for xy in (point, [point[0] - 2, point[1]])]
    result, outside = check_javascript(PREVIEW / f"{machine}.html", jobs)
    assert result["region"] == "A" and result["Q1_W"] == 0
    assert result["Q2_W"] == pytest.approx(expected)
    assert result["sources"] == ["zeroed", "neighbor_estimate"]
    assert outside["status"] == "outside_calibration_domain"
    if (machine, hz) in NEIGHBOR_POWERS:
        assert_equivalent(result, predict_operating_load(machine, hz, *point))


@pytest.mark.parametrize("hz,x", [(50, 110), (60, 94)])
def test_418d4_warns_only_for_fitted_reversed_slope(hz, x, check_javascript):
    point = [x, 20]
    jobs = [dict(machine="RDE-418D4", hz=hz, point=point, method=method)
            for method in ("fit", "interpolate")]
    fitted, interpolated = check_javascript(PREVIEW / "RDE-418D4.html", jobs)
    m = OperatingMap("RDE-418D4", hz)
    assert_equivalent(fitted, m.predict_load(*point))
    assert m.models[0].predict([x + 0.01, 20])[0] < fitted["Q1_W"]
    assert "Q1_negative_slope" in fitted["warnings"]
    assert "Q1_negative_slope" not in interpolated["warnings"]


def test_viewer_interpolation_requires_bracketing_lines(check_javascript):
    jobs = [dict(machine="RDK-408S", hz=50, point=[25, 8], method="interpolate"),
            dict(machine="RDK-408S", hz=50, point=[25, 14.3], method="interpolate")]
    inside, outside = check_javascript(PREVIEW / "RDK-408S.html", jobs)
    assert inside["Q2_W"] is None and "Q2_missing_contours" in inside["warnings"]
    assert outside["Q2_W"] is None and "Q2_above_neighbor_band" in outside["warnings"]


def test_single_viewer_has_only_pdf_curve_data():
    for path in (PREVIEW / "RDK-400B.html", ROOT / "new_maps/RDK-400B/loadmap.html",
                 ROOT / "cryocoolers/RDK-400B/outputs/figures/loadmap.html"):
        for hz, panel in payload(path)["panels"].items():
            assert len(panel["raw_segments"]) == {"50": 115, "60": 116}[hz]
            assert len(panel["digitized_markers"]) == 8
            assert "fit_curve" not in panel and "local_cubic_coefficients" not in panel


def test_mixed_frequency_fleet(check_javascript):
    path = PREVIEW / "combined_loadmap_50hz.html"
    cases = [(60, [29, 2.5]), (60, [30]), (50, [28.682, 3.2]), (50, [55, 12]), (60, [22, 8])]
    jobs = [{"machine": name, "unit": i, "hz": hz, "point": point}
            for i, (name, (hz, point)) in enumerate(zip(payload(path)["fleet"], cases, strict=True), 1)]
    for job, result in zip(jobs, check_javascript(path, jobs), strict=True):
        assert_equivalent(result, predict_operating_load(job["machine"], job["hz"], *job["point"]))


def test_fleet_and_download(check_javascript):
    path = PREVIEW / "combined_loadmap_50hz.html"
    cases = [("RDE-418D4", [28.682, 3.2]), ("RDK-400B", [18]), ("RDE-418D4", [65, 12]),
             ("RDK-408S", [25, 14.3]), ("RDK-408S", [49, 6.5])]
    jobs = [{"unit": i, "machine": m, "hz": 50, "point": xy}
            for i, (m, xy) in enumerate(cases, 1)]
    direct = check_javascript(path, [{"unit": 2, "machine": "RDK-400B", "hz": 50, "point": [30]}])[0]
    assert direct["Q1_W"] == pytest.approx(49.65831046480648)
    assert direct["sources"] == ["manufacturer_curve"]
    results = check_javascript(path, jobs)
    for actual, (m, xy) in zip(results, cases, strict=True):
        assert_equivalent(actual, predict_operating_load(m, 50, *xy))
    assert [r["status"] for r in results] == ["extrapolated", "low_temperature_zero",
                                              "ok", "extrapolated", "extrapolated"]
    assert results[0]["Q2_W"] == pytest.approx(0.814984369)
    assert (FIGURES / path.name).read_bytes() == path.read_bytes()
    with ZipFile(PREVIEW / "loadmaps.zip") as archive:
        names = [path.name, *[f"{machine}.html" for machine in (*DUAL, "RDK-400B")]]
        assert sorted(archive.namelist()) == sorted(names)
        for name in names:
            assert archive.read(name) == (PREVIEW / name).read_bytes()


def test_fleet_level_totals():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed to check the fleet total calculation.")
    program = """
const fs = require("node:fs");
const {calculateFleetLevelTotals} = require("./new_maps/operating_load.js");
const inputs = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(inputs.map(calculateFleetLevelTotals)));
"""
    complete = {1: [10.125, 100.331], 2: [20], 3: [30, 300.11], 4: [40, 400.1], 5: [50, 500.22]}
    partial = complete | {3: [30, None]}
    no_unit = {key: loads for key, loads in complete.items() if key != 5}
    zeroes = {key: [0, 0] for key in complete}
    payloads = [complete, partial, no_unit, zeroes]
    answers = json.loads(subprocess.run([node, "-e", program], input=json.dumps(payloads), text=True,
                                        check=True, capture_output=True, cwd=ROOT).stdout)
    assert [row["total_W"] for row in answers[0]] == pytest.approx([150.125, 900.32, 400.441])
    assert answers[1][2] == {"total_W": None, "missing": ["3"]}
    assert [row["total_W"] for row in answers[1][:2]] == pytest.approx([150.125, 900.32])
    assert [row["missing"] for row in answers[2]] == [["5"], ["5"], []]
    assert [row["total_W"] for row in answers[3]] == [0, 0, 0]
