# Reproducibility notes

Run all simulation and plotting scripts from the repository root.

## Scenario matrix used in the manuscript

| Scenario family | Demand scales | ACC penetration | Attack cases | Runs |
|---|---:|---:|---:|---:|
| Base | 0.5, 1.0, 1.5 | 0% | none | 3 |
| No-Attack ACC | 0.5, 1.0, 1.5 | 30%, 50%, 70% | none | 9 |
| Attack | 0.5, 1.0, 1.5 | 30%, 50%, 70% | Case 1, Case 2, Case 3 | 27 |
| **Total** |  |  |  | **39** |

## Fixed seed

A fixed seed of 42 is used for demand scaling, vehicle-group assignment, and SUMO stochastic processes. The value itself has no behavioral interpretation; it is used only to ensure matched and reproducible scenario comparisons.

## Main command

```bat
scripts\run_final_matrix_39_cases.bat
```

## Generated master file

```text
results/all_runs_kpi_summary.csv
```

The expected row count is 39 after running the full manuscript matrix once.

## Important warning

If the same run IDs are executed more than once, the master KPI file may receive duplicate rows. Delete or archive `results/all_runs_kpi_summary.csv` before rerunning the full matrix from scratch.
