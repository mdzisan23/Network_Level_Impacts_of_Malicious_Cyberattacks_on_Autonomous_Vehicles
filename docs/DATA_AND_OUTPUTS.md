# Data and output files

## Required LuST inputs

The simulation uses files under `scenario/`, including:

- `scenario/lust.net.xml`
- `scenario/vtypes.add.xml`
- `scenario/busstops.add.xml`
- `scenario/e1detectors.add.xml`
- `scenario/lust.poly.xml`
- `scenario/tll.static.xml`
- `scenario/buslines.rou.xml`
- `scenario/transit.rou.xml`
- `scenario/DUERoutes/local.static.0.rou.xml`
- `scenario/DUERoutes/local.static.1.rou.xml`
- `scenario/DUERoutes/local.static.2.rou.xml`

## Generated outputs

Per-run outputs are written under `results/<run_id>/`. The master summary file is appended at:

```text
results/all_runs_kpi_summary.csv
```

Large XML outputs are intentionally ignored by Git to avoid exceeding repository size limits. Users can regenerate them by rerunning the simulation scripts.
