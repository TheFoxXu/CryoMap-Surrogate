import json
from pathlib import Path
import re

import pandas as pd
import pytest

from cryocooler.models import Polynomial

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "cryocoolers/RDK-408S"


def test_408s_module_uses_the_published_stage_models():
    html = (MODULE / "outputs/figures/loadmap.html").read_text(encoding="utf-8")
    embedded = re.search(r'<script id="loadmap-data" type="application/json">(.*?)</script>', html, re.S)
    charts = json.loads(embedded[1])["charts"]
    examples = json.loads((MODULE / "outputs/metrics/solver_examples.json").read_text())
    summary = pd.read_csv(MODULE / "outputs/metrics/holdout_summary.csv")
    for frequency, chart in charts.items():
        record = json.loads((MODULE / "outputs/models" / f"capacity_map_{frequency}hz.json").read_text())
        assert record["selected_method_by_stage"] == ["poly3", "poly2"]
        sampled = summary.query("frequency_Hz == @hz and split == 'interior' and selected_for_module",
                                local_dict={"hz": int(frequency)}).sort_values("stage")
        assert sampled.model.tolist() == record["selected_method_by_stage"]
        forward = examples[frequency]["forward"]
        for stage, parameters in enumerate(record["parameters_by_stage"], start=1):
            assert {key: value for key, value in parameters.items() if key != "type"} == chart["models"][str(stage)]
            model = Polynomial.from_dict(parameters)
            assert forward[f"Q{stage}_W"] == pytest.approx(
                model.predict([forward["T1_K"], forward["T2_K"]])[0])
        assert forward["interior_contour_cv_rmse_W"] == pytest.approx(sampled.RMSE_W.tolist())
        roundtrip = examples[frequency]["roundtrip"]
        assert [roundtrip["T1_K"], roundtrip["T2_K"]] == pytest.approx([forward["T1_K"], forward["T2_K"]])
