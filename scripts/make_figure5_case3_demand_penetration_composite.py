#!/usr/bin/env python3

"""
Run from the LuST root folder CMD:
    python scripts/make_figure5_case3_demand_penetration_composite.py

Default input folder:
    results/final_3d_plots/demand_penetration_surface

Default output folder:
    results/final_composite_figures
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.image as mpimg


PANEL_FILES = [
    (
        "(a) Completed trips",
        "case_3__completed_trips.png",
    ),
    (
        "(b) Average speed",
        "case_3__average_speed_m_s.png",
    ),
    (
        "(c) Average travel time",
        "case_3__average_travel_time_s_trip.png",
    ),
    (
        "(d) Average delay",
        "case_3__average_delay_s_trip.png",
    ),
    (
        "(e) Average stops per trip",
        "case_3__average_stops_per_completed_trip.png",
    ),
    (
        "(f) TTC < 1.5 s risk records",
        "case_3__ttc_1_5_s_risk_records_per_1000_records.png",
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

    # Loose fallback search using important filename tokens.
    stem_tokens = [
        token
        for token in filename.replace(".png", "").split("__")[-1].split("_")
        if token not in {"s", "trip", "per", "1000"}
    ]

    candidates = sorted(input_dir.glob("case_3__*.png"))

    for candidate in candidates:
        candidate_name = candidate.name.lower()

        if all(token.lower() in candidate_name for token in stem_tokens[:3]):
            return candidate

    raise FileNotFoundError(
        f"Could not find required image:\n"
        f"  Expected: {exact_path}\n"
        f"Check the file name in your demand_penetration_surface folder."
    )


def make_composite(input_dir: Path, outdir: Path, dpi: int = 300) -> Path:
    """
    Create the 2 x 3 composite figure.

    The panel caption is placed below each panel, centered and bold.
    """
    outdir.mkdir(parents=True, exist_ok=True)

    image_paths = []

    for _panel_caption, filename in PANEL_FILES:
        image_paths.append(find_image(input_dir, filename))

    fig, axes = plt.subplots(2, 3, figsize=(17.5, 10.4))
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
            -0.055,
            panel_caption,
            transform=ax.transAxes,
            ha="center",
            va="top",
            fontsize=13,
            fontweight="bold",
            clip_on=False,
        )

    
    fig.tight_layout(
        rect=[0.01, 0.04, 0.99, 0.99],
        w_pad=0.35,
        h_pad=1.65,
    )

    output_path = outdir / "Figure6_Case3_Demand_Penetration_Effects.png"

    fig.savefig(
        output_path,
        dpi=dpi,
        bbox_inches="tight",
        pad_inches=0.22,
        facecolor="white",
    )

    plt.close(fig)

    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Combine six Case 3 demand-penetration surface plots into Figure 6."
    )

    parser.add_argument(
        "--input_dir",
        default="results/final_3d_plots/demand_penetration_surface",
        help="Folder containing individual Case 3 demand-penetration surface images.",
    )

    parser.add_argument(
        "--outdir",
        default="results/final_composite_figures",
        help="Output folder for the combined Figure 6.",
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

    print("Creating Figure 6 composite")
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