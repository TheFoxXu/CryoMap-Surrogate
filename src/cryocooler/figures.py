"""Publication figures and offline Plotly surfaces for the two separate charts."""
from collections.abc import Callable
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize, TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
import plotly.graph_objects as go
import pymupdf

from .digitize import Chart, XY, sampled
from .models import Domain
from .validation import rows_for

COLORS = {1: "#0072B2", 2: "#C04F23"}
INK = "#262F38"
MUTED = "#647686"
SETTINGS = {
    "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans"], "font.size": 9, "axes.titlesize": 10,
    "axes.labelsize": 9, "axes.linewidth": .6, "axes.spines.top": False,
    "axes.spines.right": False, "xtick.major.width": .6, "ytick.major.width": .6,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
    "legend.frameon": False, "pdf.fonttype": 42, "svg.fonttype": "none",
    "figure.facecolor": "white", "savefig.dpi": 300,
}


def save_figure(fig, path: Path, alignment: Callable | None = None, *, group_formats=False) -> None:
    """Save matching final-size PNG, editable-text SVG and embedded-font PDF."""
    if alignment:
        alignment(fig, path)
    for extension in (".png", ".svg", ".pdf"):
        target = path.with_suffix(extension)
        if group_formats and extension != ".pdf":
            target = path.parent / extension[1:] / target.name
            target.parent.mkdir(exist_ok=True)
        fig.savefig(target, dpi=300)
    plt.close(fig)


def plot_axis(ax, chart: Chart) -> None:
    ax.set(xlim=chart.axes.limits[0], ylim=chart.axes.limits[1],
           xlabel="First-stage temperature (K)", ylabel="Second-stage temperature (K)")


def chart_curves(ax, chart: Chart, alpha: float = 1, stage_filter: int | None = None,
                 annotate: bool = False) -> None:
    for contour, xy in chart.temperature_curves():
        if stage_filter is not None and contour.stage != stage_filter:
            continue
        color = COLORS[contour.stage]
        ax.plot(*xy.T, color=color, lw=1.0, alpha=alpha)
        if annotate:
            if contour.stage == 1:
                index = np.argmin(np.abs(xy[:, 1] - 15))
                shift = (-8, -1)
            else:
                index = round((len(xy) - 1) * .66)
                shift = (0, 5)
            ax.annotate(f"{contour.load:g}", xy[index], xytext=shift,
                        textcoords="offset points", color=color, fontsize=7,
                        ha="right" if contour.stage == 1 else "center")


def reference_panel(chart: Chart):
    """Rasterize only the original panel when providing visual source evidence."""
    x0, y0, x1, y1 = chart.frame
    clip = pymupdf.Rect(x0 - 43, y0 - 41, x1 + 20, y1 + 35)
    with pymupdf.open(chart.raw_path) as document:
        pix = document[chart.source_page - 1].get_pixmap(matrix=pymupdf.Matrix(5, 5),
                                                         clip=clip, alpha=False)
        image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        extent = [pix.x / 5, (pix.x + pix.width) / 5,
                  (pix.y + pix.height) / 5, pix.y / 5]
    return image, extent


def source_figure(pdf: Path, directory: Path) -> None:
    path = directory / "01_manufacturer_capacity_map"
    path.with_suffix(".pdf").write_bytes(pdf.read_bytes())
    with pymupdf.open(pdf) as document:
        page = document[0]
        page.get_pixmap(dpi=400, alpha=False).save(path.with_suffix(".png"))
        path.with_suffix(".svg").write_text(page.get_svg_image(text_as_path=True), encoding="utf-8")


