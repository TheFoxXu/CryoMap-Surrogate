"""Draw the bounded A/B/C regions from the public calculator's geometry."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator
import numpy as np

from cryocooler import OperatingMap
from cryocooler.figures import COLORS


REGION_COLORS = {"A": "#b6cbb6", "B": "#c7b8d7", "C": "#dfc39e"}
CHART_COLOR = "#edf4fa"
DESTINATION = Path(__file__).resolve().parents[1] / "outputs/figures/low_temperature/regions"


def region_figure():
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
                         "font.size": 8, "pdf.fonttype": 42, "svg.fonttype": "none",
                         "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(2, 2, figsize=(7.1, 5.5))
    fig.subplots_adjust(left=0.10, right=0.98, top=0.92, bottom=0.19, wspace=0.27, hspace=0.43)
    for index, (machine, hz) in enumerate((machine, hz) for machine in ("RDK-408S", "RDE-418D4")
                                           for hz in (50, 60)):
        ax = axes.flat[index]
        operating = OperatingMap(machine, hz)
        domain = operating.cold_side
        geometry = domain.serialize()
        ax.fill(*np.array(domain.outline.exterior.coords).T, color=CHART_COLOR, ec="#9aa9b6", lw=0.6)
        for name, paths in geometry["regions"].items():
            for path in paths:
                ax.fill(*np.array(path).T, color=REGION_COLORS[name], alpha=0.63, lw=0)
        for stage, (edge, paths) in enumerate(zip(domain.cold, geometry["extensions"], strict=True), 1):
            for path in paths:
                ax.plot(*np.array(path).T, lw=1.0, ls="--", color=COLORS[stage])
            ax.plot(*edge[1:-1].T, lw=1.05, color=COLORS[stage])
        lower, upper = domain.bounds
        ax.set(xlim=(lower[0] - 1, upper[0] + 1), ylim=(max(0, lower[1] - 1.6), upper[1] + 0.5),
               xlabel="Stage 1 temperature, T1 (K)", ylabel="Stage 2 temperature, T2 (K)")
        ax.set_title(f"{machine}  ·  {hz} Hz", loc="left", fontweight="bold", fontsize=9)
        ax.xaxis.set_major_locator(MaxNLocator(5, integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
        ax.grid(color="#dfe6eb", lw=0.4)
        ax.set_axisbelow(True)
    handles = [Patch(facecolor=CHART_COLOR, edgecolor="#9aa9b6", label="Manufacturer chart"),
               Line2D([], [], color=COLORS[1], label="Q1 = 0 W"),
               Line2D([], [], color=COLORS[2], label="Q2 = 0 W"),
               Line2D([], [], color="#52616c", ls="--", label="Zero-load extension"),
               *[Patch(facecolor=color, alpha=0.63, label=f"Region {name}")
                 for name, color in REGION_COLORS.items()]]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.52, 0.028), ncol=4, frameon=False)
    return fig


def save_regions(fig, require_matplotlib_panel_alignment=None):
    if require_matplotlib_panel_alignment is not None:
        require_matplotlib_panel_alignment(fig, strict=True)
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(DESTINATION.with_suffix(".pdf"))
    fig.savefig(DESTINATION.with_suffix(".svg"))
    fig.savefig(DESTINATION.with_suffix(".png"), dpi=300)


if __name__ == "__main__":
    save_regions(region_figure())
