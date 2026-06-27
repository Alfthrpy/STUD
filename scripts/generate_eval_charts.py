"""Generate evaluation metric charts for thesis.

Saves individual PNG files (300 DPI) to output/evaluation/charts/.

Usage
-----
    python scripts/generate_eval_charts.py
"""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

OUT_DIR = Path("output/evaluation/charts")
OUT_DIR.mkdir(parents=True, exist_ok=True)

COLORS = {
    "run1":   "#7F77DD",
    "run2":   "#AFA9EC",
    "run3":   "#534AB7",
    "chatgpt": "#888780",
    "gemini":  "#B4B2A9",
}
BAR_COLORS = [COLORS["run1"], COLORS["run2"], COLORS["run3"], COLORS["chatgpt"], COLORS["gemini"]]
LABELS = ["Run 1\n(24 konsep)", "Run 2\n(14 konsep)", "Run 3\n(19 konsep)", "ChatGPT", "Gemini"]
X = np.arange(len(LABELS))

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


def _bar(ax, values, colors, ylim, ylabel, fmt=".3f", annotate=True):
    bars = ax.bar(X, values, color=colors, width=0.55, zorder=3, edgecolor="white", linewidth=0.5)
    ax.set_xticks(X)
    ax.set_xticklabels(LABELS, fontsize=10)
    ax.set_ylim(*ylim)
    ax.set_ylabel(ylabel, fontsize=10)
    if annotate:
        for bar, val in zip(bars, values):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + (ylim[1] - ylim[0]) * 0.012,
                format(val, fmt),
                ha="center", va="bottom", fontsize=9, color="#444",
            )
    return bars


def _divider(ax):
    ax.axvline(x=2.5, color="#CCCCCC", linewidth=1, linestyle="--", zorder=2)
    ax.text(1.0, ax.get_ylim()[1] * 0.97, "STUD Flow", ha="center",
            fontsize=9, color=COLORS["run3"], style="italic")
    ax.text(3.5, ax.get_ylim()[1] * 0.97, "Baseline", ha="center",
            fontsize=9, color=COLORS["chatgpt"], style="italic")


