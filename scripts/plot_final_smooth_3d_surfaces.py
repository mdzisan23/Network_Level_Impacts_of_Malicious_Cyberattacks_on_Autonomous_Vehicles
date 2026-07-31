#!/usr/bin/env python3
"""
Run from the LuST root folder, for example:

    python scripts\plot_final_smooth_3d_surfaces.py --master results\all_runs_kpi_summary.csv --outdir results\final_3d_plots_no_points_v2
"""

from __future__ import annotations

import argparse
import re
import textwrap
import warnings
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

try:
    from scipy.interpolate import RectBivariateSpline

    HAVE_SCIPY = True
except Exception:
    HAVE_SCIPY = False


# Fixed plotting and study settings
DEMAND_VALUES = [0.5, 1.0, 1.5]
PEN_VALUES = [30, 50, 70]

SCENARIOS: List[Tuple[str, str, str, str]] = [
    ("acc_no_attack", "none", "No Attack", "no_attack"),
    ("attack", "case1", "Case 1", "case1"),
    ("attack", "case2", "Case 2", "case2"),
    ("attack", "case3", "Case 3", "case3"),
]

SCENARIO_LABELS = [scenario[2] for scenario in SCENARIOS]

# Scenario-comparison 3D bar.
SCENARIO_COLORS: Dict[str, str] = {
    "No Attack": "#32CD32",
    "Case 1": "#ffff4C",
    "Case 2": "#ff6600",
    "Case 3": "#2A0001",
}

# Individual scenario bar plots.
DEMAND_COLORS: Dict[float, str] = {
    0.5: "#2ca02c",
    1.0: "#f1c40f",
    1.5: "#d62728",
}

SURFACE_CMAP = "viridis"

KPI_INFO: List[Tuple[str, str]] = [
    ("completed_trips", "Completed Trips"),
    ("average_speed_mps", "Average Speed (m/s)"),
    ("average_travel_time_s", "Average Travel Time (s/trip)"),
    ("average_delay_s", "Average Delay (s/trip)"),
    ("average_stops_per_completed_trip", "Average Stops per Completed Trip"),
    ("teleports_per_1000_completed_trips", "Teleports per 1000 Completed Trips"),
    (
        "collisions_per_1000_completed_trips",
        "Safety-Gap Violations per 1000 Completed Trips",
    ),
    (
        "risky_records_ttc_1p5_per_1000_records",
        "TTC < 1.5 s Risk Records per 1000 Records",
    ),
    (
        "risky_records_ttc_2p0_per_1000_records",
        "TTC < 2.0 s Risk Records per 1000 Records",
    ),
    (
        "risky_records_ttc_3p0_per_1000_records",
        "TTC < 3.0 s Risk Records per 1000 Records",
    ),
]



# Data helpers



def slugify(text: str) -> str:
    """Convert a title/label into a safe file-name slug."""
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def ensure_dirs(outdir: Path) -> Dict[str, Path]:
    """Create output folders and return their paths."""
    dirs = {
        "dp_surface": outdir / "demand_penetration_surface",
        "dp_bar3d": outdir / "demand_penetration_bar3d",
        "scenario_surface": outdir / "scenario_comparison_surface",
        "scenario_bar3d": outdir / "scenario_comparison_bar3d",
    }

    for directory in dirs.values():
        directory.mkdir(parents=True, exist_ok=True)

    return dirs


