"""Build an offline, zoomable path and label browser for manual PDF calibration."""
import argparse
from base64 import b64encode
from pathlib import Path

import plotly.graph_objects as go
import pymupdf
import yaml

from cryocooler.digitize import blue_stroke, sample_path
from cryocooler.module_data import RDK408S_DIGITIZATION_QA, RDK408S_PDF
from download_data import ROOT, download


def calibration_view(pdf: Path, frequency: int, destination: Path) -> None:
    panel = yaml.safe_load((ROOT / "configs/calibration.yaml").read_text(encoding="utf-8"))[frequency]
    with pymupdf.open(pdf) as doc:
        page = doc[panel["page"] - 1]
        drawings = page.get_drawings()
        frame = next(d["rect"] for d in drawings if d["seqno"] == panel["frame"])
        clip = frame + (-38, -27, 19, 21)
        pixels = page.get_pixmap(matrix=pymupdf.Matrix(4, 4), clip=clip, alpha=False)
        image = "data:image/png;base64," + b64encode(pixels.tobytes()).decode("ascii")
        fig = go.Figure()
        fig.add_layout_image(
            source=image, xref="x", yref="y", x=pixels.x / 4, y=pixels.y / 4,
            sizex=pixels.width / 4, sizey=pixels.height / 4, sizing="stretch", layer="below",
        )
        for path in drawings:
            if not blue_stroke(path) or not frame.intersects(path["rect"]):
                continue
            seq = path["seqno"]
            for index, segment in enumerate(path["items"]):
                xy = sample_path([segment], 64)
                fig.add_trace(go.Scatter(
                    x=xy[:, 0], y=xy[:, 1], mode="lines", name=f"Path {seq}",
                    showlegend=index == 0, legendgroup=str(seq),
                    line={"width": 6, "color": "rgba(200,55,33,.45)"},
                    hovertemplate=f"Path {seq}, segment {index} ({segment[0]})"
                                  "<br>x = %{x:.3f} pt<br>y = %{y:.3f} pt<extra></extra>",
                ))
        fig.update_layout(
            title=f"{frequency} Hz · Hover over a path to inspect its PDF segment",
            template="plotly_white", height=720,
            legend={"groupclick": "togglegroup"},
            xaxis={"range": [clip.x0, clip.x1], "title": "PDF x (pt)", "showgrid": False},
            yaxis={"range": [clip.y1, clip.y0], "title": "PDF y (pt)",
                   "scaleanchor": "x", "showgrid": False},
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(destination, include_plotlyjs=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frequency", choices=(50, 60), type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    destination = args.output or ROOT / RDK408S_DIGITIZATION_QA / f"calibration_{args.frequency}hz.html"
    calibration_view(download(ROOT / RDK408S_PDF),
                     args.frequency, destination)
    print(destination)
