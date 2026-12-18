import json
from pathlib import Path
import re
from zipfile import ZipFile

import pandas as pd
import pytest

from cryocooler.models import Polynomial

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("machine", ["RDK-408S", "RDE-418D4"])
def test_module_uses_interior_rmse_minimum(machine):
    module = ROOT / "cryocoolers" / machine
    combined = (ROOT / "01 常用图谱/combined_loadmap_50hz.html").read_text(encoding="utf-8")
    payload = json.loads(re.search(r'<script id="map-data" type="application/json">(.*?)</script>', combined, re.S)[1])
    panels = payload["machines"][machine]["panels"]
    html = (module / "outputs/figures/loadmap.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="(?:loadmap|map)-data" type="application/json">(.*?)</script>', html, re.S)[1])
    examples = json.loads((module / "outputs/metrics/solver_examples.json").read_text())
    summary = pd.read_csv(module / "outputs/metrics/holdout_summary.csv")
    for frequency, panel in panels.items():
        record = json.loads((module / "outputs/models" / f"capacity_map_{frequency}hz.json").read_text())
        candidates = summary.query("frequency_Hz == @hz and split == 'interior' and strategy == 'contours'",
                                   local_dict={"hz": int(frequency)})
        assert (candidates.coverage == 1).all()
        best = candidates.loc[candidates.groupby("stage").RMSE_W.idxmin()]
        assert record["selected_method_by_stage"] == best.model.tolist()
        if machine == "RDK-408S":
            models = data["charts"][frequency]["models"]
            assert panel["polynomials"] == [models["1"], models["2"]]
        else:
            assert panel["polynomials"] == data["panels"][frequency]["polynomials"]
        sampled = summary.query("frequency_Hz == @hz and split == 'interior' and selected_for_module",
                                local_dict={"hz": int(frequency)}).sort_values("stage")
        assert sampled.model.tolist() == record["selected_method_by_stage"]
        forward = examples[frequency]["forward"]
        for stage, parameters in enumerate(record["parameters_by_stage"], start=1):
            assert {key: value for key, value in parameters.items() if key != "type"} == panel["polynomials"][stage - 1]
            model = Polynomial.from_dict(parameters)
            assert forward[f"Q{stage}_W"] == pytest.approx(
                model.predict([forward["T1_K"], forward["T2_K"]])[0])
        assert forward["interior_contour_cv_rmse_W"] == pytest.approx(sampled.RMSE_W.tolist())
        roundtrip = examples[frequency]["roundtrip"]
        assert [roundtrip["T1_K"], roundtrip["T2_K"]] == pytest.approx([forward["T1_K"], forward["T2_K"]])


def test_fit_exports_match_published_models():
    root = ROOT / "cryocoolers"
    scores = pd.read_csv(root / "fit_comparison.csv")
    terms = pd.read_csv(root / "fit_coefficients.csv", converters={"coefficient": float})
    keys = ["machine", "frequency_Hz", "stage"]
    assert len(scores) == 40 and len(terms) == 78
    assert scores.groupby(keys).size().eq(5).all()
    assert set(scores.index[scores.selected_for_module]) == set(scores.groupby(keys).interior_rmse_W.idxmin())
    for machine, hz, stage in scores.loc[scores.selected_for_module, keys].itertuples(index=False):
        module = root / machine
        record = json.loads((module / f"outputs/models/capacity_map_{hz}hz.json").read_text())
        rows = terms.query("machine == @machine and frequency_Hz == @hz and stage == @stage")
        assert set(rows.model) == {record["selected_method_by_stage"][stage - 1]}
        points = pd.read_csv(module / "data/processed/fit_samples.csv")
        xy = points.query("frequency_Hz == @hz and stage == @stage")[["T1_K", "T2_K"]].to_numpy()
        actual = sum(r.coefficient * xy[:, 0] ** r.T1_power * xy[:, 1] ** r.T2_power
                     for r in rows.itertuples())
        expected = Polynomial.from_dict(record["parameters_by_stage"][stage - 1]).predict(xy)
        assert actual == pytest.approx(expected, rel=0, abs=1e-9)


def test_web_build_needs_no_generated_html(tmp_path, monkeypatch):
    from cryocooler.viewer import WEB, build_web

    read_text = Path.read_text

    def source_only(path, *args, **kwargs):
        if path.suffix == ".html":
            assert path.parent == WEB, f"Generated HTML used as input: {path}"
        return read_text(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", source_only)
        build_web(tmp_path)

    name = "combined_loadmap_50hz.html"
    with ZipFile(tmp_path / "loadmaps.zip") as archive:
        assert archive.read(name) == (tmp_path / name).read_bytes()
    html = (tmp_path / name).read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="map-data" type="application/json">(.*?)</script>', html, re.S)[1])
    assert set(data["machines"]) == {"RDK-408S", "RDK-400B", "RDE-418D4"}
    for machine, entry in data["machines"].items():
        assert set(entry["panels"]) == {"50", "60"}
        for hz, panel in entry["panels"].items():
            source = ROOT / "cryocoolers" / machine / "outputs/models" / f"capacity_map_{hz}hz.json"
            params = json.loads(source.read_text())["parameters_by_stage"]
            if entry["stages"] == 1:
                assert panel["raw_segments"] == params[0]["raw_segments"]
            else:
                assert panel["polynomials"] == [{k: v for k, v in p.items() if k != "type"} for p in params]
