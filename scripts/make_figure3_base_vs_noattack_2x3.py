#!/usr/bin/env python3
"""
Run from the LuST root folder CMD:
    python scripts/make_figure3_base_vs_noattack_2x3.py

Input:
    results/all_runs_kpi_summary.csv

Output:
    results/figure3_base_vs_noattack
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


DEMAND_VALUES = [0.5, 1.0, 1.5]
DEMAND_LABELS = {
    0.5: "Demand 0.5 (low)",
    1.0: "Demand 1.0 (medium)",
    1.5: "Demand 1.5 (high)",
}
PEN_VALUES = [30, 50, 70]

METRICS = [
    ("completed_trips", "Completed Trips"),
    ("average_speed_mps", "Average Speed"),
    ("average_travel_time_s", "Average Travel Time"),
    ("average_delay_s", "Average Delay"),
    ("average_stops_per_completed_trip", "Average Stops/Trip"),
    ("risky_records_ttc_1p5_per_1000_records", "TTC < 1.5 s Risk Records"),
]


def pct_change(new_value: float, base_value: float) -> float:
    """Return percentage change from Base to No-Attack ACC."""
    if pd.isna(base_value) or base_value == 0:
        return float("nan")
    return 100.0 * (new_value - base_value) / base_value


def add_final_kpi_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add/standardize KPI columns if the raw CSV uses alternate names."""
    df = df.copy()

    aliases = {
        "completed_trips": "completed_vehicles",
        "average_speed_mps": "mean_speed_mps",
        "average_travel_time_s": "mean_travel_time_s",
        "average_delay_s": "mean_delay_s",
    }

    for final_col, alias_col in aliases.items():
        if final_col not in df.columns and alias_col in df.columns:
            df[final_col] = df[alias_col]

    numeric_cols = [
        "demand_scale",
        "total_acc_penetration_percent",
        "completed_trips",
        "sampled_vehicle_time_records",
        "total_stops_unique_events",
        "total_risky_records_ttc_1p5",
        "risky_records_ttc_1p5",
    ]

    for metric_col, _metric_label in METRICS:
        numeric_cols.append(metric_col)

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

    if "risky_records_ttc_1p5_per_1000_records" not in df.columns:
        for raw_col in ["total_risky_records_ttc_1p5", "risky_records_ttc_1p5"]:
            if raw_col in df.columns:
                df["risky_records_ttc_1p5_per_1000_records"] = (
                    1000.0 * df[raw_col] / denom_records
                )
                break

    missing_metrics = [col for col, _label in METRICS if col not in df.columns]
    if missing_metrics:
        raise KeyError("Missing KPI columns: " + ", ".join(missing_metrics))

    return df


def build_pct_change_table(master_csv: Path, outdir: Path) -> pd.DataFrame:
    """Build Base vs. No-Attack ACC percentage-change table."""
    outdir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(master_csv)
    df = add_final_kpi_columns(df)
    df = df[df["demand_scale"].isin(DEMAND_VALUES)].copy()

    base = df[df["scenario"].astype(str).str.lower() == "base"].copy()
    no_attack = df[df["scenario"].astype(str).str.lower() == "acc_no_attack"].copy()

    no_attack = no_attack[
        no_attack["total_acc_penetration_percent"].isin(PEN_VALUES)
    ].copy()

    if base.empty:
        raise ValueError("No Base scenario rows were found in the KPI summary CSV.")

    if no_attack.empty:
        raise ValueError("No acc_no_attack scenario rows were found in the KPI summary CSV.")

    base_by_demand = {
        float(row["demand_scale"]): row
        for _, row in base.iterrows()
    }

    rows = []

    for _, row in no_attack.sort_values(
        ["demand_scale", "total_acc_penetration_percent"]
    ).iterrows():
        demand = float(row["demand_scale"])
        penetration = int(row["total_acc_penetration_percent"])

        if demand not in base_by_demand:
            raise ValueError(f"No Base row found for demand scale {demand}.")

        base_row = base_by_demand[demand]

        output_row = {
            "Demand Scale": demand,
            "ACC Penetration (%)": penetration,
        }

        for metric_col, metric_label in METRICS:
            output_row[f"{metric_label} (% Change)"] = pct_change(
                float(row[metric_col]),
                float(base_row[metric_col]),
            )

        rows.append(output_row)

    pct_df = pd.DataFrame(rows).sort_values(
        ["Demand Scale", "ACC Penetration (%)"]
    )

    pct_cols = [col for col in pct_df.columns if col.endswith("(% Change)")]
    pct_df[pct_cols] = pct_df[pct_cols].round(2)

    pct_df.to_csv(outdir / "figure4_base_vs_noattack_pct_change.csv", index=False)
    return pct_df


