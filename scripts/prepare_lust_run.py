#!/usr/bin/env python3

"""
Run from the LuST root folder CMD:
    python scripts/prepare_lust_run.py
"""

from __future__ import annotations

import argparse
import copy
import csv
import random
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable, List, Tuple

PASSENGER_TYPES = {
    "passenger1",
    "passenger2a",
    "passenger2b",
    "passenger3",
    "passenger4",
    "passenger5",
}

# LuST static DUE local passenger route files
LOCAL_ROUTE_REL = [
    "scenario/DUERoutes/local.static.0.rou.xml",
    "scenario/DUERoutes/local.static.1.rou.xml",
    "scenario/DUERoutes/local.static.2.rou.xml",
]

BUS_ROUTE_REL = "scenario/buslines.rou.xml"
TRANSIT_ROUTE_REL = "scenario/transit.rou.xml"
NET_REL = "scenario/lust.net.xml"

ADDITIONAL_REL = [
    "scenario/vtypes.add.xml",
    "scenario/busstops.add.xml",
    "scenario/e1detectors.add.xml",
    "scenario/lust.poly.xml",
    "scenario/tll.static.xml",
]
STATIC_TLS_REL = "scenario/tll.static.xml"


def parse_float(value: str | None, default: float = 0.0) -> float:
    try:
        return float(value) if value is not None else default
    except Exception:
        return default


def is_vehicle_like(elem: ET.Element) -> bool:
    # LuST local route files mainly use <vehicle>; keep this generic for safety.
    return elem.tag in {"vehicle", "trip", "flow"}


def get_depart(elem: ET.Element) -> float:
    if elem.tag == "flow":
        return parse_float(elem.get("begin"), 0.0)
    return parse_float(elem.get("depart"), 0.0)


def type_of(elem: ET.Element) -> str:
    return elem.get("type", "")


def id_of(elem: ET.Element) -> str:
    return elem.get("id", "")


def normalize_scale_id(scale: float) -> str:
    return f"{scale:.2f}".replace(".", "p")


def read_xml(path: Path) -> ET.ElementTree:
    return ET.parse(path)


def make_duplicate(elem: ET.Element, suffix: str, depart_offset: float) -> ET.Element:
    dup = copy.deepcopy(elem)
    old_id = dup.get("id")
    if old_id:
        dup.set("id", f"{old_id}{suffix}")

    if dup.tag == "flow":
        begin = parse_float(dup.get("begin"), 0.0)
        end = parse_float(dup.get("end"), begin)
        dup.set("begin", f"{begin + depart_offset:.2f}")
        dup.set("end", f"{end + depart_offset:.2f}")
    else:
        depart = parse_float(dup.get("depart"), 0.0)
        dup.set("depart", f"{depart + depart_offset:.2f}")
    return dup


