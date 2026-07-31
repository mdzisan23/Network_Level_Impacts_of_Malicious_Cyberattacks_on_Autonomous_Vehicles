#!/usr/bin/env python3
"""
Run from the LuST root folder:
    python scripts/make_figure4_operational_attack_severity_updated.py

Default input:
    results/all_runs_kpi_summary.csv

Default output:
    results/figure4_operational_attack_severity
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


DEMAND_VALUES = [0.5, 1.0, 1.5]
PEN_VALUES = [30, 50, 70]
CASE_ORDER = ["Case 1", "Case 2", "Case 3"]

# Only operational mobility/stability metrics are used in this figure.
RAW_METRICS = [
    ("completed_trips", "Completed Trips"),
    ("average_speed_mps", "Average Speed"),
    ("average_travel_time_s", "Average Travel Time"),
    ("average_delay_s", "Average Delay"),
    ("average_stops_per_completed_trip", "Average Stops/Trip"),
]

# Harm-oriented conversion:
# Larger positive value = worse operational impact.
# Completed Trips and Average Speed: decrease is harmful, so multiply by -1.
# Travel Time, Delay, and Stops: increase is harmful, so multiply by +1.
HARM_METRICS = [
    ("Completed Trips", -1.0),
    ("Average Speed", -1.0),
    ("Average Travel Time", +1.0),
    ("Average Delay", +1.0),
    ("Average Stops/Trip", +1.0),
]

# Display labels used in the heatmap.
HEATMAP_COLUMNS = [
    "Completed\nTrips",
    "Average\nSpeed",
    "Average Travel\nTime",
    "Average\nDelay",
    "Average\nStops/Trip",
    "Aggregate\nOperational\nSeverity Score",
]


def pct_change(attack_value: float, no_attack_value: float) -> float:
    """Return percentage change from corresponding No-Attack ACC to Attack."""
    if pd.isna(no_attack_value) or no_attack_value == 0:
        return float("nan")
    return 100.0 * (attack_value - no_attack_value) / no_attack_value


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
        "total_stops_unique_events",
    ]

    for metric_col, _metric_label in RAW_METRICS:
        numeric_cols.append(metric_col)

    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "completed_trips" in df.columns:
        denom_trips = df["completed_trips"].replace({0: np.nan})
    else:
        denom_trips = np.nan

    if (
        "average_stops_per_completed_trip" not in df.columns
        and "total_stops_unique_events" in df.columns
    ):
        df["average_stops_per_completed_trip"] = (
            df["total_stops_unique_events"] / denom_trips
        )

    missing_metrics = [col for col, _label in RAW_METRICS if col not in df.columns]
    if missing_metrics:
        raise KeyError("Missing required KPI columns: " + ", ".join(missing_metrics))

    return df


def build_attack_pct_change_table(master_csv: Path, outdir: Path) -> pd.DataFrame:
    """Build cell-level percentage changes for Attack vs. No-Attack ACC."""
    outdir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(master_csv)
    df = add_final_kpi_columns(df)

    df = df[
        df["demand_scale"].isin(DEMAND_VALUES)
        & df["total_acc_penetration_percent"].isin(PEN_VALUES)
    ].copy()

    no_attack = df[df["scenario"].astype(str).str.lower() == "acc_no_attack"].copy()
    attacks = df[df["scenario"].astype(str).str.lower() == "attack"].copy()

    if no_attack.empty:
        raise ValueError("No acc_no_attack scenario rows were found in the KPI summary CSV.")

    if attacks.empty:
        raise ValueError("No attack scenario rows were found in the KPI summary CSV.")

    no_attack_lookup = {}
    for _, row in no_attack.iterrows():
        key = (
            float(row["demand_scale"]),
            int(row["total_acc_penetration_percent"]),
        )
        no_attack_lookup[key] = row

    case_label_lookup = {
        "case1": "Case 1",
        "case2": "Case 2",
        "case3": "Case 3",
    }

    rows = []

    for _, row in attacks.sort_values(
        ["attack_case", "demand_scale", "total_acc_penetration_percent"]
    ).iterrows():
        attack_case = str(row["attack_case"]).lower()

        if attack_case not in case_label_lookup:
            continue

        demand = float(row["demand_scale"])
        penetration = int(row["total_acc_penetration_percent"])
        key = (demand, penetration)

        if key not in no_attack_lookup:
            continue

        no_attack_row = no_attack_lookup[key]

        out_row = {
            "Attack Case": case_label_lookup[attack_case],
            "Demand Scale": demand,
            "ACC Penetration (%)": penetration,
        }

        for metric_col, metric_label in RAW_METRICS:
            out_row[f"{metric_label} (% Change)"] = pct_change(
                float(row[metric_col]),
                float(no_attack_row[metric_col]),
            )

        rows.append(out_row)

    pct_df = pd.DataFrame(rows).sort_values(
        ["Attack Case", "Demand Scale", "ACC Penetration (%)"]
    )

    pct_cols = [c for c in pct_df.columns if c.endswith("(% Change)")]
    pct_df[pct_cols] = pct_df[pct_cols].round(3)

    pct_df.to_csv(outdir / "figure4_attack_pct_change_by_cell.csv", index=False)
    return pct_df


def build_operational_summary_table(pct_df: pd.DataFrame, outdir: Path) -> pd.DataFrame:
    """Build mean, minimum, and maximum percentage changes by attack case."""
    rows = []

    for case_label in CASE_ORDER:
        sub = pct_df[pct_df["Attack Case"] == case_label]
        row = {"Attack Case": case_label}

        for _metric_col, metric_label in RAW_METRICS:
            col = f"{metric_label} (% Change)"
            row[f"{metric_label} Mean % Change"] = sub[col].mean()
            row[f"{metric_label} Min % Change"] = sub[col].min()
            row[f"{metric_label} Max % Change"] = sub[col].max()

        rows.append(row)

    summary = pd.DataFrame(rows)
    numeric_cols = summary.select_dtypes(include=["number"]).columns
    summary[numeric_cols] = summary[numeric_cols].round(3)

    summary.to_csv(outdir / "figure4_operational_summary_by_case.csv", index=False)
    return summary


def build_harm_summary(summary: pd.DataFrame, outdir: Path) -> pd.DataFrame:
    """Convert mean percentage changes into harm-oriented operational scores."""
    rows = []

    for case_label in CASE_ORDER:
        ordered = summary.set_index("Attack Case").loc[case_label]
        row = {"Attack Case": case_label}

        harm_values = []

        for metric_label, sign in HARM_METRICS:
            raw_mean = ordered[f"{metric_label} Mean % Change"]
            harm_score = sign * raw_mean
            row[f"{metric_label} Harm Score"] = harm_score
            harm_values.append(harm_score)

        row["Aggregate Operational Severity Score"] = float(np.nanmean(harm_values))
        rows.append(row)

    harm_summary = pd.DataFrame(rows)
    numeric_cols = harm_summary.select_dtypes(include=["number"]).columns
    harm_summary[numeric_cols] = harm_summary[numeric_cols].round(3)

    harm_summary.to_csv(outdir / "figure4_operational_harm_summary.csv", index=False)
    return harm_summary


def save_operational_heatmap(
    harm_summary: pd.DataFrame,
    outdir: Path,
    dpi: int = 300,
) -> Path:
    """Save one heatmap with the aggregate severity score as the final column."""
    metric_cols = [f"{label} Harm Score" for label, _sign in HARM_METRICS]
    all_cols = metric_cols + ["Aggregate Operational Severity Score"]

    ordered = harm_summary.set_index("Attack Case").loc[CASE_ORDER]
    data = ordered[all_cols].to_numpy(dtype=float)

    # Keep scale comparable across all values in the heatmap.
    finite = data[np.isfinite(data)]
    vmin = min(0.0, float(np.nanmin(finite))) if finite.size else 0.0
    vmax = max(1.0, float(np.nanmax(finite))) if finite.size else 1.0

    fig, ax = plt.subplots(figsize=(13.6, 4.6))
    im = ax.imshow(data, aspect="auto", cmap="YlOrRd", vmin=vmin, vmax=vmax)

    ax.set_xticks(np.arange(len(HEATMAP_COLUMNS)))
    ax.set_xticklabels(HEATMAP_COLUMNS, rotation=0, ha="center")
    ax.set_yticks(np.arange(len(CASE_ORDER)))
    ax.set_yticklabels(CASE_ORDER)

    # Only axis names are bold.
    ax.set_xlabel("Operational indicator", fontsize=16, fontweight="bold", labelpad=12)
    ax.set_ylabel("Attack case", fontsize=16, fontweight="bold", labelpad=12)

    # Tick labels are enlarged but not bold.
    ax.tick_params(axis="both", labelsize=12)

    # Add grid lines around cells for readability.
    ax.set_xticks(np.arange(-0.5, data.shape[1], 1), minor=True)
    ax.set_yticks(np.arange(-0.5, data.shape[0], 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=1.5)
    ax.tick_params(which="minor", bottom=False, left=False)

    # Add a stronger separator before the aggregate score column.
    ax.axvline(data.shape[1] - 1.5, color="black", linewidth=2.0)

    # Values inside the heatmap remain bold.
    threshold = vmin + 0.62 * (vmax - vmin)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            value = data[i, j]

            if not np.isfinite(value):
                text_value = "NA"
                text_color = "black"
            else:
                text_value = f"{value:.1f}"
                text_color = "white" if value >= threshold else "black"

            ax.text(
                j,
                i,
                text_value,
                ha="center",
                va="center",
                fontsize=14,
                fontweight="bold",
                color=text_color,
            )

    # Colorbar with only 0, 20, and 40 ticks.
    cbar = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.025)
    cbar.set_label(
        "Harm-oriented mean % change",
        rotation=90,
        fontsize=14,
        fontweight="bold",
        labelpad=12,
    )
    cbar.set_ticks([0, 20, 40])
    cbar.ax.tick_params(labelsize=12)


    fig.subplots_adjust(left=0.08, right=0.955, bottom=0.24, top=0.98)

    out_path = outdir / "Figure4_Overall_Operational_Attack_Severity.png"
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)

    return out_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create revised operational severity heatmap with aggregate severity "
            "score as final column."
        )
    )

    parser.add_argument(
        "--master",
        default="results/all_runs_kpi_summary.csv",
        help="Path to all_runs_kpi_summary.csv. Default: results/all_runs_kpi_summary.csv",
    )

    parser.add_argument(
        "--outdir",
        default="results/figure4_operational_attack_severity",
        help="Output folder. Default: results/figure4_operational_attack_severity",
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

    print("Creating revised operational attack severity heatmap")
    print(f"Input CSV : {master}")
    print(f"Output dir: {outdir}")

    if not master.exists():
        raise FileNotFoundError(
            f"Could not find KPI summary file: {master}\n"
            "Run this script from the LuST root folder, or pass the CSV path manually:\n"
            "  python scripts/make_figure4_operational_attack_severity_updated.py "
            "--master results/all_runs_kpi_summary.csv"
        )

    pct_df = build_attack_pct_change_table(master, outdir)
    summary = build_operational_summary_table(pct_df, outdir)
    harm_summary = build_harm_summary(summary, outdir)
    figure_path = save_operational_heatmap(harm_summary, outdir, dpi=args.dpi)

    print("Created outputs:")
    print(outdir / "figure4_attack_pct_change_by_cell.csv")
    print(outdir / "figure4_operational_summary_by_case.csv")
    print(outdir / "figure4_operational_harm_summary.csv")
    print(figure_path)


if __name__ == "__main__":
    main()