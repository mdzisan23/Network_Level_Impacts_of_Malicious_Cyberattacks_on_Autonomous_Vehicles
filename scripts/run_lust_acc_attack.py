#!/usr/bin/env python3

"""
Run from the LuST root folder CMD:
    python scripts/run_lust_acc_attack.py
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Optional

try:
    import traci  # type: ignore
except Exception:
    if "SUMO_HOME" in os.environ:
        tools = Path(os.environ["SUMO_HOME"]) / "tools"
        sys.path.append(str(tools))
        import traci  # type: ignore
    else:
        raise

PASSENGER_TYPES = {
    "passenger1",
    "passenger2a",
    "passenger2b",
    "passenger3",
    "passenger4",
    "passenger5",
}

# OVRV parameters
K1 = 0.02
K2 = 0.13
H = 21.51
TAU = 1.71
MAX_ACCEL = 1.4
MAX_DECEL = 2.5

LOOKAHEAD = 250.0
RAW_GAP_SKIP_THRESHOLD = 0.05
TLS_PROTECTION_DISTANCE = 80.0
STOP_SPEED_THRESHOLD = 0.1
SAFE_TTC = 9999.0
TTC_THRESHOLDS = [1.5, 2.0, 3.0]

DETAIL_FIELDS = [
    "time",
    "veh_id",
    "group",
    "original_type",
    "current_type_id",
    "leader_id",
    "speed_mps",
    "raw_getleader_gap_m",
    "ego_mingap_m",
    "physical_spacing_m",
    "delta_v_mps",
    "attack_case",
    "attack_active",
    "g1_spacing_attack_m",
    "g2_dv_attack_mps",
    "fake_spacing_m",
    "fake_delta_v_mps",
    "acc_command_mps2",
    "actual_acc_mps2",
    "control_skipped_reason",
    "ttc_s",
    "edge",
    "lane_id",
    "is_internal_lane",
]


def clip(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def safe_float(value, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def read_eligible(run_dir: Path) -> dict[str, str]:
    path = run_dir / "eligible_local_passenger_vehicles.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing eligible vehicle list: {path}")
    out: dict[str, str] = {}
    with path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            vid = row.get("veh_id", "")
            typ = row.get("original_type", "")
            if vid:
                out[vid] = typ
    return out


def stratified_assignment(
    eligible: dict[str, str],
    scenario: str,
    total_acc_penetration: float,
    seed: int,
) -> dict[str, str]:
    rng = random.Random(seed)
    by_type: dict[str, list[str]] = defaultdict(list)
    for vid, typ in eligible.items():
        by_type[typ].append(vid)

    assignment: dict[str, str] = {}
    p_total = max(0.0, min(100.0, total_acc_penetration)) / 100.0

    for typ, ids in by_type.items():
        ids_sorted = sorted(ids)
        rng.shuffle(ids_sorted)
        n = len(ids_sorted)

        if scenario == "base" or p_total <= 0:
            for vid in ids_sorted:
                assignment[vid] = "hdv"
            continue

        if scenario == "acc_no_attack":
            n_acc = int(round(n * p_total))
            acc_set = set(ids_sorted[:n_acc])
            for vid in ids_sorted:
                assignment[vid] = "acc" if vid in acc_set else "hdv"
        elif scenario == "attack":
            n_acc_total = int(round(n * p_total))
            n_attacked = int(round(n_acc_total / 2.0))
            n_normal_acc = n_acc_total - n_attacked
            attacked_set = set(ids_sorted[:n_attacked])
            acc_set = set(ids_sorted[n_attacked:n_attacked + n_normal_acc])
            for vid in ids_sorted:
                if vid in attacked_set:
                    assignment[vid] = "acc_attacked"
                elif vid in acc_set:
                    assignment[vid] = "acc"
                else:
                    assignment[vid] = "hdv"
        else:
            raise ValueError(f"Unknown scenario: {scenario}")
    return assignment


def write_assignment(run_dir: Path, eligible: dict[str, str], assignment: dict[str, str]) -> None:
    path = run_dir / "vehicle_assignment.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["veh_id", "original_type", "group"])
        for vid in sorted(eligible):
            w.writerow([vid, eligible[vid], assignment.get(vid, "excluded")])


def apply_vehicle_colors(veh_id: str, group: str) -> None:
    try:
        if group == "acc":
            traci.vehicle.setColor(veh_id, (0, 0, 255, 255))
        elif group == "acc_attacked":
            traci.vehicle.setColor(veh_id, (255, 0, 0, 255))
    except Exception:
        pass


def paper2_attack_terms(case: str, s: float, dv: float) -> tuple[float, float]:
    case = case.lower()
    if case == "none":
        return 0.0, 0.0
    if case == "case1":
        # Paper Case 1: g1 = 0.1 sin(s) - 0.1s; g2 = 0.1 sin(dv) - 0.1dv
        return 0.1 * math.sin(s) - 0.1 * s, 0.1 * math.sin(dv) - 0.1 * dv
    if case == "case2":
        # Paper Case 2: g1 = 0.4 sin(s) - 0.5s; g2 = 0.4 sin(dv) - 0.5dv
        return 0.4 * math.sin(s) - 0.5 * s, 0.4 * math.sin(dv) - 0.5 * dv
    if case == "case3":
        return -0.9 * s, -0.9 * dv
    raise ValueError(f"Unknown attack case: {case}")


def ovrv_acc(s: float, dv: float, v: float) -> float:
    a = K1 * (s - H - TAU * v) + K2 * dv
    return clip(a, -MAX_DECEL, MAX_ACCEL)


def is_internal_lane(lane_id: str) -> bool:
    return str(lane_id).startswith(":")


def tls_skip_reason(veh_id: str) -> str:
    try:
        next_tls = traci.vehicle.getNextTLS(veh_id)
    except Exception:
        return ""
    for tls_info in next_tls:
        # TraCI can return tuples of (tlsID, tlsIndex, distance, state)
        if len(tls_info) >= 4:
            dist = safe_float(tls_info[2], 9999.0)
            state = str(tls_info[3]).lower()
            if dist <= TLS_PROTECTION_DISTANCE and state in {"r", "y"}:
                return f"tls_{state}_within_{TLS_PROTECTION_DISTANCE:.0f}m"
    return ""


def get_leader_info(veh_id: str) -> tuple[str, float, float, float]:
    """Return leader_id, raw_gap, ego_min_gap, physical_spacing."""
    leader = traci.vehicle.getLeader(veh_id, LOOKAHEAD)
    if leader is None:
        return "", math.nan, math.nan, math.nan
    leader_id, raw_gap = leader
    raw_gap = max(safe_float(raw_gap, 0.0), 0.0)
    try:
        mingap = safe_float(traci.vehicle.getMinGap(veh_id), 0.0)
    except Exception:
        mingap = 0.0
    physical_spacing = raw_gap + mingap
    return leader_id, raw_gap, mingap, physical_spacing


def compute_ttc(physical_spacing: float, delta_v: float) -> float:
    if math.isnan(physical_spacing) or delta_v >= 0:
        return SAFE_TTC
    if -delta_v <= 1e-9:
        return SAFE_TTC
    return physical_spacing / (-delta_v)


def parse_tripinfo(path: Path) -> dict[str, float]:
    out = {
        "completed_trips": 0,
        "total_travel_time_s": 0.0,
        "average_travel_time_s": 0.0,
        "total_delay_s": 0.0,
        "average_delay_s": 0.0,
        "tripinfo_total_stops": 0.0,
    }
    if not path.exists():
        return out
    total_dur = 0.0
    total_loss = 0.0
    total_stops = 0.0
    completed = 0
    try:
        for _, elem in ET.iterparse(path, events=("end",)):
            if elem.tag == "tripinfo":
                completed += 1
                total_dur += safe_float(elem.get("duration"), 0.0)
                total_loss += safe_float(elem.get("timeLoss"), 0.0)
                total_stops += safe_float(elem.get("waitingCount"), 0.0)
                elem.clear()
    except Exception:
        return out
    out["completed_trips"] = completed
    out["total_travel_time_s"] = total_dur
    out["average_travel_time_s"] = total_dur / completed if completed else 0.0
    out["total_delay_s"] = total_loss
    out["average_delay_s"] = total_loss / completed if completed else 0.0
    out["tripinfo_total_stops"] = total_stops
    return out


def parse_sumo_log(path: Path) -> dict[str, int]:
    counts = {
        "teleport_count": 0,
        "teleports_collision": 0,
        "teleports_jam": 0,
        "teleports_yield": 0,
        "teleports_wrong_lane": 0,
        "collision_count": 0,
    }
    if not path.exists():
        return counts
    text = path.read_text(errors="ignore")
    # Prefer final summary.
    m = re.search(r"Teleports:\s*(\d+)\s*\(Collisions:\s*(\d+),\s*Jam:\s*(\d+),\s*Yield:\s*(\d+),\s*Wrong Lane:\s*(\d+)\)", text)
    if m:
        counts["teleport_count"] = int(m.group(1))
        counts["teleports_collision"] = int(m.group(2))
        counts["teleports_jam"] = int(m.group(3))
        counts["teleports_yield"] = int(m.group(4))
        counts["teleports_wrong_lane"] = int(m.group(5))
    else:
        counts["teleport_count"] = text.count("Teleporting vehicle")
        counts["teleports_collision"] = len(re.findall(r"Teleporting vehicle.*collision", text, flags=re.I))
        counts["teleports_jam"] = len(re.findall(r"Teleporting vehicle.*jam", text, flags=re.I))
        counts["teleports_yield"] = len(re.findall(r"Teleporting vehicle.*yield", text, flags=re.I))
        counts["teleports_wrong_lane"] = len(re.findall(r"Teleporting vehicle.*wrong lane", text, flags=re.I))

    # Collision count from summary line if present.
    m2 = re.search(r"Collisions:\s*(\d+)", text)
    if m2:
        # In final summary this can appear inside Teleports; collision-output is better but use as fallback.
        counts["collision_count"] = int(m2.group(1))
    return counts


def parse_collisions_xml(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    try:
        for _, elem in ET.iterparse(path, events=("end",)):
            if elem.tag == "collision":
                count += 1
            elem.clear()
    except Exception:
        return 0
    return count


def append_master(run_dir: Path, row: dict) -> None:
    """
    Update master KPI file safely.
    If the same run_id already exists, replace the old row instead of appending
    a duplicate. This prevents stale rows from previous test runs.
    """
    master = run_dir.parent / "all_runs_kpi_summary.csv"
    fieldnames = list(row.keys())
    existing_rows: list[dict] = []

    if master.exists():
        with master.open("r", newline="", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames:
                for name in reader.fieldnames:
                    if name not in fieldnames:
                        fieldnames.append(name)
            for old_row in reader:
                if old_row.get("run_id") != row.get("run_id"):
                    existing_rows.append(old_row)

    with master.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for old_row in existing_rows:
            w.writerow(old_row)
        w.writerow(row)


def cleanup_previous_outputs(run_dir: Path) -> None:
    """
    Remove old run outputs before starting SUMO.
    This avoids mixed/corrupted files when rerunning the same run_id.
    It does not delete prepared routes, SUMO config, eligible list, or assignment file.
    """
    output_names = [
        "traci_detail.csv",
        "kpi_summary.csv",
        "run_metadata.json",
        "summary.xml",
        "tripinfo.xml",
        "statistics.xml",
        "collisions.xml",
        "sumo.log",
    ]
    for name in output_names:
        path = run_dir / name
        if path.exists():
            try:
                path.unlink()
            except Exception:
                pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sumocfg", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--scenario", choices=["base", "acc_no_attack", "attack"], required=True)
    ap.add_argument("--attack-case", choices=["none", "case1", "case2", "case3"], default="none")
    ap.add_argument("--demand-scale", type=float, default=1.0)
    ap.add_argument("--total-acc-penetration", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--begin", type=float, default=25200)
    ap.add_argument("--kpi-start", type=float, default=27000)
    ap.add_argument("--end", type=float, default=30600)
    ap.add_argument("--step-length", type=float, default=1.0)
    ap.add_argument("--gui", action="store_true")
    args = ap.parse_args()

    sumocfg = Path(args.sumocfg).resolve()
    run_dir = sumocfg.parent

    eligible = read_eligible(run_dir)
    assignment = stratified_assignment(eligible, args.scenario, args.total_acc_penetration, args.seed)
    write_assignment(run_dir, eligible, assignment)

    assigned_hdv = sum(1 for g in assignment.values() if g == "hdv")
    assigned_acc = sum(1 for g in assignment.values() if g == "acc")
    assigned_attacked = sum(1 for g in assignment.values() if g == "acc_attacked")

    # Clean stale outputs before the new run.
    cleanup_previous_outputs(run_dir)

    binary = "sumo-gui" if args.gui else "sumo"
    sumo_cmd = [
        binary,
        "-c", str(sumocfg),
        "--begin", str(args.begin),
        "--end", str(args.end),
        "--step-length", str(args.step_length),
        "--seed", str(args.seed),
    ]

    detail_path = run_dir / "traci_detail.csv"

    sampled_records = 0
    internal_lane_records = 0
    near_mingap_records = 0
    speed_sum = 0.0

    stop_state: dict[str, bool] = defaultdict(bool)
    total_stops_unique = 0

    risky_record_counts = {th: 0 for th in TTC_THRESHOLDS}
    risky_event_counts = {th: 0 for th in TTC_THRESHOLDS}
    risky_state: dict[tuple[str, float], bool] = defaultdict(bool)

    # Diagnostic proof counters. For 0% penetration cases, both must remain zero.
    control_commands_applied = 0
    controlled_vehicle_ids: set[str] = set()

    print("Starting SUMO:", " ".join(sumo_cmd))
    traci.start(sumo_cmd)

    try:
        with detail_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=DETAIL_FIELDS)
            writer.writeheader()

            while traci.simulation.getTime() < args.end:
                traci.simulationStep()
                t = traci.simulation.getTime()

                veh_ids = list(traci.vehicle.getIDList())

                # Apply colors and controls every step.
                for veh_id in veh_ids:
                    group = assignment.get(veh_id, "excluded")
                    if group in {"acc", "acc_attacked"}:
                        apply_vehicle_colors(veh_id, group)

                    # Base and HDV/excluded vehicles are never TraCI-controlled.
                    if args.scenario == "base" or group not in {"acc", "acc_attacked"}:
                        continue

                    try:
                        edge = traci.vehicle.getRoadID(veh_id)
                        lane_id = traci.vehicle.getLaneID(veh_id)
                        speed = safe_float(traci.vehicle.getSpeed(veh_id), 0.0)
                    except Exception:
                        continue

                    skip = ""
                    if is_internal_lane(lane_id) or str(edge).startswith(":"):
                        skip = "internal_lane"
                    else:
                        skip = tls_skip_reason(veh_id)

                    leader_id = ""
                    raw_gap = math.nan
                    mingap = math.nan
                    s = math.nan
                    dv = 0.0

                    if not skip:
                        try:
                            leader_id, raw_gap, mingap, s = get_leader_info(veh_id)
                            if not leader_id:
                                skip = "no_leader"
                            elif raw_gap < RAW_GAP_SKIP_THRESHOLD:
                                skip = "near_mingap_raw_gap"
                            else:
                                leader_speed = safe_float(traci.vehicle.getSpeed(leader_id), speed)
                                dv = leader_speed - speed
                        except Exception:
                            skip = "leader_error"

                    if skip:
                        continue

                    attack_active = (
                        args.scenario == "attack"
                        and group == "acc_attacked"
                        and args.kpi_start <= t <= args.end
                        and args.attack_case != "none"
                    )
                    g1 = g2 = 0.0
                    fake_s = s
                    fake_dv = dv
                    if attack_active:
                        g1, g2 = paper2_attack_terms(args.attack_case, s, dv)
                        fake_s = s + g1
                        fake_dv = dv + g2

                    acc_cmd = ovrv_acc(fake_s, fake_dv, speed)
                    try:
                        traci.vehicle.setAcceleration(veh_id, acc_cmd, args.step_length)
                        control_commands_applied += 1
                        controlled_vehicle_ids.add(veh_id)
                    except Exception:
                        pass

                # KPI/detail logging only in the peak evaluation window.
                if t < args.kpi_start:
                    continue

                for veh_id in veh_ids:
                    row = {k: "" for k in DETAIL_FIELDS}
                    group = assignment.get(veh_id, "excluded")
                    original_type = eligible.get(veh_id, "")

                    try:
                        speed = safe_float(traci.vehicle.getSpeed(veh_id), 0.0)
                        current_type = traci.vehicle.getTypeID(veh_id)
                        actual_acc = safe_float(traci.vehicle.getAcceleration(veh_id), 0.0)
                        edge = traci.vehicle.getRoadID(veh_id)
                        lane_id = traci.vehicle.getLaneID(veh_id)
                    except Exception:
                        continue

                    leader_id = ""
                    raw_gap = math.nan
                    mingap = math.nan
                    physical_spacing = math.nan
                    delta_v = 0.0
                    try:
                        leader_id, raw_gap, mingap, physical_spacing = get_leader_info(veh_id)
                        if leader_id:
                            leader_speed = safe_float(traci.vehicle.getSpeed(leader_id), speed)
                            delta_v = leader_speed - speed
                    except Exception:
                        pass

                    ttc = compute_ttc(physical_spacing, delta_v)
                    internal = int(is_internal_lane(lane_id) or str(edge).startswith(":"))
                    if internal:
                        internal_lane_records += 1
                    if not math.isnan(raw_gap) and raw_gap < RAW_GAP_SKIP_THRESHOLD:
                        near_mingap_records += 1

                    # Recompute potential command for logging only.
                    control_skip = ""
                    acc_cmd = ""
                    g1 = g2 = ""
                    fake_s = fake_dv = ""
                    attack_active_int = 0

                    if args.scenario != "base" and group in {"acc", "acc_attacked"}:
                        if internal:
                            control_skip = "internal_lane"
                        else:
                            control_skip = tls_skip_reason(veh_id)
                        if not leader_id:
                            control_skip = control_skip or "no_leader"
                        elif not math.isnan(raw_gap) and raw_gap < RAW_GAP_SKIP_THRESHOLD:
                            control_skip = control_skip or "near_mingap_raw_gap"

                        if not control_skip and not math.isnan(physical_spacing):
                            attack_active_int = int(
                                args.scenario == "attack"
                                and group == "acc_attacked"
                                and args.kpi_start <= t <= args.end
                                and args.attack_case != "none"
                            )
                            g1_val = 0.0
                            g2_val = 0.0
                            fake_s_val = physical_spacing
                            fake_dv_val = delta_v
                            if attack_active_int:
                                g1_val, g2_val = paper2_attack_terms(args.attack_case, physical_spacing, delta_v)
                                fake_s_val = physical_spacing + g1_val
                                fake_dv_val = delta_v + g2_val
                            acc_val = ovrv_acc(fake_s_val, fake_dv_val, speed)
                            acc_cmd = acc_val
                            g1 = g1_val
                            g2 = g2_val
                            fake_s = fake_s_val
                            fake_dv = fake_dv_val

                    # Streaming KPI counters.
                    sampled_records += 1
                    speed_sum += speed
                    stopped_now = speed < STOP_SPEED_THRESHOLD
                    if stopped_now and not stop_state[veh_id]:
                        total_stops_unique += 1
                    stop_state[veh_id] = stopped_now

                    for th in TTC_THRESHOLDS:
                        risky_now = ttc < th
                        if risky_now:
                            risky_record_counts[th] += 1
                        key = (veh_id, th)
                        if risky_now and not risky_state[key]:
                            risky_event_counts[th] += 1
                        risky_state[key] = risky_now

                    row.update({
                        "time": t,
                        "veh_id": veh_id,
                        "group": group,
                        "original_type": original_type,
                        "current_type_id": current_type,
                        "leader_id": leader_id,
                        "speed_mps": speed,
                        "raw_getleader_gap_m": raw_gap,
                        "ego_mingap_m": mingap,
                        "physical_spacing_m": physical_spacing,
                        "delta_v_mps": delta_v,
                        "attack_case": args.attack_case,
                        "attack_active": attack_active_int,
                        "g1_spacing_attack_m": g1,
                        "g2_dv_attack_mps": g2,
                        "fake_spacing_m": fake_s,
                        "fake_delta_v_mps": fake_dv,
                        "acc_command_mps2": acc_cmd,
                        "actual_acc_mps2": actual_acc,
                        "control_skipped_reason": control_skip,
                        "ttc_s": ttc,
                        "edge": edge,
                        "lane_id": lane_id,
                        "is_internal_lane": internal,
                    })
                    writer.writerow(row)
    finally:
        traci.close()

    # Post-process outputs.
    trip = parse_tripinfo(run_dir / "tripinfo.xml")
    log_counts = parse_sumo_log(run_dir / "sumo.log")
    collision_xml_count = parse_collisions_xml(run_dir / "collisions.xml")
    if collision_xml_count:
        log_counts["collision_count"] = collision_xml_count

    completed = int(trip["completed_trips"])
    avg_speed = speed_sum / sampled_records if sampled_records else 0.0

    row = {
        "run_id": args.run_id,
        "scenario": args.scenario,
        "sumocfg": str(sumocfg),
        "demand_scale": args.demand_scale,
        "total_acc_penetration_percent": args.total_acc_penetration,
        "normal_acc_percent": args.total_acc_penetration if args.scenario == "acc_no_attack" else (args.total_acc_penetration / 2.0 if args.scenario == "attack" else 0.0),
        "attacked_acc_percent": args.total_acc_penetration / 2.0 if args.scenario == "attack" else 0.0,
        "attack_case": args.attack_case,
        "seed": args.seed,
        "begin": args.begin,
        "kpi_start": args.kpi_start,
        "end": args.end,
        "step_length": args.step_length,
        "eligible_local_passenger_vehicle_count": len(eligible),
        "spacing_definition": "physical_spacing_m = raw_getLeader_gap_m + ego_mingap_m",
        "base_behavior": (
            "original_LuST_SUMO_default_no_TraCI_control"
            if args.scenario == "base"
            else (
                "same_as_base_no_TraCI_control_when_no_ACC_assigned"
                if assigned_acc == 0 and assigned_attacked == 0
                else "not_base"
            )
        ),
        "hdv_behavior_all_scenarios": "original_LuST_SUMO_default_no_TraCI_control",
        "acc_behavior": "TraCI_OVRV" if assigned_acc > 0 else "not_applicable",
        "attacked_acc_behavior": "TraCI_OVRV_plus_attack" if assigned_attacked > 0 else "not_applicable",
        "assigned_hdv_count": assigned_hdv,
        "assigned_acc_count": assigned_acc,
        "assigned_attacked_acc_count": assigned_attacked,
        "control_commands_applied": control_commands_applied,
        "controlled_vehicle_count": len(controlled_vehicle_ids),
        "sampled_vehicle_time_records": sampled_records,
        "internal_lane_records": internal_lane_records,
        "near_mingap_raw_gap_records": near_mingap_records,
        **log_counts,
        "average_speed_mps": avg_speed,
        "total_stops_unique_events": total_stops_unique,
        "completed_trips": completed,
        "total_travel_time_s": trip["total_travel_time_s"],
        "average_travel_time_s": trip["average_travel_time_s"],
        "total_delay_s": trip["total_delay_s"],
        "average_delay_s": trip["average_delay_s"],
        "tripinfo_total_stops": trip["tripinfo_total_stops"],
        "average_stops_per_completed_trip": total_stops_unique / completed if completed else 0.0,
        "teleports_per_1000_completed_trips": log_counts["teleport_count"] / completed * 1000.0 if completed else 0.0,
        "collisions_per_1000_completed_trips": log_counts["collision_count"] / completed * 1000.0 if completed else 0.0,
    }

    for th in TTC_THRESHOLDS:
        label = str(th).replace(".", "p")
        row[f"total_risky_records_ttc_{label}"] = risky_record_counts[th]
        row[f"unique_risky_events_ttc_{label}"] = risky_event_counts[th]
        row[f"risky_records_ttc_{label}_per_1000_records"] = risky_record_counts[th] / sampled_records * 1000.0 if sampled_records else 0.0
        row[f"unique_risky_events_ttc_{label}_per_1000_completed_trips"] = risky_event_counts[th] / completed * 1000.0 if completed else 0.0

    # Write run-specific outputs.
    with (run_dir / "kpi_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        w.writeheader()
        w.writerow(row)
    with (run_dir / "run_metadata.json").open("w", encoding="utf-8") as f:
        json.dump(row, f, indent=2)

    append_master(run_dir, row)

    print(f"Saved detail: {detail_path}")
    print(f"Saved KPI summary: {run_dir / 'kpi_summary.csv'}")
    print(f"Appended master summary: {run_dir.parent / 'all_runs_kpi_summary.csv'}")


if __name__ == "__main__":
    main()