def scale_local_route_file(
    src: Path,
    dst: Path,
    demand_scale: float,
    rng: random.Random,
    scale_id: str,
) -> list[tuple[str, str]]:
    """
    Scale only local passenger vehicles. Preserve original vehicle types.
    Return list of eligible (vehicle_id, original_type) in the generated file.
    """
    tree = read_xml(src)
    root = tree.getroot()

    non_vehicle_children: list[ET.Element] = []
    vehicle_children: list[ET.Element] = []

    for child in list(root):
        if is_vehicle_like(child):
            vehicle_children.append(child)
        else:
            non_vehicle_children.append(child)

    output_vehicles: list[ET.Element] = []
    eligible: list[tuple[str, str]] = []

    for veh in vehicle_children:
        vtype = type_of(veh)
        vid = id_of(veh)

        # Only scale local passenger vehicle elements. Keep any non-passenger element as-is.
        if vtype not in PASSENGER_TYPES or not vid:
            output_vehicles.append(copy.deepcopy(veh))
            continue

        if demand_scale < 1.0:
            keep = rng.random() < demand_scale
            if keep:
                new_veh = copy.deepcopy(veh)
                output_vehicles.append(new_veh)
                eligible.append((id_of(new_veh), vtype))
        else:
            # Original vehicle always remains.
            base = copy.deepcopy(veh)
            output_vehicles.append(base)
            eligible.append((id_of(base), vtype))

            extra = demand_scale - 1.0
            full_copies = int(extra)
            fractional = extra - full_copies
            copy_index = 1

            # Full duplicate copies, useful for future scale > 2.0 too.
            for _ in range(full_copies):
                offset = rng.uniform(1.0, 30.0)
                dup = make_duplicate(
                    veh,
                    suffix=f"__ds{scale_id}__dup{copy_index}",
                    depart_offset=offset,
                )
                output_vehicles.append(dup)
                eligible.append((id_of(dup), vtype))
                copy_index += 1

            # Fractional duplicate.
            if rng.random() < fractional:
                offset = rng.uniform(1.0, 30.0)
                dup = make_duplicate(
                    veh,
                    suffix=f"__ds{scale_id}__dupF",
                    depart_offset=offset,
                )
                output_vehicles.append(dup)
                eligible.append((id_of(dup), vtype))

    # sort all vehicle/trip/flow elements by depart/begin time.
    output_vehicles.sort(key=lambda e: (get_depart(e), id_of(e)))

    new_root = ET.Element(root.tag, root.attrib)
    for child in non_vehicle_children:
        new_root.append(copy.deepcopy(child))
    for veh in output_vehicles:
        new_root.append(veh)

    ET.indent(ET.ElementTree(new_root), space="    ")
    dst.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(new_root).write(dst, encoding="UTF-8", xml_declaration=True)
    return eligible