def add_final_kpi_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add/standardize final KPI columns if the raw CSV uses alternate names."""
    df = df.copy()

    if "completed_trips" not in df.columns and "completed_vehicles" in df.columns:
        df["completed_trips"] = df["completed_vehicles"]

    if "average_speed_mps" not in df.columns and "mean_speed_mps" in df.columns:
        df["average_speed_mps"] = df["mean_speed_mps"]

    if "average_travel_time_s" not in df.columns and "mean_travel_time_s" in df.columns:
        df["average_travel_time_s"] = df["mean_travel_time_s"]

    if "average_delay_s" not in df.columns and "mean_delay_s" in df.columns:
        df["average_delay_s"] = df["mean_delay_s"]

    numeric_cols = [
        "demand_scale",
        "total_acc_penetration_percent",
        "completed_trips",
        "sampled_vehicle_time_records",
        "total_stops_unique_events",
        "teleport_count",
        "collision_count",
        "total_risky_records_ttc_1p5",
        "total_risky_records_ttc_2p0",
        "total_risky_records_ttc_3p0",
        "risky_records_ttc_1p5",
        "risky_records_ttc_2p0",
        "risky_records_ttc_3p0",
    ]

    for kpi_col, _ in KPI_INFO:
        numeric_cols.append(kpi_col)

    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    denom_trips = (
        df["completed_trips"].replace({0: np.nan})
        if "completed_trips" in df.columns
        else np.nan
    )

    denom_records = (
        df["sampled_vehicle_time_records"].replace({0: np.nan})
        if "sampled_vehicle_time_records" in df.columns
        else np.nan
    )

    if (
        "average_stops_per_completed_trip" not in df.columns
        and "total_stops_unique_events" in df.columns
    ):
        df["average_stops_per_completed_trip"] = (
            df["total_stops_unique_events"] / denom_trips
        )

    if "teleports_per_1000_completed_trips" not in df.columns and "teleport_count" in df.columns:
        df["teleports_per_1000_completed_trips"] = (
            1000 * df["teleport_count"] / denom_trips
        )

    if "collisions_per_1000_completed_trips" not in df.columns and "collision_count" in df.columns:
        df["collisions_per_1000_completed_trips"] = (
            1000 * df["collision_count"] / denom_trips
        )

    raw_ttc_aliases = {
        "1p5": ["total_risky_records_ttc_1p5", "risky_records_ttc_1p5"],
        "2p0": ["total_risky_records_ttc_2p0", "risky_records_ttc_2p0"],
        "3p0": ["total_risky_records_ttc_3p0", "risky_records_ttc_3p0"],
    }

    for threshold, raw_cols in raw_ttc_aliases.items():
        rate_col = f"risky_records_ttc_{threshold}_per_1000_records"

        if rate_col in df.columns:
            continue

        for raw_col in raw_cols:
            if raw_col in df.columns:
                df[rate_col] = 1000 * df[raw_col] / denom_records
                break

    return df


def load_final_df(path: Path) -> pd.DataFrame:
    """Load KPI CSV and keep only No Attack + attack scenarios."""
    df = pd.read_csv(path)
    df = add_final_kpi_columns(df)

    # Exclude Base from these 3D plots.
    df = df[df["scenario"].astype(str).str.lower() != "base"].copy()

    def scenario_label(row: pd.Series) -> str | None:
        scenario = str(row["scenario"]).lower()
        attack_case = str(row["attack_case"]).lower()

        if scenario == "acc_no_attack":
            return "No Attack"

        if scenario == "attack" and attack_case == "case1":
            return "Case 1"

        if scenario == "attack" and attack_case == "case2":
            return "Case 2"

        if scenario == "attack" and attack_case == "case3":
            return "Case 3"

        return None

    df["scenario_label"] = df.apply(scenario_label, axis=1)
    df = df[df["scenario_label"].notna()].copy()

    df["demand_scale"] = pd.to_numeric(df["demand_scale"], errors="coerce")
    df["total_acc_penetration_percent"] = pd.to_numeric(
        df["total_acc_penetration_percent"],
        errors="coerce",
    )

    return df


def complete_grid(df: pd.DataFrame, scenario_label: str, kpi: str) -> np.ndarray:
    """Return KPI grid with rows = penetration and columns = demand."""
    sub = df[df["scenario_label"] == scenario_label]

    pivot = sub.pivot_table(
        index="total_acc_penetration_percent",
        columns="demand_scale",
        values=kpi,
        aggfunc="mean",
    ).reindex(index=PEN_VALUES, columns=DEMAND_VALUES)

    if pivot.isna().any().any():
        raise ValueError(
            f"Incomplete grid for {scenario_label} / {kpi}. Missing cells:\n{pivot}"
        )

    return pivot.to_numpy(dtype=float)


def smooth_surface_from_grid(Z: np.ndarray, n: int = 80) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create a smooth 3D surface from the 3x3 KPI grid."""
    x = np.array(DEMAND_VALUES, dtype=float)
    y = np.array(PEN_VALUES, dtype=float)

    xi = np.linspace(min(DEMAND_VALUES), max(DEMAND_VALUES), n)
    yi = np.linspace(min(PEN_VALUES), max(PEN_VALUES), n)

    Xs, Ys = np.meshgrid(xi, yi)

    if HAVE_SCIPY:
        try:
            spline = RectBivariateSpline(y, x, Z, kx=2, ky=2)
            Zs = spline(yi, xi)
            return Xs, Ys, Zs
        except Exception:
            pass

    # Fallback: simple two-stage linear interpolation.
    temp = np.vstack([np.interp(yi, y, Z[:, j]) for j in range(Z.shape[1])]).T
    Zs = np.vstack([np.interp(xi, x, temp[i, :]) for i in range(temp.shape[0])])

    return Xs, Ys, Zs


