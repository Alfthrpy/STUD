"""Generate ablation study charts for thesis (4.3.6).

One PNG per metric. No arrow annotations.

Usage
-----
    python scripts/generate_ablation_charts.py
"""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

OUT_DIR = Path("output/evaluation/charts/ablation")
OUT_DIR.mkdir(parents=True, exist_ok=True)

C = {
    "extreme_left": "#534AB7",
    "middle": "#7F77DD",
    "extreme_right": "#AFA9EC",
    "single_pass": "#888780",
}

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

ARCH_LABELS = [
    "Extreme-Left\n(8 agen)",
    "Middle\n(3 agen)",
    "Extreme-Right\n(1 agen)"
]

ARCH_COLORS = [
    C["extreme_left"],
    C["middle"],
    C["extreme_right"]
]

ARCH_LEGEND = [
    mpatches.Patch(color=C["extreme_left"], label="Extreme-Left (8 agen)"),
    mpatches.Patch(color=C["middle"], label="Middle (3 agen)"),
    mpatches.Patch(color=C["extreme_right"], label="Extreme-Right (1 agen)"),
]

X3 = np.arange(3)

INTERNAL = {
    "fkgl": [12.86, 12.924, 12.784],
    "rouge1_ext": [0.0516, 0.0394, 0.0401],
    "rouge2_ext": [0.0238, 0.0194, 0.0189],
    "ground_ratio": [52.94, 100.0, 78.57],
    "mermaid": [81.25, 100.0, 88.89],
    "latency": [831.5, 432.9, 569.8],
    "tokens": [549254, 382283, 705508],
}

EXT_LABELS = [
    "Single-Pass\n(baseline)",
    "Middle\n(STUD Flow)"
]

EXT_COLORS = [
    C["single_pass"],
    C["middle"]
]

EXT_LEGEND = [
    mpatches.Patch(color=C["single_pass"], label="Single-Pass (baseline)"),
    mpatches.Patch(color=C["middle"], label="Middle (STUD Flow)"),
]

X2 = np.arange(2)

EXTERNAL = {
    "fkgl": [12.512, 12.924],
    "mermaid": [28.57, 100.0],
    "rouge1_ext": [0.0129, 0.0394],
    "rouge2_ext": [0.0066, 0.0194],
    "ground_ratio": [92.86, 100.0],
}


def _single(
    x,
    values,
    colors,
    ylim,
    ylabel,
    labels,
    legend,
    title,
    fname,
    fmt=".3f",
    hline=None,
    percent=False,
):
    # Convert 0–1 values to percentage
    display_values = [v * 100 for v in values] if percent else values

    fig, ax = plt.subplots(figsize=(6, 5))

    bars = ax.bar(
        x,
        display_values,
        color=colors,
        width=0.55,
        zorder=3,
        edgecolor="white",
        linewidth=0.5
    )

    ax.set_ylim(*ylim)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_title(title, fontsize=11, pad=10)

    span = ylim[1] - ylim[0]

    for bar, val in zip(bars, display_values):
        label = f"{val:.2f}%" if percent else format(val, fmt)

        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + span * 0.015,
            label,
            ha="center",
            va="bottom",
            fontsize=9,
            color="#444",
        )

    if hline is not None:
        ax.axhline(
            hline,
            color="#CCCCCC",
            linewidth=0.8,
            linestyle="--",
            zorder=1
        )

    ax.legend(
        handles=legend,
        fontsize=9,
        framealpha=0.4,
        loc="upper right"
    )

    fig.savefig(
        OUT_DIR / fname,
        bbox_inches="tight"
    )

    plt.close(fig)

    print(f"saved {fname}")


