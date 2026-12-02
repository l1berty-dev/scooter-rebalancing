"""Serialize served stops and verify exports against their original v2 input."""
from __future__ import annotations

import csv
import io
from math import isclose

from .shared import solution_from_report

ROUTE_COLUMNS = (
    "Van", "Stop", "Station", "Zone", "Arrival (min)", "Pickup", "Drop-off",
    "Load after", "Travel (min)", "Distance (km)", "Path", "Road IDs",
)


def route_sheet_rows(report):
    """One row per actually served stop, ordered by van and service sequence."""
    zones = {zone["id"]: zone for zone in report["scenario"]["zones"]}
    rows = []
    for sheet in report["route_sheets"]:
        for index, service in enumerate(sheet["services"], 1):
            zone = zones[service["zone"]]
            delta = service["delta"]
            rows.append({
                "Van": sheet["van"], "Stop": index,
                "Station": zone.get("station_id") or zone["id"], "Zone": zone["name"],
                "Arrival (min)": service["time"], "Pickup": max(0, delta),
                "Drop-off": max(0, -delta), "Load after": service["load_after"],
                "Travel (min)": service["minutes"], "Distance (km)": service["km"],
                "Path": " → ".join(service["path"]), "Road IDs": " → ".join(service["edge_ids"]),
            })
    return rows


def route_sheet_csv(report):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=ROUTE_COLUMNS)
    writer.writeheader()
    writer.writerows(route_sheet_rows(report))
    return stream.getvalue()


def _matches_execution(report, evaluation, case=None):
    """Fleet aggregates alone can hide a waiting van's shifted stop times."""
    sheets = {sheet["van"]: sheet for sheet in report["route_sheets"]}
    replays = {route["truck_id"]: route for route in evaluation["routes"]}
    if sheets.keys() != replays.keys():
        return False
    case = case if case is not None else report["scenario"]["source_case"]
    stations = {station["node_id"]: station["id"] for station in case["stations"]}
    roads = {(edge["from"], edge["to"]): edge["id"] for edge in case["edges"]}
    originals = {road["id"]: road for road in report["scenario"]["roads"]}
    for van, sheet in sheets.items():
        replay = replays[van]
        if (sheet["final_load"] != replay["load"]
                or not isclose(sheet["km"], replay["distance_km"], rel_tol=0, abs_tol=1e-8)):
            return False
        if (len(sheet["traversals"]) != len(replay["traversals"])
                or len(sheet["services"]) != len(replay["visits"])):
            return False
        for actual, expected in zip(sheet["traversals"], replay["traversals"]):
            recorded_id = actual["road"]
            if not report["scenario"].get("directed"):
                original_road = originals.get(recorded_id)
                if original_road is not None and actual["u"] == original_road["v"]:
                    recorded_id += "~"
            if (recorded_id != expected["edge_id"]
                    or roads.get((actual["u"], actual["v"])) != expected["edge_id"]
                    or not isclose(actual["entered"], expected["depart_minute"], rel_tol=0, abs_tol=1e-8)
                    or not isclose(actual["arrived"], expected["arrive_minute"], rel_tol=0, abs_tol=1e-8)):
                return False
        for actual, expected in zip(sheet["services"], replay["visits"]):
            if (stations[actual["zone"]] != expected["station_id"]
                    or actual["delta"] != expected["pickup"] - expected["drop"]
                    or actual["load_after"] != expected["load_after"]
                    or not isclose(actual["time"], expected["at_minute"], rel_tol=0, abs_tol=1e-8)):
                return False
    for station in case["stations"]:
        if report["final_inventory"][station["node_id"]] != evaluation["final_stock"][station["id"]]:
            return False
    return True


def evaluated_solution(report):
    """Return (solution, evaluation, reason); export only complete matching replays."""
    case = report["scenario"].get("source_case")
    if not isinstance(case, dict) or case.get("version") != 2:
        return None, None, "Shared solution export requires a v2 input."
    if not report["finished"]:
        return None, None, "Finish the run to verify a solution against the original input."
    if report["status"] != "Balanced" or not report["metrics"]["deadline_met"]:
        return None, None, "This run did not complete all deliveries within the deadline."
    if (any(event["type"] == "Traffic update" for event in report["events"])
            or report["period"].lower() != case["period"]
            or not isclose(report["deadline"], case["deadline_minutes"], abs_tol=1e-9)):
        return None, None, "The period or deadline differs from the original input."

    from shared.benchmarks_v2.benchmark import evaluate

    try:
        solution = solution_from_report(case, report)
        evaluation = evaluate(case, solution)
    except ValueError as exc:
        return None, None, f"The executed route cannot be replayed against the original input: {exc}"
    metrics = report["metrics"]
    matches = (evaluation["complete"]
               and isclose(evaluation["distance_km"], metrics["total_distance"], abs_tol=1e-8)
               and isclose(evaluation["makespan_minutes"], metrics["makespan"], abs_tol=1e-8)
               and _matches_execution(report, evaluation))
    if not matches:
        return None, None, "The evaluator replay differs from this run. Download the report for its actual history."
    return solution, evaluation, ""


PLAN_COLUMNS = ("Van", "Stop", "Station", "Action", "Scooters", "Time (min)", "Status")


def allocation_plan(engine):
    """Which van serves which station, how many scooters, and when: done, next or planned.

    Future stops come from a copy of the engine run to the end, so the times include
    scheduled closures and replans. The real engine is not advanced.
    """
    from copy import deepcopy

    future = deepcopy(engine)
    future.run()
    names = {z["id"]: z.get("station_id") or z["name"] for z in engine.scenario["zones"]}
    rows = []
    for van, ahead in zip(engine.vans, future.vans):
        done = len(van.services)
        for index, service in enumerate(ahead.services):
            status = "Done" if index < done else ("Next" if index == done else "Planned")
            delta = service["delta"]
            rows.append({"Van": van.id, "Stop": index + 1, "Station": names[service["zone"]],
                         "Action": "Pick up" if delta > 0 else "Drop off", "Scooters": abs(delta),
                         "Time (min)": round(service["time"], 2), "Status": status})
    return rows