def collect_eligible_from_original(files: Iterable[Path]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for path in files:
        tree = read_xml(path)
        root = tree.getroot()
        for elem in root.iter():
            if elem.tag not in {"vehicle", "trip", "flow"}:
                continue
            vid = elem.get("id")
            vtype = elem.get("type", "")
            if vid and vtype in PASSENGER_TYPES:
                rows.append((vid, vtype))
    return rows


def write_eligible_csv(rows: list[tuple[str, str]], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["veh_id", "original_type"])
        for vid, vtype in rows:
            w.writerow([vid, vtype])


def make_custom_vtypes_add(run_dir: Path) -> Path:
    """
    Kept for transparency and optional future use. In final default-HDV version,
    vehicles are not assigned to these types by prepare script. ACC behavior is TraCI-controlled.
    """
    out = run_dir / "custom_acc_idm_vtypes.add.xml"
    root = ET.Element("additional")
    # Minimal definitions only for optional GUI coloring.
    # They are unused unless a vehicle is explicitly set to these types later.
    for ptype in sorted(PASSENGER_TYPES):
        ET.SubElement(root, "vType", {
            "id": f"acc_ovrv_{ptype}",
            "vClass": "passenger",
            "color": "0,0,255",
        })
        ET.SubElement(root, "vType", {
            "id": f"acc_attacked_ovrv_{ptype}",
            "vClass": "passenger",
            "color": "255,0,0",
        })
    ET.indent(ET.ElementTree(root), space="    ")
    ET.ElementTree(root).write(out, encoding="UTF-8", xml_declaration=True)
    return out


def write_sumocfg(
    out: Path,
    lust_root: Path,
    route_files: list[Path],
    additional_files: list[Path],
    begin: float,
    end: float,
    step_length: float,
    seed: int,
) -> None:
    cfg = ET.Element("configuration", {
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:noNamespaceSchemaLocation": "http://sumo-sim.org/xsd/sumoConfiguration.xsd",
    })
    inp = ET.SubElement(cfg, "input")
    ET.SubElement(inp, "net-file", {"value": str((lust_root / NET_REL).resolve()).replace("\\", "/")})
    ET.SubElement(inp, "route-files", {"value": ",".join(str(p.resolve()).replace("\\", "/") for p in route_files)})
    ET.SubElement(inp, "additional-files", {"value": ",".join(str(p.resolve()).replace("\\", "/") for p in additional_files)})

    output = ET.SubElement(cfg, "output")
    run_dir = out.parent
    ET.SubElement(output, "summary-output", {"value": str((run_dir / "summary.xml").resolve()).replace("\\", "/")})
    ET.SubElement(output, "tripinfo-output", {"value": str((run_dir / "tripinfo.xml").resolve()).replace("\\", "/")})
    ET.SubElement(output, "statistic-output", {"value": str((run_dir / "statistics.xml").resolve()).replace("\\", "/")})
    ET.SubElement(output, "collision-output", {"value": str((run_dir / "collisions.xml").resolve()).replace("\\", "/")})

    time = ET.SubElement(cfg, "time")
    ET.SubElement(time, "begin", {"value": str(float(begin))})
    ET.SubElement(time, "end", {"value": str(float(end))})
    ET.SubElement(time, "step-length", {"value": str(float(step_length))})

    random_number = ET.SubElement(cfg, "random_number")
    ET.SubElement(random_number, "seed", {"value": str(int(seed))})

    processing = ET.SubElement(cfg, "processing")
    ET.SubElement(processing, "ignore-junction-blocker", {"value": "20"})
    ET.SubElement(processing, "time-to-teleport", {"value": "600"})
    ET.SubElement(processing, "max-depart-delay", {"value": "600"})
    ET.SubElement(processing, "routing-algorithm", {"value": "dijkstra"})

    report = ET.SubElement(cfg, "report")
    ET.SubElement(report, "verbose", {"value": "true"})
    ET.SubElement(report, "log", {"value": str((run_dir / "sumo.log").resolve()).replace("\\", "/")})

    ET.indent(ET.ElementTree(cfg), space="    ")
    ET.ElementTree(cfg).write(out, encoding="UTF-8", xml_declaration=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lust-root", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--demand-scale", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--begin", type=float, default=25200)
    ap.add_argument("--end", type=float, default=30600)
    ap.add_argument("--step-length", type=float, default=1.0)
    args = ap.parse_args()

    lust_root = Path(args.lust_root).resolve()
    scenario_dir = lust_root / "scenario"
    if not scenario_dir.exists():
        raise FileNotFoundError(f"Cannot find LuST scenario folder: {scenario_dir}")

    run_dir = lust_root / "results" / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    prepared_dir = run_dir / "prepared_routes"
    prepared_dir.mkdir(exist_ok=True)

    rng = random.Random(args.seed)
    local_src = [lust_root / rel for rel in LOCAL_ROUTE_REL]
    for f in local_src:
        if not f.exists():
            raise FileNotFoundError(f"Missing local route file: {f}")

    route_files: list[Path] = [lust_root / BUS_ROUTE_REL]
    eligible_rows: list[tuple[str, str]] = []

    if abs(args.demand_scale - 1.0) < 1e-9:
        # Keep original route files for scale 1.0. No vehicle type conversion here.
        route_files.extend(local_src)
        eligible_rows = collect_eligible_from_original(local_src)
    else:
        scale_id = normalize_scale_id(args.demand_scale)
        for src in local_src:
            dst = prepared_dir / f"scaled_{src.name}"
            rows = scale_local_route_file(src, dst, args.demand_scale, rng, scale_id)
            route_files.append(dst)
            eligible_rows.extend(rows)

    route_files.append(lust_root / TRANSIT_ROUTE_REL)

    custom_vtypes = make_custom_vtypes_add(run_dir)
    additional_files = [lust_root / rel for rel in ADDITIONAL_REL] + [custom_vtypes]

    write_eligible_csv(eligible_rows, run_dir / "eligible_local_passenger_vehicles.csv")
    write_sumocfg(
        run_dir / "lust_due_static_custom.sumocfg",
        lust_root,
        route_files,
        additional_files,
        args.begin,
        args.end,
        args.step_length,
        args.seed,
    )

    print(f"Prepared LuST run folder: {run_dir}")
    print(f"Custom SUMO config: {run_dir / 'lust_due_static_custom.sumocfg'}")
    print(f"Eligible local passenger vehicles: {len(eligible_rows)}")
    print(f"Demand scale: {args.demand_scale}")
    print("Route files used:")
    for rf in route_files:
        print(f"  - {rf}")


if __name__ == "__main__":
    main()
