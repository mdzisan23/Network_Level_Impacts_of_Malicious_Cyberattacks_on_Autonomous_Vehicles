# Scripts

Run scripts from the repository root.

## Primary reproduction scripts

```
prepare_lust_run.py
run_lust_acc_attack.py
run_final_matrix_39_cases.bat
run_final_plots.bat
```

## Figure-generation scripts

```
plot_final_smooth_3d_surfaces.py
make_figure4_base_vs_noattack_2x3.py
make_figure4_operational_attack_severity_updated.py
make_figure6_case3_demand_penetration_composite.py
make_figure7_mobility_impacts_composite.py
make_figure9_surrogate_safety_composite.py
```

## Recommended order

1. Run `run_final_matrix_39_cases.bat`.
2. Check `results/all_runs_kpi_summary.csv`.
3. Run `run_final_plots.bat`.