def z_bounds_for_kpi(df: pd.DataFrame, kpi: str, force_zero: bool = False) -> Tuple[float, float]:
    """Return z-axis bounds for a KPI."""
    vals = pd.to_numeric(df[kpi], errors="coerce").dropna().to_numpy(dtype=float)

    zmin = float(vals.min())
    zmax = float(vals.max())

    if force_zero:
        zmin = 0.0

    if zmax == zmin:
        zmax = zmin + 1.0

    pad = 0.08 * (zmax - zmin)
    return zmin, zmax + pad


def color_norm_for_kpi(df: pd.DataFrame, kpi: str) -> Normalize:
    """Return same color normalization per KPI across all scenarios."""
    vals = pd.to_numeric(df[kpi], errors="coerce").dropna().to_numpy(dtype=float)

    vmin = float(vals.min())
    vmax = float(vals.max())

    if vmax == vmin:
        vmax = vmin + 1.0

    return Normalize(vmin=vmin, vmax=vmax)


# Plot styling helpers



def add_colorbar(fig: plt.Figure, ax: Axes3D, norm: Normalize, label: str):
    """Add heatmap-style color scale beside a 3D surface plot."""
    mappable = ScalarMappable(norm=norm, cmap=SURFACE_CMAP)
    mappable.set_array([])

    cbar = fig.colorbar(
        mappable,
        ax=ax,
        shrink=0.62,
        aspect=18,
        pad=0.10,
    )

    cbar.set_label(label, fontsize=9, fontweight="bold", labelpad=10)
    cbar.ax.tick_params(labelsize=8)

    return cbar


def setup_3d_axes(
    ax: Axes3D,
    zlabel: str,
    title: str,
    zlim: Tuple[float, float],
    categorical: bool = False,
) -> None:
    """Apply consistent axis labels, ticks, angle, limits, and bottom caption."""
    # ax.set_title(title, fontsize=12, pad=22)

    
    ax.set_xlabel("Demand Scale", fontsize=10, fontweight="bold", labelpad=10)
    ax.set_ylabel("ACC Penetration Rate (%)", fontsize=10, fontweight="bold", labelpad=10)
    ax.set_zlabel(zlabel, fontsize=10, fontweight="bold", labelpad=8)

    if categorical:
        ax.set_xticks([0, 1, 2])
        ax.set_xticklabels([str(value) for value in DEMAND_VALUES], fontsize=9)

        ax.set_yticks([0, 1, 2])
        ax.set_yticklabels([str(value) for value in PEN_VALUES], fontsize=9)

        ax.set_xlim(-0.55, 2.55)
        ax.set_ylim(-0.55, 2.55)
    else:
        ax.set_xticks(DEMAND_VALUES)
        ax.set_xticklabels([str(value) for value in DEMAND_VALUES], fontsize=9)

        ax.set_yticks(PEN_VALUES)
        ax.set_yticklabels([str(value) for value in PEN_VALUES], fontsize=9)

        ax.set_xlim(0.42, 1.58)
        ax.set_ylim(24, 76)

    ax.set_zlim(*zlim)

    ax.tick_params(axis="x", labelsize=9, pad=2)
    ax.tick_params(axis="y", labelsize=9, pad=2)
    ax.tick_params(axis="z", labelsize=9, pad=4)

    ax.view_init(elev=35, azim=-25)
    ax.set_proj_type("ortho")

    try:
        ax.set_box_aspect((1.25, 1.10, 0.85))
    except Exception:
        pass

    ax.grid(True, alpha=0.30)

    # Caption below the plot: centered and bold.
    caption = textwrap.fill(title, width=62)
    ax.text2D(
        0.5,
        -0.14,
        caption,
        transform=ax.transAxes,
        ha="center",
        va="top",
        fontsize=11,
        fontweight="bold",
    )

