"""Build a standalone viewer with manufacturer contours and the off-contour load fits."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from plotly.offline import get_plotlyjs

from cryocooler.digitize import sampled
from cryocooler.figures import COLORS
from download_data import ROOT, SHA256
from plot_loadmap import LoadContour, contour_label, fit_loadmap_models, read_loadmap_inputs


def main() -> None:
    charts, config = read_loadmap_inputs()
    data = {"charts": {}, "colors": COLORS, "source_sha256": SHA256,
            "tolerance_K": config["geometry_tolerance_K"]}
    for frequency, chart in charts.items():
        samples = sampled(chart, config["samples_per_contour"])
        models = fit_loadmap_models(samples, published_hz=frequency)
        limits = {stage: (points.load_W.min(), points.load_W.max()) for stage, points in samples.items()}
        curves = []
        for source, path in sorted(chart.temperature_curves(), key=lambda entry: (entry[0].stage, entry[0].load)):
            contour = LoadContour(source.stage, source.load, source.load in limits[source.stage], [path])
            (x, y), (dx, dy), align = contour_label(contour, stage1_cubic=True)
            curves.append({
                "stage": contour.stage, "load_W": float(contour.load),
                "boundary": contour.boundary, "paths": [path.T.tolist()],
                "label": {"x": x, "y": y, "xshift": dx * 4 / 3, "yshift": dy * 4 / 3,
                          "xanchor": align},
            })
        data["charts"][frequency] = {
            "outline_K": list(chart.outline.exterior.coords),
            "models": {stage: model.serialize() for stage, model in models.items()},
            "contours": curves,
        }

    template = Path(__file__).with_name("loadmap_viewer.html").read_text(encoding="utf-8")
    result = template.replace("__LOADMAP_DATA__", json.dumps(data, separators=(",", ":"), allow_nan=False))
    result = result.replace("__PLOTLY_SOURCE__", get_plotlyjs())
    destination = ROOT / "outputs/figures/18_cubic_stage1_loadmap_interactive.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(result, encoding="utf-8")
    with ZipFile(destination.with_suffix(".zip"), "w") as archive:
        archive.writestr(ZipInfo(destination.name), result, compress_type=ZIP_DEFLATED)
    print(destination)


if __name__ == "__main__":
    main()