def linear_fit_errorbar_figure(bars, path: Path, alignment: Callable | None = None) -> None:
    """Compare the signed holdout errors of both fits at matched contour loads."""
    boundary = "#E9EDF1"
    styles = {
        "poly1": ("Linear", COLORS[1], "o", -.12),
        "poly2": ("Quadratic", MUTED, "D", .12),
    }
    with plt.rc_context(SETTINGS):
        fig, axes = plt.subplots(2, 2, figsize=(7.1, 5.1), sharey="col", layout="constrained")
        for ax, ((frequency, stage), frame) in zip(axes.flat, bars.groupby(["frequency_Hz", "stage"])):
            loads = sorted(frame.held_load_W.unique())
            positions = {load: i for i, load in enumerate(loads)}
            for load in frame.loc[frame.split == "boundary", "held_load_W"].unique():
                position = positions[load]
                ax.axvspan(position - .32, position + .32, color=boundary, lw=0, zorder=0)
            ax.axhline(0, color=INK, lw=.65, ls="--", zorder=1)
            for model, (_, color, marker, offset) in styles.items():
                subset = frame[frame.model == model]
                ax.errorbar(subset.held_load_W.map(positions) + offset, subset.bias_W,
                            yerr=subset.residual_sd_W, fmt=marker, color=color, ms=3.8,
                            markerfacecolor="white", capsize=3.1, barsabove=True,
                            elinewidth=1.0, linestyle="none", zorder=2)
            ax.set(xticks=list(positions.values()), xticklabels=[f"{load:g}" for load in loads],
                   xlim=(-.48, len(loads) - .52))
            ax.set_title(f"{frequency} Hz  |  Stage {stage}", loc="left")
        handles = [Line2D([], [], color=color, marker=marker, markerfacecolor="white",
                          linestyle="none", label=label)
                   for label, color, marker, _ in styles.values()]
        handles.append(Patch(fc=boundary, ec="none", label="Boundary contour"))
        fig.legend(handles=handles, loc="outside upper center", ncols=3,
                   title="Mean error ± 1 SD within each held contour")
        fig.supylabel("Predicted minus reference load (W)", fontsize=9)
        fig.supxlabel("Held contour load (W)", fontsize=9)
        save_figure(fig, path, alignment)


