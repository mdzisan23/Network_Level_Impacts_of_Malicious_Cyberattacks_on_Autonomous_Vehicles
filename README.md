# ACC FDI LuST Reproducibility Repository

This repository contains the simulation and analysis workflow for the paper:

**A Simulation-Based Assessment of Network-Level Impacts of Malicious Cyberattacks on Autonomous Vehicles**

The study evaluates network-level impacts of false data injection (FDI) attacks on adaptive cruise control (ACC) vehicles in mixed traffic using the Luxembourg SUMO Traffic (LuST) scenario and SUMO microscopic simulation.

## Overview

The workflow reproduces the paper's simulation matrix and figures:

- **Base scenario:** original LuST/SUMO vehicle behavior.
- **No-Attack ACC scenario:** selected passenger vehicles are externally controlled by an OVRV-based ACC controller without attack.
- **Attack scenarios:** the same total ACC penetration is maintained, but half of the ACC vehicles are compromised by FDI attacks on perceived spacing and relative speed.

The core matrix used in the manuscript contains **39 simulations**:

- 3 Base runs: demand scales 0.5, 1.0, and 1.5.
- 9 No-Attack ACC runs: 3 demand scales × 3 ACC penetration rates.
- 27 Attack runs: 3 demand scales × 3 ACC penetration rates × 3 attack cases.

## Repository structure

```

ACC_FDI_LuST_Reproducibility/
├── docs/                         # LuST documentation and reproducibility notes
├── misc/                         # LuST auxiliary files
├── scenario/                     # LuST network, route, and configuration files
├── scripts/                      # Simulation, batch-run, and plotting scripts
├── results/                      # KPI summary and generated outputs
├── SiouxFalls_GIS/               # Auxiliary Sioux Falls TNTP/GIS files from early network preparation
├── README.md
├── requirements.txt

```

## Requirements

Install the following before running the simulations:

1. **SUMO** with TraCI support.
2. **Python 3.9+**.
3. Python packages:

```bash
pip install -r requirements.txt
```

SUMO must be available from the command line. Verify using:

```bash
sumo --version
python -c "import traci; print('traci import OK')"
```

## Reproducing the simulation matrix

Run all commands from the repository root folder.

### 1. Optional: remove an old master KPI file

```bat
del results\all_runs_kpi_summary.csv
```

Use this only if you want to rerun the complete matrix from scratch. Rerunning the same run IDs without removing the master CSV may append duplicate rows.

### 2. Run the 39 simulation cases

```bat
scripts\run_final_matrix_39_cases.bat
```

This script executes the Base, No-Attack ACC, and three attack-case scenarios for the demand and penetration levels used in the manuscript.

### 3. Check the master KPI file

After completion, verify:

```text
results/all_runs_kpi_summary.csv
```

Expected number of rows: **39**.

## Generating figures

After the simulations finish, run:

```bat
scripts\run_final_plots.bat
```

The main plotting scripts are:

```text
scripts/plot_final_smooth_3d_surfaces.py
scripts/make_figure3_base_vs_noattack_2x3.py
scripts/make_figure4_operational_attack_severity_updated.py
scripts/make_figure5_case3_demand_penetration_composite.py
scripts/make_figure6_mobility_impacts_composite.py
scripts/make_figure8_surrogate_safety_composite.py
```

These scripts use `results/all_runs_kpi_summary.csv` and generate paper-ready visualizations under the `results/` directory.

## Main scripts

| Script | Purpose |
|---|---|
| `scripts/prepare_lust_run.py` | Prepares a scenario-specific LuST run folder with demand scaling and route/configuration files. |
| `scripts/run_lust_acc_attack.py` | Runs the SUMO/TraCI simulation, applies ACC control and FDI attacks, and writes KPI outputs. |
| `scripts/run_final_matrix_39_cases.bat` | Runs the complete 39-case matrix used in the manuscript. |
| `scripts/run_final_plots.bat` | Generates the main post-processing plots from the KPI summary file. |
| `scripts/plot_final_smooth_3d_surfaces.py` | Generates 3D KPI surface plots. |

## Data and outputs

The repository includes the LuST scenario files required to reproduce the simulations. Large generated SUMO outputs, such as per-run XML tripinfo and summary file.

The master KPI file is:

```text
results/all_runs_kpi_summary.csv
```

Each completed run also creates a run-specific folder under `results/`, including a local KPI summary, simulation logs, and optional vehicle-state outputs.

## Notes on Sioux Falls files

The folder `SiouxFalls_GIS/` contains auxiliary TNTP and GeoJSON files used during earlier network-preparation exploration. These files are retained for transparency but are not part of the final LuST-based simulation matrix reported in the manuscript.