def save_fig(fig: plt.Figure, out_path: Path, dpi: int) -> None:
    """Save a figure with enough padding for labels and colorbars."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fig.subplots_adjust(left=0.04, right=0.84, top=0.94, bottom=0.26)

    fig.savefig(
        out_path,
        dpi=dpi,
        bbox_inches="tight",
        pad_inches=0.55,
        facecolor="white",
    )

    plt.close(fig)
    print(f"Saved: {out_path}")



# Plot functions



def plot_single_scenario_surface(
    df: pd.DataFrame,
    kpi: str,
    label: str,
    scenario_label: str,
    out_dir: Path,
    dpi: int,
) -> None:
    """Create an individual scenario 3D surface with viridis heatmap colorbar."""
    Z = complete_grid(df, scenario_label, kpi)
    Xs, Ys, Zs = smooth_surface_from_grid(Z)

    fig = plt.figure(figsize=(10.8, 8.0))
    ax = fig.add_subplot(111, projection="3d")

    zlim = z_bounds_for_kpi(df, kpi, force_zero=False)
    norm = color_norm_for_kpi(df, kpi)

    ax.plot_surface(
        Xs,
        Ys,
        Zs,
        cmap=SURFACE_CMAP,
        norm=norm,
        alpha=0.92,
        linewidth=0,
        antialiased=True,
        shade=False,
    )


    setup_3d_axes(
        ax=ax,
        zlabel=label,
        title=f"{scenario_label}: {label}",
        zlim=zlim,
        categorical=False,
    )

    add_colorbar(fig, ax, norm, label)


    save_fig(fig, out_dir / f"{slugify(scenario_label)}__{slugify(label)}.png", dpi)


def plot_single_scenario_bar(
    df: pd.DataFrame,
    kpi: str,
    label: str,
    scenario_label: str,
    out_dir: Path,
    dpi: int,
) -> None:
    """Create individual scenario 3D bar graph colored by demand scale."""
    Z = complete_grid(df, scenario_label, kpi)

    fig = plt.figure(figsize=(10.5, 8.0))
    ax = fig.add_subplot(111, projection="3d")

    zlim = z_bounds_for_kpi(df, kpi, force_zero=True)

    dx = 0.18
    dy = 0.18

    for ix, demand in enumerate(DEMAND_VALUES):
        for iy, _pen in enumerate(PEN_VALUES):
            ax.bar3d(
                ix - dx / 2,
                iy - dy / 2,
                0,
                dx,
                dy,
                Z[iy, ix],
                color=DEMAND_COLORS[demand],
                edgecolor="black",
                linewidth=0.35,
                alpha=0.86,
                shade=True,
            )

    setup_3d_axes(
        ax=ax,
        zlabel=label,
        title=f"{scenario_label}: {label}",
        zlim=zlim,
        categorical=True,
    )

    handles = [
        Patch(facecolor=DEMAND_COLORS[demand], label=f"Demand {demand}")
        for demand in DEMAND_VALUES
    ]

    ax.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.01, 0.98),
        fontsize=8,
        framealpha=0.9,
    )

    save_fig(fig, out_dir / f"{slugify(scenario_label)}__{slugify(label)}.png", dpi)


def plot_comparison_surface(
    df: pd.DataFrame,
    kpi: str,
    label: str,
    out_dir: Path,
    dpi: int,
) -> None:
    
    fig = plt.figure(figsize=(11.2, 8.2))
    ax = fig.add_subplot(111, projection="3d")

    zlim = z_bounds_for_kpi(df, kpi, force_zero=False)
    norm = color_norm_for_kpi(df, kpi)

    handles = []

    for scenario_label in SCENARIO_LABELS:
        Z = complete_grid(df, scenario_label, kpi)
        Xs, Ys, Zs = smooth_surface_from_grid(Z)
        ax.plot_surface(
            Xs,
            Ys,
            Zs,
            cmap=SURFACE_CMAP,
            norm=norm,
            alpha=0.36,
            linewidth=0,
            antialiased=True,
            shade=False,
        )

        ax.plot_wireframe(
            Xs,
            Ys,
            Zs,
            rstride=12,
            cstride=12,
            color=SCENARIO_COLORS[scenario_label],
            linewidth=0.35,
            alpha=0.75,
        )

        handles.append(
            Line2D(
                [0],
                [0],
                color=SCENARIO_COLORS[scenario_label],
                linewidth=1.4,
                label=scenario_label,
            )
        )

    setup_3d_axes(
        ax=ax,
        zlabel=label,
        title=f"Scenario Comparison: {label}",
        zlim=zlim,
        categorical=False,
    )

    add_colorbar(fig, ax, norm, label)

    ax.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.01, 0.98),
        fontsize=8,
        framealpha=0.9,
    )

    save_fig(fig, out_dir / f"scenario_comparison__{slugify(label)}.png", dpi)


def plot_comparison_bar(
    df: pd.DataFrame,
    kpi: str,
    label: str,
    out_dir: Path,
    dpi: int,
) -> None:
    """Create scenario comparison 3D bar graph"""
    fig = plt.figure(figsize=(11.0, 8.2))
    ax = fig.add_subplot(111, projection="3d")

    zlim = z_bounds_for_kpi(df, kpi, force_zero=True)

    dx = 0.10
    dy = 0.10

    offsets = {
        "No Attack": (-0.16, -0.16),
        "Case 1": (0.04, -0.16),
        "Case 2": (-0.16, 0.04),
        "Case 3": (0.04, 0.04),
    }

    for ix, demand in enumerate(DEMAND_VALUES):
        for iy, pen in enumerate(PEN_VALUES):
            for scenario_label in SCENARIO_LABELS:
                val = df.loc[
                    (df["scenario_label"] == scenario_label)
                    & (np.isclose(df["demand_scale"], demand))
                    & (np.isclose(df["total_acc_penetration_percent"], pen)),
                    kpi,
                ]

                if val.empty or pd.isna(val.iloc[0]):
                    continue

                x_offset, y_offset = offsets[scenario_label]

                ax.bar3d(
                    ix + x_offset,
                    iy + y_offset,
                    0,
                    dx,
                    dy,
                    float(val.iloc[0]),
                    color=SCENARIO_COLORS[scenario_label],
                    edgecolor="black",
                    linewidth=0.30,
                    alpha=0.90,
                    shade=True,
                )

    setup_3d_axes(
        ax=ax,
        zlabel=label,
        title=f"Scenario Comparison: {label}",
        zlim=zlim,
        categorical=True,
    )

    handles = [
        Patch(facecolor=SCENARIO_COLORS[label], edgecolor="black", label=label)
        for label in SCENARIO_LABELS
    ]

    ax.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.01, 0.98),
        fontsize=8,
        framealpha=0.9,
    )

    save_fig(fig, out_dir / f"scenario_comparison__{slugify(label)}.png", dpi)


# Main entry point



def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate final 3D KPI plots with heatmap surface colorbars."
    )

    parser.add_argument(
        "--master",
        required=True,
        help="Path to all_runs_kpi_summary.csv",
    )

    parser.add_argument(
        "--outdir",
        default="results/final_3d_plots",
        help="Output folder",
    )

    parser.add_argument(
        "--dpi",
        type=int,
        default=220,
        help="Output DPI",
    )

    parser.add_argument(
        "--kpis",
        nargs="*",
        default=None,
        help="Optional KPI column names to plot",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    master = Path(args.master)
    outdir = Path(args.outdir)

    dirs = ensure_dirs(outdir)
    df = load_final_df(master)

    kpi_info = KPI_INFO

    if args.kpis:
        requested = set(args.kpis)
        kpi_info = [(kpi, label) for kpi, label in KPI_INFO if kpi in requested]

        missing = requested - {kpi for kpi, _label in KPI_INFO}
        if missing:
            print(f"WARNING: requested KPI(s) not recognized: {sorted(missing)}")

    kpi_info = [(kpi, label) for kpi, label in kpi_info if kpi in df.columns]

    if not kpi_info:
        raise ValueError("No valid KPI columns found to plot.")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        for kpi, label in kpi_info:
            for scenario_label in SCENARIO_LABELS:
                plot_single_scenario_surface(
                    df=df,
                    kpi=kpi,
                    label=label,
                    scenario_label=scenario_label,
                    out_dir=dirs["dp_surface"],
                    dpi=args.dpi,
                )

                plot_single_scenario_bar(
                    df=df,
                    kpi=kpi,
                    label=label,
                    scenario_label=scenario_label,
                    out_dir=dirs["dp_bar3d"],
                    dpi=args.dpi,
                )

            plot_comparison_surface(
                df=df,
                kpi=kpi,
                label=label,
                out_dir=dirs["scenario_surface"],
                dpi=args.dpi,
            )

            plot_comparison_bar(
                df=df,
                kpi=kpi,
                label=label,
                out_dir=dirs["scenario_bar3d"],
                dpi=args.dpi,
            )

    print(f"Done. Final 3D plots saved under: {outdir}")


if __name__ == "__main__":
    main()