def chart_figures(chart, data, nodes, pair, full, folds, pooled, density, directory, count,
                  alignment=None) -> None:
    frequency = chart.frequency
    dest = directory / f"{frequency}hz"
    dest.mkdir(parents=True, exist_ok=True)
    chart_domain = Domain(chart.outline)
    xx, yy, inside = chart_domain.grid(count)
    xy = np.column_stack((xx[inside], yy[inside]))
    z = np.full(xx.shape + (2,), np.nan)
    z[inside] = pair.predict(xy)
    j = np.full(xx.shape + (2, 2), np.nan)
    j[inside] = pair.jacobian(xy)
    dense = sampled(chart, 401)

    def new(nrows=1, ncols=1, height=3.5):
        return plt.subplots(nrows, ncols, figsize=(7.1 if ncols > 1 else 5.4, height),
                            layout="constrained", squeeze=False)

    def finish(fig, name):
        save_figure(fig, dest / name, alignment, group_formats=True)

    def stage_title(ax, stage):
        ax.set_title(f"Stage {stage}  |  {frequency} Hz", loc="left", color=COLORS[stage])

    with plt.rc_context(SETTINGS):
        fig, axes = new(height=3.95)
        ax = axes[0, 0]
        img, extent = reference_panel(chart)
        ax.imshow(img, extent=extent, interpolation="antialiased")
        for contour in chart.contours:
            color = COLORS[contour.stage] if contour.stage == 2 else "#134862"
            ax.plot(*contour.pdf_points.T, color=color, alpha=.80, lw=.62)
            locations = data[contour.stage].loc[data[contour.stage].contour_id == contour.id, XY]
            ax.scatter(*chart.axes.pdf(locations.to_numpy()).T, s=5, color=color,
                       linewidths=.22, edgecolors="white", zorder=3)
        ax.scatter(nodes.pdf_x_pt, nodes.pdf_y_pt, s=17, fc="white", ec=INK,
                   marker="D", linewidths=.55, zorder=4)
        ax.set_axis_off()
        ax.legend(handles=[Line2D([], [], marker="o", ls="", color="#134862", label="Stage 1 samples"),
                           Line2D([], [], marker="o", ls="", color=COLORS[2], label="Stage 2 samples"),
                           Line2D([], [], marker="D", ls="", color=INK, mfc="white", label="Intersections")],
                  loc="upper center", bbox_to_anchor=(.5, -.01), ncols=3)
        finish(fig, "02_digitization_overlay")

        fig, axes = new(ncols=2, height=3.25)
        for stage, ax in enumerate(axes.flat, 1):
            d = data[stage]
            palette = plt.get_cmap("Blues" if stage == 1 else "Oranges")
            for index, (load, group) in enumerate(d.groupby("load_W")):
                ax.scatter(group.T1_K, group.T2_K, s=7, color=palette(.45 + .15 * index),
                           label=f"{load:g} W", linewidths=0)
            stage_title(ax, stage)
            plot_axis(ax, chart)
            ax.legend(loc="upper right", ncols=2, handletextpad=.2, columnspacing=.7)
        finish(fig, "03_digitized_samples")

        for stage in (1, 2):
            fig = plt.figure(figsize=(5.6, 4.6), layout="constrained")
            ax = fig.add_subplot(projection="3d")
            cmap = "viridis" if stage == 1 else "cividis"
            surface = z[:, :, stage - 1]
            ax.plot_surface(xx, yy, surface, cmap=cmap, rcount=65, ccount=65,
                            antialiased=True, alpha=.9, linewidth=0)
            ax.set_xlabel("T1 (K)", labelpad=12)
            ax.set_ylabel("T2 (K)", labelpad=12)
            ax.set_zlabel(f"Q{stage} (W)", labelpad=10)
            ax.view_init(elev=29, azim=-127)
            stage_title(ax, stage)
            filename = dest / f"0{3 + stage}_stage_{stage}_surface"
            save_figure(fig, filename, alignment, group_formats=True)
            interactive = go.Figure(go.Surface(x=xx, y=yy, z=surface, colorscale=cmap,
                                               colorbar={"title": f"Q{stage} (W)"}))
            interactive.update_layout(
                title=f"RDK-408S at {frequency} Hz · Stage {stage} quadratic surrogate",
                template="plotly_white",
                scene={"xaxis_title": "First-stage temperature (K)",
                       "yaxis_title": "Second-stage temperature (K)",
                       "zaxis_title": f"Stage {stage} load (W)"},
            )
            surfaces = directory / "surfaces"
            surfaces.mkdir(exist_ok=True)
            interactive.write_html(surfaces / f"{frequency}hz_{filename.name}.html", include_plotlyjs="directory")

        fig, axes = new(ncols=2, height=3.5)
        for stage, ax in enumerate(axes.flat, 1):
            chart_curves(ax, chart, stage_filter=stage, annotate=True)
            values = sorted(data[stage].load_W.unique())
            ax.contour(xx, yy, z[:, :, stage-1], values, colors=INK, linestyles="dashed",
                       linewidths=.83)
            plot_axis(ax, chart)
            stage_title(ax, stage)
            ax.legend(handles=[Line2D([], [], color=COLORS[stage], label="Manufacturer (W)"),
                               Line2D([], [], color=INK, ls="--", label="Quadratic")],
                      loc="upper right")
        finish(fig, "06_capacity_map_reconstruction")

        for parity, name in [(True, "07_parity"), (False, "08_residuals")]:
            fig, axes = new(ncols=2, height=3.25)
            for stage, ax in enumerate(axes.flat, 1):
                t, reference = rows_for(dense[stage])
                guess = pair.predict(t)[:, stage - 1]
                color = COLORS[stage]
                if parity:
                    a, b = min(reference.min(), guess.min()), max(reference.max(), guess.max())
                    ax.plot([a, b], [a, b], "--", color=MUTED, lw=.8)
                    ax.scatter(reference, guess, color=color, s=5, alpha=.22, linewidths=0,
                               rasterized=True)
                    ax.set(xlabel="Reference load (W)", ylabel="Predicted load (W)")
                else:
                    ax.hist(guess - reference, bins=42, color=color, alpha=.83)
                    ax.axvline(0, color=INK, lw=.8, ls="--")
                    ax.set(xlabel="Predicted minus reference (W)", ylabel="Digitized samples")
                stage_title(ax, stage)
            finish(fig, name)

        fig, axes = new(ncols=2, height=3.35)
        for stage, ax in enumerate(axes.flat, 1):
            select_full = full[(full.stage == stage) & (full.strategy == "contours")]
            select_cv = pooled[(pooled.stage == stage) & (pooled.strategy == "contours")]
            x = select_full.model.str[-1].astype(int)
            ax.plot(x, select_full.RMSE_W, "o-", color=COLORS[stage], label="Reconstruction", ms=4)
            for group, df in select_cv.groupby("split"):
                ax.plot(df.model.str[-1].astype(int), df.RMSE_W,
                        "s--" if group == "boundary" else "^--",
                        color=MUTED if group == "boundary" else "#237661",
                        label=f"{group.capitalize()} holdout", ms=4)
            ax.set(yscale="log", xlabel="Polynomial degree", ylabel="RMSE (W)", xticks=list(range(1, 6)))
            stage_title(ax, stage)
            ax.legend(loc="upper left")
        finish(fig, "09_polynomial_order")

        fig, axes = new(ncols=2, height=3.25)
        for stage, ax in enumerate(axes.flat, 1):
            counts = folds[(folds.stage == stage) & (folds.model == "poly2") &
                           (folds.strategy == "contours")].sort_values("held_load_W")
            colors = [COLORS[stage] if x == "interior" else MUTED for x in counts.split]
            positions = np.arange(len(counts))
            ax.bar(positions, counts.RMSE_W, color=colors)
            ax.set(xlabel="Held contour load (W)", ylabel="Holdout RMSE (W)",
                   xticks=positions, xticklabels=counts.held_load_W.astype(int))
            stage_title(ax, stage)
            ax.legend(handles=[Patch(color=COLORS[stage], label="Interior"),
                               Patch(color=MUTED, label="Boundary")], loc="upper center")
        finish(fig, "10_contour_holdout")

        fig, axes = new(ncols=2, height=3.25)
        for stage, ax in enumerate(axes.flat, 1):
            d = density.query("stage == @stage")
            ax.plot(d.n_per_contour, d.RMSE_W, "o-", ms=4, color=COLORS[stage], label="Reconstruction")
            ax.plot(d.n_per_contour, d.cv_interior_RMSE_W, "s--", ms=4, color="#237661",
                    label="Interior holdout")
            ax.set(xscale="log", xlabel="Samples per contour", ylabel="Quadratic RMSE (W)",
                   xticks=d.n_per_contour, xticklabels=d.n_per_contour)
            ax.minorticks_off()
            stage_title(ax, stage)
            ax.legend(loc="best")
        finish(fig, "11_sampling_density")

        fig, axes = new(ncols=2, height=3.25)
        for stage, ax in enumerate(axes.flat, 1):
            scores = []
            for strategy in ("intersections", "contours"):
                item = full[(full.stage == stage) & (full.model == "poly2") &
                            (full.strategy == strategy)].iloc[0]
                cv = pooled[(pooled.stage == stage) & (pooled.model == "poly2") &
                            (pooled.strategy == strategy)].set_index("split")
                scores.append([item.RMSE_W, cv.loc["interior", "RMSE_W"],
                               cv.loc["boundary", "RMSE_W"]])
            positions = np.arange(3)
            ax.vlines(positions, np.min(scores, axis=0), np.max(scores, axis=0),
                      color=MUTED, lw=1)
            for index, (label, value) in enumerate(zip(("Intersections", "Full contours"), scores)):
                ax.scatter(positions, value, s=40, marker="s" if index == 0 else "o",
                           color=MUTED if index == 0 else COLORS[stage], label=label,
                           linewidths=.5, edgecolors="white", zorder=3)
            ax.set(yscale="log", ylabel="Quadratic RMSE (W)", xlim=(-.35, 2.35),
                   xticks=positions, xticklabels=["Fit", "Interior", "Boundary"])
            stage_title(ax, stage)
            ax.legend(loc="upper left")
        finish(fig, "12_sampling_strategy")

        fig, axes = new(nrows=2, ncols=2, height=5.65)
        for i, row in enumerate(axes):
            for k, ax in enumerate(row):
                values = j[:, :, i, k]
                a, b = np.nanmin(values), np.nanmax(values)
                norm = TwoSlopeNorm(vmin=a, vcenter=0, vmax=b) if a < 0 < b else Normalize(a, b)
                im = ax.pcolormesh(xx, yy, values, shading="auto", norm=norm, rasterized=True,
                                   cmap="RdBu_r" if a < 0 < b else ("viridis" if b >= 0 else "viridis_r"))
                fig.colorbar(im, ax=ax, label="W/K", pad=.025)
                ax.set(title=f"dQ{i+1}/dT{k+1}  |  {frequency} Hz")
                plot_axis(ax, chart)
        finish(fig, "13_jacobian_sensitivities")

        fig, axes = new(ncols=2, height=3.28)
        j_valid = j[inside]
        metrics = [np.linalg.cond(j_valid), np.linalg.det(j_valid)]
        for ax, values, label, title in zip(
                axes.flat, metrics, ("Condition number", "W²/K²"),
                ("Jacobian conditioning", "Jacobian determinant")):
            mapped = np.full(xx.shape, np.nan)
            mapped[inside] = values
            im = ax.pcolormesh(xx, yy, mapped, shading="auto", cmap="cividis", rasterized=True)
            fig.colorbar(im, ax=ax, label=label, pad=.025)
            plot_axis(ax, chart)
            ax.set_title(title, loc="left")
        finish(fig, "14_jacobian_condition")

        fig, axes = new(height=3.6)
        ax = axes[0, 0]
        ax.set_facecolor("#ECEFF3")
        ax.fill(*chart.outline.exterior.xy, fc="#BDDBEA", ec="#0072B2", lw=1)
        chart_curves(ax, chart, alpha=.27)
        ax.scatter(nodes.T1_K, nodes.T2_K, marker="o", fc="white", ec=INK, s=16, lw=.6)
        plot_axis(ax, chart)
        ax.set_title(f"Quadratic prediction domain  |  {frequency} Hz", loc="left")
        ax.legend(handles=[Patch(fc="#BDDBEA", ec="#0072B2", label="Manufacturer polygon"),
                           Patch(fc="#ECEFF3", label="Outside polygon"),
                           Line2D([], [], mfc="white", mec=INK, marker="o", ls="", label="Intersection")],
                  ncols=3, loc="upper center", bbox_to_anchor=(.5, -.16))
        finish(fig, "15_prediction_domain")
