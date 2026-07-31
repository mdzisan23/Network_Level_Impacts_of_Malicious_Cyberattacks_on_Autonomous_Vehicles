#!/usr/bin/env python3

"""
Run from the LuST root folder CMD:
    python scripts/make_figure8_surrogate_safety_composite.py

Default input folder:
    results/final_3d_plots/scenario_comparison_bar3d

Default output folder:
    results/final_composite_figures

Output:
    Figure8_Surrogate_Safety_Impacts.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.image as mpimg


PANEL_FILES = [
    (
        "(a) Risk records for TTC < 1.5 s per 1,000 records",
        "scenario_comparison__ttc_1_5_s_risk_records_per_1000_records.png",
    ),
    (
        "(b) Safety-gap violations per 1000 completed trips",
        "scenario_comparison__safety_gap_violations_per_1000_completed_trips.png",
    ),
]


def find_image(input_dir: Path, filename: str) -> Path:
    """
    First checks the exact expected filename.
    Then performs a loose search in case the slug is slightly different.
    """
    exact_path = input_dir / filename

    if exact_path.exists():
        return exact_path

    metric_part = filename.replace(".png", "").replace("scenario_comparison__", "")
    candidates = sorted(input_dir.glob("scenario_comparison__*.png"))

    # Special fallback for TTC.
    if "ttc" in metric_part:
        for candidate in candidates:
            candidate_name = candidate.name.lower()
            if "ttc" in candidate_name and (
                "1_5" in candidate_name or "1p5" in candidate_name
            ):
                return candidate

    # Special fallback for safety-gap violations.
    if "safety_gap" in metric_part:
        for candidate in candidates:
            candidate_name = candidate.name.lower()
            if "safety" in candidate_name and "gap" in candidate_name:
                return candidate

    available = "\n".join([f"  - {p.name}" for p in candidates])

    raise FileNotFoundError(
        f"Could not find required image:\n"
        f"  Expected: {exact_path}\n\n"
        f"Available scenario_comparison images:\n{available}\n\n"
        f"Check the file names in your scenario_comparison_bar3d folder."
    )


def make_composite(input_dir: Path, outdir: Path, dpi: int = 300) -> Path:

    outdir.mkdir(parents=True, exist_ok=True)

    image_paths = []

    for _panel_caption, filename in PANEL_FILES:
        image_paths.append(find_image(input_dir, filename))

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 6.2))
    axes = axes.ravel()

    for ax, (panel_caption, _filename), image_path in zip(
        axes, PANEL_FILES, image_paths
    ):
        img = mpimg.imread(image_path)

        ax.imshow(img)
        ax.axis("off")

        # Subfigure label and caption together at the bottom,
        # centered and bold.
        ax.text(
            0.5,
            -0.06,
            panel_caption,
            transform=ax.transAxes,
            ha="center",
            va="top",
            fontsize=8,
            fontweight="bold",
            clip_on=False,
        )

    
    fig.subplots_adjust(
        left=0.02,
        right=0.985,
        top=0.98,
        bottom=0.13,
        wspace=0.02,
    )

    output_path = outdir / "Figure9_Surrogate_Safety_Impacts.png"

    fig.savefig(
        output_path,
        dpi=dpi,
        bbox_inches="tight",
        pad_inches=0.18,
        facecolor="white",
    )

    plt.close(fig)

    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Combine two scenario-comparison surrogate safety plots into Figure 9."
    )

    parser.add_argument(
        "--input_dir",
        default="results/final_3d_plots/scenario_comparison_bar3d",
        help="Folder containing individual scenario-comparison safety images.",
    )

    parser.add_argument(
        "--outdir",
        default="results/final_composite_figures",
        help="Output folder for the combined Figure 9.",
    )

    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Output figure DPI. Default: 300.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_dir = Path(args.input_dir)
    outdir = Path(args.outdir)

    print("Creating Figure 9 surrogate safety composite")
    print(f"Input folder : {input_dir}")
    print(f"Output folder: {outdir}")

    if not input_dir.exists():
        raise FileNotFoundError(
            f"Input folder not found: {input_dir}\n"
            "Run this script from the LuST root folder, or provide --input_dir manually."
        )

    output_path = make_composite(
        input_dir=input_dir,
        outdir=outdir,
        dpi=args.dpi,
    )

    print("Created:")
    print(output_path)


if __name__ == "__main__":
    main()