def charts_internal():

    _single(
        X3,
        INTERNAL["fkgl"],
        ARCH_COLORS,
        (12.5, 13.2),
        "Flesch–Kincaid Grade Level",
        ARCH_LABELS,
        ARCH_LEGEND,
        "Keterbacaan — FKGL",
        "internal_fkgl.png",
        fmt=".2f"
    )

    _single(
        X3,
        INTERNAL["rouge1_ext"],
        ARCH_COLORS,
        (0, 7),
        "ROUGE-1 F1 (%)",
        ARCH_LABELS,
        ARCH_LEGEND,
        "External ROUGE-1 F1 (vs Buku Referensi)",
        "internal_rouge1_ext.png",
        percent=True
    )

    _single(
        X3,
        INTERNAL["rouge2_ext"],
        ARCH_COLORS,
        (0, 3.2),
        "ROUGE-2 F1 (%)",
        ARCH_LABELS,
        ARCH_LEGEND,
        "External ROUGE-2 F1 (vs Buku Referensi)",
        "internal_rouge2_ext.png",
        percent=True
    )

    _single(
        X3,
        INTERNAL["ground_ratio"],
        ARCH_COLORS,
        (0, 120),
        "Groundedness Ratio (%)",
        ARCH_LABELS,
        ARCH_LEGEND,
        "Groundedness Ratio terhadap TOC",
        "internal_groundedness.png",
        fmt=".1f",
        hline=100
    )

    _single(
        X3,
        INTERNAL["mermaid"],
        ARCH_COLORS,
        (60, 115),
        "Render Rate (%)",
        ARCH_LABELS,
        ARCH_LEGEND,
        "Mermaid Render Rate",
        "internal_mermaid.png",
        fmt=".1f",
        hline=100
    )

    _single(
        X3,
        INTERNAL["latency"],
        ARCH_COLORS,
        (0, 1000),
        "Waktu (detik)",
        ARCH_LABELS,
        ARCH_LEGEND,
        "Latensi Eksekusi Total",
        "internal_latency.png",
        fmt=".0f"
    )

    tok_k = [t / 1000 for t in INTERNAL["tokens"]]

    _single(
        X3,
        tok_k,
        ARCH_COLORS,
        (0, 850),
        "Token (×1.000)",
        ARCH_LABELS,
        ARCH_LEGEND,
        "Konsumsi Token Total",
        "internal_tokens.png",
        fmt=".0f"
    )


def charts_external():

    _single(
        X2,
        EXTERNAL["fkgl"],
        EXT_COLORS,
        (11.5, 13.8),
        "FKGL",
        EXT_LABELS,
        EXT_LEGEND,
        "Keterbacaan — FKGL",
        "external_fkgl.png",
        fmt=".2f"
    )

    _single(
        X2,
        EXTERNAL["mermaid"],
        EXT_COLORS,
        (0, 125),
        "Render Rate (%)",
        EXT_LABELS,
        EXT_LEGEND,
        "Mermaid Render Rate",
        "external_mermaid.png",
        fmt=".1f",
        hline=100
    )

    _single(
        X2,
        EXTERNAL["rouge1_ext"],
        EXT_COLORS,
        (0, 5.5),
        "ROUGE-1 F1 (%)",
        EXT_LABELS,
        EXT_LEGEND,
        "External ROUGE-1 F1",
        "external_rouge1.png",
        percent=True
    )

    _single(
        X2,
        EXTERNAL["rouge2_ext"],
        EXT_COLORS,
        (0, 2.6),
        "ROUGE-2 F1 (%)",
        EXT_LABELS,
        EXT_LEGEND,
        "External ROUGE-2 F1",
        "external_rouge2.png",
        percent=True
    )

    _single(
        X2,
        EXTERNAL["ground_ratio"],
        EXT_COLORS,
        (0, 115),
        "Groundedness Ratio (%)",
        EXT_LABELS,
        EXT_LEGEND,
        "Groundedness Ratio terhadap TOC",
        "external_groundedness.png",
        fmt=".1f",
        hline=100
    )


if __name__ == "__main__":
    charts_internal()
    charts_external()
    print(f"\nChart tersimpan di {OUT_DIR.resolve()}")