@echo off
setlocal enabledelayedexpansion

REM Final 39-run matrix with default LuST HDVs in all scenarios.
REM Demand scale: 0.5, 1.0, 1.5
REM Penetration: 30, 50, 70
REM Attack cases: case1, case2, case3

set LUST_ROOT=.
set SEED=42
set BEGIN=25200
set KPI_START=27000
set END=30600
set STEP=1

REM Base cases: 3 runs, no penetration dimension
for %%D in (0.50 1.00 1.50) do (
    set DVAL=%%D
    set DID=!DVAL:.=p!
    set RUNID=demand_!DID!_pen_0_base_seed%SEED%
    echo =====================================================
    echo Preparing !RUNID!
    echo =====================================================
    python scripts\prepare_lust_run.py --lust-root %LUST_ROOT% --run-id !RUNID! --demand-scale %%D --seed %SEED% --begin %BEGIN% --end %END% --step-length %STEP%
    echo =====================================================
    echo Running !RUNID!
    echo =====================================================
    python scripts\run_lust_acc_attack.py --sumocfg results/!RUNID!/lust_due_static_custom.sumocfg --run-id !RUNID! --scenario base --attack-case none --demand-scale %%D --total-acc-penetration 0 --seed %SEED% --begin %BEGIN% --kpi-start %KPI_START% --end %END% --step-length %STEP%
)

REM ACC no-attack cases: 9 runs
for %%D in (0.50 1.00 1.50) do (
    for %%P in (30 50 70) do (
        set DVAL=%%D
        set DID=!DVAL:.=p!
        set RUNID=demand_!DID!_pen_%%P_acc_no_attack_seed%SEED%
        echo =====================================================
        echo Preparing !RUNID!
        echo =====================================================
        python scripts\prepare_lust_run.py --lust-root %LUST_ROOT% --run-id !RUNID! --demand-scale %%D --seed %SEED% --begin %BEGIN% --end %END% --step-length %STEP%
        echo =====================================================
        echo Running !RUNID!
        echo =====================================================
        python scripts\run_lust_acc_attack.py --sumocfg results/!RUNID!/lust_due_static_custom.sumocfg --run-id !RUNID! --scenario acc_no_attack --attack-case none --demand-scale %%D --total-acc-penetration %%P --seed %SEED% --begin %BEGIN% --kpi-start %KPI_START% --end %END% --step-length %STEP%
    )
)

REM Attack cases: 27 runs
for %%A in (case1 case2 case3) do (
    for %%D in (0.50 1.00 1.50) do (
        for %%P in (30 50 70) do (
            set DVAL=%%D
            set DID=!DVAL:.=p!
            set RUNID=demand_!DID!_pen_%%P_%%A_seed%SEED%
            echo =====================================================
            echo Preparing !RUNID!
            echo =====================================================
            python scripts\prepare_lust_run.py --lust-root %LUST_ROOT% --run-id !RUNID! --demand-scale %%D --seed %SEED% --begin %BEGIN% --end %END% --step-length %STEP%
            echo =====================================================
            echo Running !RUNID!
            echo =====================================================
            python scripts\run_lust_acc_attack.py --sumocfg results/!RUNID!/lust_due_static_custom.sumocfg --run-id !RUNID! --scenario attack --attack-case %%A --demand-scale %%D --total-acc-penetration %%P --seed %SEED% --begin %BEGIN% --kpi-start %KPI_START% --end %END% --step-length %STEP%
        )
    )
)

echo =====================================================
echo FINAL 39-RUN MATRIX FINISHED.
echo Check results\all_runs_kpi_summary.csv
echo =====================================================
pause
