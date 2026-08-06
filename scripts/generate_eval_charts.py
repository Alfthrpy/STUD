"""Generate evaluation metric charts for thesis.

Saves individual PNG files (300 DPI) to output/evaluation/charts.

Usage:
    python scripts/generate_eval_charts.py
"""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

OUT_DIR = Path("output/evaluation/charts")
OUT_DIR.mkdir(parents=True, exist_ok=True)

COLORS = {
    "run1": "#7F77DD",
    "run2": "#AFA9EC",
    "run3": "#534AB7",
}
BAR_COLORS = [COLORS["run1"], COLORS["run2"], COLORS["run3"]]
LABELS = ["Run 1\n(24 konsep)", "Run 2\n(14 konsep)", "Run 3\n(19 konsep)"]
X = np.arange(3)

LEGEND_ITEMS = [
    mpatches.Patch(color=COLORS["run1"], label="Run 1 (24 konsep)"),
    mpatches.Patch(color=COLORS["run2"], label="Run 2 (14 konsep)"),
    mpatches.Patch(color=COLORS["run3"], label="Run 3 (19 konsep)"),
]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "grid.color": "#E0E0E0",
    "grid.linewidth": 0.7,
    "axes.axisbelow": True,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
})


def _bar(ax, values, colors, ylim, ylabel, fmt=".3f", percent=False):
    display_values = [v * 100 for v in values] if percent else values
    bars = ax.bar(
        X, display_values, color=colors, width=0.55,
        zorder=3, edgecolor="white", linewidth=0.5
    )
    ax.set_xticks(X)
    ax.set_xticklabels(LABELS, fontsize=10)
    ax.set_ylim(*ylim)
    ax.set_ylabel(ylabel, fontsize=10)

    span = ylim[1] - ylim[0]
    for bar, val in zip(bars, display_values):
        label = f"{val:.2f}%" if percent else format(val, fmt)
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + span * 0.012,
            label,
            ha="center", va="bottom", fontsize=9, color="#444"
        )
    return bars


