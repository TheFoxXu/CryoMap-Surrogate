from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from cryocooler.digitize import arc_sample, inspect_pdf, intersections, read_charts, sampled
from cryocooler.module_data import RDK408S_PDF

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / RDK408S_PDF


@pytest.fixture(scope="module")
def charts():
    return read_charts(PDF, ROOT / "configs/calibration.yaml", 128)


def test_original_pdf_inventory():
    assert sha256(PDF.read_bytes()).hexdigest() == (
        "aa029891810e3cdc3144216e995be555282f375d0e8500fc26c325dc1f8ee814"
    )
    pages = inspect_pdf(PDF)["pages"]
    assert len(pages) == 1
    assert pages[0]["images"] == 0
    assert len(pages[0]["drawings"]) == 112


@pytest.mark.parametrize("frequency, xmax", [(50, 100), (60, 90)])
def test_calibrated_ticks_and_contour_labels(charts, frequency, xmax):
    chart = charts[frequency]
    x0, y0, x1, y1 = chart.frame
    np.testing.assert_allclose(chart.axes.temperature([[x0, y0], [x1, y1]]),
                               [[20, 22], [xmax, 6]], atol=1e-4)
    assert [c.load for c in chart.contours if c.stage == 1] == [0, 40, 60, 80]
    assert [c.load for c in chart.contours if c.stage == 2] == [0, 4, 8, 20]
    assert chart.outline.is_valid


@pytest.mark.parametrize("frequency", [50, 60])
def test_all_intersections_and_landmark(charts, frequency):
    nodes = intersections(charts[frequency])
    assert len(nodes) == 16
    assert nodes.groupby(["Q1_W", "Q2_W"]).size().eq(1).all()
    assert nodes.frequency_Hz.eq(frequency).all()
    landmark = nodes.query("Q1_W == 60 and Q2_W == 8")[["T1_K", "T2_K"]].iloc[0]
    expect = {50: (62.104, 9.4876), 60: (54.8687, 10.7299)}
    np.testing.assert_allclose(landmark, expect[frequency], atol=0.001)
    if frequency == 60:
        cluster = nodes[nodes.intersection_method == "stroke_cluster"].iloc[0]
        assert (cluster.Q1_W, cluster.Q2_W) == (0, 4)
        assert 0.04 < cluster.gap_pt < 0.05


@pytest.mark.parametrize("count", [10, 20, 50, 100, 200])
def test_along_curve_data_has_only_known_labels(charts, count):
    for stage, rows in sampled(charts[50], count).items():
        assert len(rows) == count * 4
        assert rows.groupby("contour_id").size().eq(count).all()
        assert rows.contour_id.str.startswith(f"Q{stage}_").all()
        assert set(rows.columns) == {
            "T1_K", "T2_K", "load_W", "contour_id", "frequency_Hz", "source_page", "sampling_method",
        }


def test_sampling_respects_normalized_arc_length():
    corners = np.array([[0., 0.], [20., 0.], [20., 1.]])
    points = arc_sample(corners, np.array([20., 1.]), 5)
    np.testing.assert_allclose(points, [[0, 0], [10, 0], [20, 0], [20, .5], [20, 1]])
