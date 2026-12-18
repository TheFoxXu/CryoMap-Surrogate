"""Render standalone CryoMap pages from the same archives as the Python calculator."""
from base64 import b64encode
import csv
import json
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from contourpy import contour_generator
import numpy as np
from plotly.offline import get_plotlyjs
import yaml

from .figures import COLORS
from .models import PolynomialPair
from .module_data import FIT_SAMPLES, MODELS
from .operating import OperatingMap, ROOT

WEB = ROOT / "web"
MODULES = ROOT / "cryocoolers"
FLEET_MODELS = ("RDE-418D4", "RDK-400B", "RDE-418D4", "RDK-408S", "RDK-408S")


def write_layout(machine, panels):
    """Keep only display information that cannot be recovered from the calculation tables."""
    path = MODULES / machine / "outputs/models/viewer_layout.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(panels, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def viewer_template():
    template = (WEB / "loadmap_template.html").read_text(encoding="utf-8")
    template = template.replace("/*__VIEWER_STYLE__*/", (WEB / "loadmap.css").read_text(encoding="utf-8"))
    icon = (ROOT / "docs/images/cryomap.svg").read_bytes()
    template = template.replace("__ICON__", "data:image/svg+xml;base64," + b64encode(icon).decode())
    return template.replace("/*__OPERATING_LOAD_SOURCE__*/", (WEB / "operating_load.js").read_text(encoding="utf-8"))


def model_contours(pair, domain, loads):
    xx, yy, mask = domain.grid(301)
    zz = pair.predict(np.c_[xx.ravel(), yy.ravel()]).reshape(xx.shape + (2,))
    fitted = []
    for stage, levels in enumerate(loads, start=1):
        generator = contour_generator(x=xx, y=yy,
                                      z=np.ma.array(zz[:, :, stage - 1], mask=~mask))
        for level in levels:
            fitted.append({"stage": stage, "load_W": level,
                           "paths": [line.tolist() for line in generator.lines(level)]})
    return fitted


def write_viewer(destination, template, plotly, payload):
    html = template.replace("__MAP_DATA__", json.dumps(payload, separators=(",", ":"), allow_nan=False))
    destination.write_text(html.replace("/*__PLOTLY_SOURCE__*/", plotly), encoding="utf-8")


def viewer_panel(operating, layout):
    if operating.stages == 1:
        source = operating.single_panel
        samples = MODULES / operating.machine / "data" / FIT_SAMPLES
        with samples.open(encoding="utf-8", newline="") as stream:
            markers = [row for row in csv.DictReader(stream) if int(row["frequency_Hz"]) == operating.frequency]
        return {"model": operating.method_name, "raw_segments": source["raw_segments"],
                "domain_K": source["domain_K"], "load_limits_W": source["load_limits_W"],
                "knot_T_K": [float(row["T1_K"]) for row in markers],
                "knot_Q_W": [float(row["load_W"]) for row in markers],
                **layout, "low_temperature": {"offsets_K": [operating.limits.max_T1_offset_K]}}

    labels = {(item["stage"], item["load_W"]): item for item in layout["labels"]}
    curves = []
    for curve in operating.source_curves:
        label = labels[curve["stage"], curve["load_W"]]
        curves.append(curve | label)
    levels = [sorted(c["load_W"] for c in curves if c["stage"] == stage) for stage in (1, 2)]
    intermediate = layout.get("fit_levels_W")
    if intermediate is None:
        intermediate = [[(a + b) / 2 for a, b in zip(loads, loads[1:])] for loads in levels]
    pair = PolynomialPair(*operating.models)
    # The original 408S payload has no model-name field.
    panel = {} if operating.machine == "RDK-408S" else {"model": operating.method_name}
    panel.update(outline_K=list(operating.domain.boundary.exterior.coords), source_curves=curves,
                 fit_curves=model_contours(pair, operating.domain, intermediate),
                 polynomials=[model.serialize() for model in operating.models],
                 geometry_tolerance_K=operating.domain.tolerance_K,
                 contour_tolerance_K=operating.contour_tolerance,
                 load_limits_W=[[loads[0], loads[-1]] for loads in levels],
                 axis_limits=layout["axis_limits"], example_T_K=layout["example_T_K"])
    panel["low_temperature"] = operating.cold_side.serialize()
    bands = operating.interpolation_bands
    key = "neighbor_bands" if operating.neighbor_bands else "interpolation_bands"
    cold = panel["low_temperature"]
    cold[key] = [band.serialize(cold["regions"]) for band in bands]
    points = np.array([p for paths in panel["low_temperature"]["regions"].values()
                       for path in paths for p in path])
    ranges = np.asarray(panel["axis_limits"])
    if len(points):
        ranges = np.column_stack((np.minimum(ranges[:, 0], np.floor(points.min(axis=0))),
                                  np.maximum(ranges[:, 1], np.ceil(points.max(axis=0)))))
    panel["preview_axis_limits"] = ranges.tolist()
    return panel


def build_web(figures=ROOT / "outputs/figures"):
    destination = figures / "low_temperature"
    destination.mkdir(parents=True, exist_ok=True)
    template, plotly = viewer_template(), get_plotlyjs()
    stage_colors = [COLORS[1], COLORS[2]]
    fleet = {}
    names = ["combined_loadmap_50hz.html"]
    for machine in MODELS:
        folder = MODULES / machine
        config = yaml.safe_load((folder / "configs/calibration.yaml").read_text(encoding="utf-8"))
        layout = json.loads((folder / "outputs/models/viewer_layout.json").read_text(encoding="utf-8"))
        panels = {hz: viewer_panel(OperatingMap(machine, hz), layout[str(hz)]) for hz in config["frequency_Hz"]}
        rig = {key: config[key] for key in ("stages", "compressor", "helium_lines_m")}
        fleet[machine] = rig | {"panels": panels}
        names.append(f"{machine}.html")
        write_viewer(destination / names[-1], template, plotly,
                     rig | {"name": machine, "panels": panels, "stage_colors": stage_colors})
    payload = {"machines": fleet, "fleet": FLEET_MODELS, "default_frequency_Hz": 50, "stage_colors": stage_colors}
    write_viewer(destination / names[0], template, plotly, payload)
    copyfile(destination / names[0], figures / names[0])
    with ZipFile(destination / "loadmaps.zip", "w") as archive:
        for name in names:
            archive.writestr(ZipInfo(name), (destination / name).read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    build_web()