def chart_fkgl():
    fig, ax = plt.subplots(figsize=(7, 4))
    _bar(ax, [11.445, 11.555, 11.071, 10.184, 10.498], BAR_COLORS,
         ylim=(9.5, 12.3), ylabel="Flesch–Kincaid Grade Level", fmt=".2f")
    _divider(ax)
    ax.set_title("Keterbacaan Teks — FKGL", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fkgl_comparison.png")
    plt.close(fig)
    print("saved fkgl_comparison.png")


def chart_rouge_precision():
    fig, ax = plt.subplots(figsize=(7, 4))
    _bar(ax, [0.9156, 0.9128, 0.9141, 0.9349, 0.9368], BAR_COLORS,
         ylim=(0.88, 0.96), ylabel="ROUGE-1 Precision")
    _divider(ax)
    ax.set_title("Kesesuaian Konten — ROUGE-1 Precision", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge_precision.png")
    plt.close(fig)
    print("saved rouge_precision.png")


def chart_rouge_recall():
    values = [0.0314, 0.0203, 0.0274, 0.0016, 0.0068]
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = _bar(ax, values, BAR_COLORS, ylim=(0, 0.040), ylabel="ROUGE-1 Recall", fmt=".4f")
    _divider(ax)
    ax.set_title("Cakupan Referensi — ROUGE-1 Recall", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge_recall.png")
    plt.close(fig)
    print("saved rouge_recall.png")


def chart_rouge2_precision():
    fig, ax = plt.subplots(figsize=(7, 4))
    _bar(ax, [0.3641, 0.3758, 0.3759, 0.3897, 0.4640], BAR_COLORS,
         ylim=(0.30, 0.52), ylabel="ROUGE-2 Precision")
    _divider(ax)
    ax.set_title("Kesesuaian Bigram — ROUGE-2 Precision", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge2_precision.png")
    plt.close(fig)
    print("saved rouge2_precision.png")


def chart_rouge2_recall():
    values = [0.0125, 0.0084, 0.0113, 0.0007, 0.0034]
    fig, ax = plt.subplots(figsize=(7, 4))
    _bar(ax, values, BAR_COLORS, ylim=(0, 0.016), ylabel="ROUGE-2 Recall", fmt=".4f")
    _divider(ax)
    ax.set_title("Cakupan Bigram Referensi — ROUGE-2 Recall", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "rouge2_recall.png")
    plt.close(fig)
    print("saved rouge2_recall.png")


def chart_mermaid():
    values = [92.31, 88.89, 100.0, 93.75, 92.0]
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = _bar(ax, values, BAR_COLORS, ylim=(80, 110), ylabel="Render Rate (%)", fmt=".1f")
    _divider(ax)
    ax.set_title("Keberhasilan Render Diagram — Mermaid", fontsize=12, pad=10)
    run3_bar = bars[2]
    fig.tight_layout()
    fig.savefig(OUT_DIR / "mermaid_render_rate.png")
    plt.close(fig)
    print("saved mermaid_render_rate.png")


def chart_grounding():
    runs = ["Run 1\n(24 konsep)", "Run 2\n(14 konsep)", "Run 3\n(19 konsep)"]
    gs = [0.5709, 0.5815, 0.578]
    gr = [0.8333, 0.7143, 0.8947]
    x = np.arange(len(runs))
    w = 0.35

    fig, ax = plt.subplots(figsize=(7, 4))
    b1 = ax.bar(x - w/2, gs, w, color=[COLORS["run1"], COLORS["run2"], COLORS["run3"]],
                zorder=3, edgecolor="white", linewidth=0.5, label="Grounding Score")
    b2 = ax.bar(x + w/2, gr, w,
                color=[COLORS["run1"] + "99", COLORS["run2"] + "99", COLORS["run3"] + "99"],
                zorder=3, edgecolor="white", linewidth=0.5, label="Groundedness Ratio",
                hatch="//")

    for bars, vals in [(b1, gs), (b2, gr)]:
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.012,
                f"{val:.3f}",
                ha="center", va="bottom", fontsize=9, color="#444",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(runs, fontsize=10)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Skor (0–1)", fontsize=10)
    ax.set_title("Grounding terhadap TOC CLRS — STUD Flow", fontsize=12, pad=10)
    ax.legend(fontsize=10, framealpha=0.5)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "grounding.png")
    plt.close(fig)
    print("saved grounding.png")


def chart_combined():
    fig = plt.figure(figsize=(14, 18))
    gs = fig.add_gridspec(4, 2, hspace=0.45, wspace=0.35)

    axes = [
        fig.add_subplot(gs[0, :]),   # (a) FKGL
        fig.add_subplot(gs[1, 0]),   # (b) ROUGE-1 Precision
        fig.add_subplot(gs[1, 1]),   # (c) ROUGE-1 Recall
        fig.add_subplot(gs[2, 0]),   # (d) ROUGE-2 Precision
        fig.add_subplot(gs[2, 1]),   # (e) ROUGE-2 Recall
        fig.add_subplot(gs[3, 0]),   # (f) Mermaid
        fig.add_subplot(gs[3, 1]),   # (g) Grounding
    ]

    def _bar_ax(ax, values, colors, ylim, ylabel, fmt=".3f", annotate=True):
        bars = ax.bar(X, values, color=colors, width=0.55, zorder=3, edgecolor="white", linewidth=0.5)
        ax.set_xticks(X)
        ax.set_xticklabels(LABELS, fontsize=9)
        ax.set_ylim(*ylim)
        ax.set_ylabel(ylabel, fontsize=9)
        ax.grid(True, axis="y", color="#E0E0E0", linewidth=0.7)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        if annotate:
            for bar, val in zip(bars, values):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + (ylim[1] - ylim[0]) * 0.012,
                    format(val, fmt),
                    ha="center", va="bottom", fontsize=8, color="#444",
                )
        return bars

    def _div(ax):
        ax.axvline(x=2.5, color="#CCCCCC", linewidth=1, linestyle="--", zorder=2)

    ax = axes[0]
    _bar_ax(ax, [11.445, 11.555, 11.071, 10.184, 10.498], BAR_COLORS,
            (9.5, 12.4), "FKGL", fmt=".2f")
    _div(ax)
    ax.set_title("(a) Keterbacaan Teks — FKGL", fontsize=11)

    ax = axes[1]
    _bar_ax(ax, [0.9156, 0.9128, 0.9141, 0.9349, 0.9368], BAR_COLORS,
            (0.88, 0.96), "ROUGE-1 Precision")
    _div(ax)
    ax.set_title("(b) ROUGE-1 Precision", fontsize=11)

    ax = axes[2]
    rv = [0.0314, 0.0203, 0.0274, 0.0016, 0.0068]
    rbars = _bar_ax(ax, rv, BAR_COLORS, (0, 0.040), "ROUGE-1 Recall", fmt=".4f")
    _div(ax)
    ax.set_title("(c) ROUGE-1 Recall", fontsize=11)
    ax.annotate("~16×\ndari ChatGPT",
                xy=(rbars[0].get_x() + rbars[0].get_width()/2, rv[0]),
                xytext=(1.5, 0.036),
                arrowprops=dict(arrowstyle="->", color="#534AB7", lw=1),
                fontsize=8, color="#534AB7", ha="center")

    ax = axes[3]
    _bar_ax(ax, [0.3641, 0.3758, 0.3759, 0.3897, 0.4640], BAR_COLORS,
            (0.30, 0.52), "ROUGE-2 Precision")
    _div(ax)
    ax.set_title("(d) ROUGE-2 Precision", fontsize=11)

    ax = axes[4]
    r2v = [0.0125, 0.0084, 0.0113, 0.0007, 0.0034]
    r2bars = _bar_ax(ax, r2v, BAR_COLORS, (0, 0.016), "ROUGE-2 Recall", fmt=".4f")
    _div(ax)
    ax.set_title("(e) ROUGE-2 Recall", fontsize=11)
    ax.annotate("~18×\ndari ChatGPT",
                xy=(r2bars[0].get_x() + r2bars[0].get_width()/2, r2v[0]),
                xytext=(1.5, 0.0145),
                arrowprops=dict(arrowstyle="->", color="#534AB7", lw=1),
                fontsize=8, color="#534AB7", ha="center")

    ax = axes[5]
    mv = [92.31, 88.89, 100.0, 93.75, 92.0]
    mbars = _bar_ax(ax, mv, BAR_COLORS, (80, 112), "Render Rate (%)", fmt=".1f")
    _div(ax)
    ax.set_title("(f) Mermaid Render Rate", fontsize=11)
    r3b = mbars[2]
    ax.annotate("100%",
                xy=(r3b.get_x() + r3b.get_width()/2, 100),
                xytext=(r3b.get_x() + r3b.get_width()/2, 108),
                arrowprops=dict(arrowstyle="->", color="#534AB7", lw=1),
                fontsize=9, color="#534AB7", ha="center", fontweight="bold")

    ax = axes[6]
    runs = ["Run 1", "Run 2", "Run 3"]
    gsc = [0.5709, 0.5815, 0.578]
    grc = [0.8333, 0.7143, 0.8947]
    xg = np.arange(3)
    w = 0.35
    gc = [COLORS["run1"], COLORS["run2"], COLORS["run3"]]
    gc_light = [c + "99" for c in gc]
    gb1 = ax.bar(xg - w/2, gsc, w, color=gc, zorder=3, edgecolor="white", linewidth=0.5, label="Grounding Score")
    gb2 = ax.bar(xg + w/2, grc, w, color=gc_light, zorder=3, edgecolor="white", linewidth=0.5,
                 label="Groundedness Ratio", hatch="//")
    for bars, vals in [(gb1, gsc), (gb2, grc)]:
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.012,
                    f"{val:.3f}", ha="center", va="bottom", fontsize=8, color="#444")
    ax.set_xticks(xg)
    ax.set_xticklabels(runs, fontsize=9)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Skor (0–1)", fontsize=9)
    ax.set_title("(g) Grounding — STUD Flow", fontsize=11)
    ax.legend(fontsize=8, framealpha=0.5)
    ax.grid(True, axis="y", color="#E0E0E0", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    legend_items = [
        mpatches.Patch(color=COLORS["run1"], label="STUD Flow — Run 1 (24 konsep)"),
        mpatches.Patch(color=COLORS["run2"], label="STUD Flow — Run 2 (14 konsep)"),
        mpatches.Patch(color=COLORS["run3"], label="STUD Flow — Run 3 (19 konsep)"),
        mpatches.Patch(color=COLORS["chatgpt"], label="Baseline — ChatGPT"),
        mpatches.Patch(color=COLORS["gemini"], label="Baseline — Gemini"),
    ]
    fig.legend(handles=legend_items, loc="lower center", ncol=5,
               fontsize=9, framealpha=0.5, bbox_to_anchor=(0.5, -0.01))

    fig.suptitle("Perbandingan Metrik Evaluasi Otomatis — STUD Flow vs Baseline Single-Pass",
                 fontsize=13, y=1.01)
    fig.savefig(OUT_DIR / "eval_combined.png", bbox_inches="tight")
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