def chart_fkgl():
    fig, ax = plt.subplots(figsize=(6, 4))
    _bar(
        ax, [11.445, 11.555, 11.071], BAR_COLORS,
        ylim=(9.5, 12.3),
        ylabel="Flesch–Kincaid Grade Level",
        fmt=".2f"
    )
    ax.set_title("Keterbacaan Teks — FKGL", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fkgl_comparison.png")
    plt.close(fig)
    print("saved fkgl_comparison.png")


def chart_rouge_precision():
    fig, ax = plt.subplots(figsize=(6, 4))
    _bar(
        ax, [0.9156, 0.9128, 0.9141], BAR_COLORS,
        ylim=(88, 96),
        ylabel="ROUGE-1 Precision (%)",
        percent=True
    )
    ax.set_title("Kesesuaian Konten — ROUGE-1 Precision", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge_precision.png")
    plt.close(fig)
    print("saved rouge_precision.png")


def chart_rouge_recall():
    fig, ax = plt.subplots(figsize=(6, 4))
    _bar(
        ax, [0.0314, 0.0203, 0.0274], BAR_COLORS,
        ylim=(0, 4),
        ylabel="ROUGE-1 Recall (%)",
        percent=True
    )
    ax.set_title("Cakupan Referensi — ROUGE-1 Recall", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge_recall.png")
    plt.close(fig)
    print("saved rouge_recall.png")


def chart_rouge2_precision():
    fig, ax = plt.subplots(figsize=(6, 4))
    _bar(
        ax, [0.3641, 0.3758, 0.3759], BAR_COLORS,
        ylim=(30, 52),
        ylabel="ROUGE-2 Precision (%)",
        percent=True
    )
    ax.set_title("Kesesuaian Bigram — ROUGE-2 Precision", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge2_precision.png")
    plt.close(fig)
    print("saved rouge2_precision.png")


def chart_rouge2_recall():
    fig, ax = plt.subplots(figsize=(6, 4))
    _bar(
        ax, [0.0125, 0.0084, 0.0113], BAR_COLORS,
        ylim=(0, 1.6),
        ylabel="ROUGE-2 Recall (%)",
        percent=True
    )
    ax.set_title("Cakupan Bigram Referensi — ROUGE-2 Recall", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge2_recall.png")
    plt.close(fig)
    print("saved rouge2_recall.png")


def chart_mermaid():
    fig, ax = plt.subplots(figsize=(6, 4))
    _bar(
        ax, [92.31, 88.89, 100.0], BAR_COLORS,
        ylim=(80, 110),
        ylabel="Render Rate (%)",
        fmt=".2f"
    )
    ax.axhline(100, color="#CCCCCC", linewidth=0.8, linestyle="--", zorder=1)
    ax.set_title("Keberhasilan Render Diagram — Mermaid", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "mermaid_render_rate.png")
    plt.close(fig)
    print("saved mermaid_render_rate.png")


def chart_grounding():
    runs = ["Run 1\n(24 konsep)", "Run 2\n(14 konsep)", "Run 3\n(19 konsep)"]
    gs = [0.5709, 0.5815, 0.578]
    gr = [0.8333, 0.7143, 0.8947]

    gs_pct = [v * 100 for v in gs]
    gr_pct = [v * 100 for v in gr]

    x = np.arange(3)
    w = 0.35

    fig, ax = plt.subplots(figsize=(6, 4))

    b1 = ax.bar(
        x - w / 2, gs_pct, w,
        color=BAR_COLORS,
        zorder=3,
        edgecolor="white",
        linewidth=0.5,
        label="Grounding Score"
    )
    b2 = ax.bar(
        x + w / 2, gr_pct, w,
        color=[c + "99" for c in BAR_COLORS],
        zorder=3,
        edgecolor="white",
        linewidth=0.5,
        label="Groundedness Ratio",
        hatch="//"
    )

    for bars, vals in [(b1, gs_pct), (b2, gr_pct)]:
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 1.2,
                f"{val:.2f}%",
                ha="center", va="bottom", fontsize=9, color="#444"
            )

    ax.set_xticks(x)
    ax.set_xticklabels(runs, fontsize=10)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Skor (%)", fontsize=10)
    ax.set_title("Grounding terhadap TOC CLRS — STUD Flow", fontsize=12, pad=10)
    ax.legend()

    fig.tight_layout()
    fig.savefig(OUT_DIR / "grounding.png")
    plt.close(fig)
    print("saved grounding.png")


def chart_combined():
    fig = plt.figure(figsize=(12, 18))
    gs_layout = fig.add_gridspec(4, 2, hspace=0.50, wspace=0.35)

    axes = [
        fig.add_subplot(gs_layout[0, :]),
        fig.add_subplot(gs_layout[1, 0]),
        fig.add_subplot(gs_layout[1, 1]),
        fig.add_subplot(gs_layout[2, 0]),
        fig.add_subplot(gs_layout[2, 1]),
        fig.add_subplot(gs_layout[3, 0]),
        fig.add_subplot(gs_layout[3, 1]),
    ]

    def _bar_ax(ax, values, ylim, ylabel, fmt=".3f", percent=False):
        display_values = [v * 100 for v in values] if percent else values

        bars = ax.bar(
            X, display_values,
            color=BAR_COLORS,
            width=0.55,
            zorder=3,
            edgecolor="white",
            linewidth=0.5
        )

        ax.set_xticks(X)
        ax.set_xticklabels(LABELS, fontsize=9)
        ax.set_ylim(*ylim)
        ax.set_ylabel(ylabel, fontsize=9)
        ax.grid(True, axis="y", color="#E0E0E0", linewidth=0.7)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        span = ylim[1] - ylim[0]

        for bar, val in zip(bars, display_values):
            label = f"{val:.2f}%" if percent else format(val, fmt)
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + span * 0.012,
                label,
                ha="center", va="bottom",
                fontsize=8, color="#444"
            )

        return bars

    # (a) FKGL
    _bar_ax(
        axes[0],
        [11.445, 11.555, 11.071],
        (9.5, 12.4),
        "FKGL",
        fmt=".2f"
    )
    axes[0].set_title("(a) Keterbacaan Teks — FKGL", fontsize=11)

    # (b) ROUGE-1 Precision
    _bar_ax(
        axes[1],
        [0.9156, 0.9128, 0.9141],
        (88, 96),
        "ROUGE-1 Precision (%)",
        percent=True
    )
    axes[1].set_title("(b) ROUGE-1 Precision", fontsize=11)

    # (c) ROUGE-1 Recall
    _bar_ax(
        axes[2],
        [0.0314, 0.0203, 0.0274],
        (0, 4),
        "ROUGE-1 Recall (%)",
        percent=True
    )
    axes[2].set_title("(c) ROUGE-1 Recall", fontsize=11)

    # (d) ROUGE-2 Precision
    _bar_ax(
        axes[3],
        [0.3641, 0.3758, 0.3759],
        (30, 52),
        "ROUGE-2 Precision (%)",
        percent=True
    )
    axes[3].set_title("(d) ROUGE-2 Precision", fontsize=11)

    # (e) ROUGE-2 Recall
    _bar_ax(
        axes[4],
        [0.0125, 0.0084, 0.0113],
        (0, 1.6),
        "ROUGE-2 Recall (%)",
        percent=True
    )
    axes[4].set_title("(e) ROUGE-2 Recall", fontsize=11)

    # (f) Mermaid
    _bar_ax(
        axes[5],
        [92.31, 88.89, 100.0],
        (80, 112),
        "Render Rate (%)",
        fmt=".2f"
    )
    axes[5].axhline(
        100,
        color="#CCCCCC",
        linewidth=0.8,
        linestyle="--",
        zorder=1
    )
    axes[5].set_title("(f) Mermaid Render Rate", fontsize=11)

    # (g) Grounding
    ax = axes[6]

    gsc = [0.5709, 0.5815, 0.578]
    grc = [0.8333, 0.7143, 0.8947]

    gsc_pct = [v * 100 for v in gsc]
    grc_pct = [v * 100 for v in grc]

    xg = np.arange(3)
    w = 0.35

    gb1 = ax.bar(
        xg - w / 2,
        gsc_pct,
        w,
        color=BAR_COLORS,
        zorder=3,
        edgecolor="white",
        linewidth=0.5,
        label="Grounding Score"
    )

    gb2 = ax.bar(
        xg + w / 2,
        grc_pct,
        w,
        color=[c + "99" for c in BAR_COLORS],
        zorder=3,
        edgecolor="white",
        linewidth=0.5,
        label="Groundedness Ratio",
        hatch="//"
    )

    for bars, vals in [(gb1, gsc_pct), (gb2, grc_pct)]:
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 1.2,
                f"{val:.2f}%",
                ha="center", va="bottom",
                fontsize=8, color="#444"
            )

    ax.set_xticks(xg)
    ax.set_xticklabels(["Run 1", "Run 2", "Run 3"], fontsize=9)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Skor (%)", fontsize=9)
    ax.set_title("(g) Grounding — STUD Flow", fontsize=11)
    ax.grid(True, axis="y", color="#E0E0E0", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(fontsize=8)

    fig.suptitle(
        "Perbandingan Metrik Evaluasi Otomatis — STUD Flow",
        fontsize=13,
        y=1.01
    )

    fig.savefig(
        OUT_DIR / "eval_combined.png",
        bbox_inches="tight"
    )
    plt.close(fig)

    print("saved eval_combined.png")


if __name__ == "__main__":
    chart_fkgl()
    chart_rouge_precision()
    chart_rouge_recall()
    chart_rouge2_precision()
    chart_rouge2_recall()
    chart_mermaid()
    chart_grounding()
    chart_combined()

    print(f"\nSemua chart tersimpan di {OUT_DIR.resolve()}")