def set_padded_ylim(ax, values: np.ndarray) -> None:
    """Set a readable y-axis range with padding."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]

    if values.size == 0:
        ax.set_ylim(-1, 1)
        return

    y_min = min(0.0, float(values.min()))
    y_max = max(0.0, float(values.max()))

    if y_max == y_min:
        y_max = y_min + 1.0

    span = y_max - y_min
    pad = 0.18 * span
    ax.set_ylim(y_min - pad, y_max + pad)


def make_figure4(pct_df: pd.DataFrame, outdir: Path, dpi: int = 300) -> Path:
    """Create the 2 x 3 Base vs. No-Attack ACC percentage-change figure."""
    fig, axes = plt.subplots(2, 3, figsize=(14.2, 8.8), sharex=True)
    axes = axes.ravel()

    panel_captions = [
        "(a) Change in completed trips",
        "(b) Change in average speed",
        "(c) Change in average travel time",
        "(d) Change in average delay",
        "(e) Change in average stops per trip",
        "(f) Change in TTC < 1.5 s risk records",
    ]

    for ax, panel_caption, (_metric_col, metric_label) in zip(
        axes, panel_captions, METRICS
    ):
        y_col = f"{metric_label} (% Change)"
        all_y_values = []

        for demand in DEMAND_VALUES:
            sub = pct_df[pct_df["Demand Scale"] == demand].sort_values(
                "ACC Penetration (%)"
            )

            if sub.empty:
                continue

            x = sub["ACC Penetration (%)"].to_numpy(dtype=float)
            y = sub[y_col].to_numpy(dtype=float)
            all_y_values.extend(y.tolist())

            ax.plot(
                x,
                y,
                marker="o",
                linewidth=1.8,
                markersize=5,
                label=DEMAND_LABELS.get(demand, f"Demand {demand}"),
            )

        ax.axhline(0, linewidth=0.9)

        # Axis names are bold.
        ax.set_xlabel("ACC penetration (%)", fontweight="bold")
        ax.set_ylabel("Change from Base (%)", fontweight="bold")

        ax.set_xticks(PEN_VALUES)
        ax.grid(True, alpha=0.35)
        set_padded_ylim(ax, np.array(all_y_values, dtype=float))

        # Subfigure label and caption together at the bottom, centered and bold.
        ax.text(
            0.5,
            -0.28,
            panel_caption,
            transform=ax.transAxes,
            ha="center",
            va="top",
            fontsize=12,
            fontweight="bold",
            clip_on=False,
        )

    handles, labels = axes[0].get_legend_handles_labels()

    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=len(DEMAND_VALUES),
        frameon=False,
        fontsize=10,
    )

    # No built-in overall title.
    # Add the main figure caption in LaTeX below the figure.
    fig.tight_layout(rect=[0.02, 0.12, 0.98, 0.98], w_pad=0.45, h_pad=2.3)

    fig_path = outdir / "Figure4_Base_vs_NoAttack_ACC_2x3.png"
    fig.savefig(fig_path, dpi=dpi, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)

    return fig_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create Figure 4: Base vs. No-Attack ACC percentage change."
    )

    parser.add_argument(
        "--master",
        default="results/all_runs_kpi_summary.csv",
        help="Path to all_runs_kpi_summary.csv. Default: results/all_runs_kpi_summary.csv",
    )

    parser.add_argument(
        "--outdir",
        default="results/figure4_base_vs_noattack",
        help="Output folder. Default: results/figure4_base_vs_noattack",
    )

    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Figure DPI. Default: 300",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    master = Path(args.master)
    outdir = Path(args.outdir)

    print("Creating Figure 4: Base vs. No-Attack ACC")
    print(f"Input CSV : {master}")
    print(f"Output dir: {outdir}")

    if not master.exists():
        raise FileNotFoundError(
            f"Could not find KPI summary file: {master}\n"
            "Run this script from the LuST root folder, or pass the CSV path manually:\n"
            "  python scripts/make_figure4_base_vs_noattack_2x3.py "
            "--master results/all_runs_kpi_summary.csv"
        )

    pct_df = build_pct_change_table(master, outdir)
    fig_path = make_figure4(pct_df, outdir, dpi=args.dpi)

    print("Created Figure 4 and supporting CSV:")
    print(outdir / "figure4_base_vs_noattack_pct_change.csv")
    print(fig_path)


if __name__ == "__main__":
    main()