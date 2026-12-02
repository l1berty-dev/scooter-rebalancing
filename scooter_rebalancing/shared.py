"""Read v2 cases and export the paths driven by the simulator."""
from __future__ import annotations

import json
from copy import deepcopy
from math import cos, sin, tau
from pathlib import Path

from .city import validate

DATA = Path(__file__).resolve().parents[1] / "shared" / "benchmarks_v2"


def load_manifest():
    return json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))


def convert_case(case):
    """Convert v2 station, road, truck and closure data to a simulator scenario."""
    from shared.benchmarks_v2.benchmark import validate_case

    try:
        if not isinstance(case, dict):
            raise ValueError("Expected a v2 JSON object.")
        validate_case(case)
        return _convert_valid_case(case)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"Malformed shared benchmark: {exc}") from exc


def _convert_valid_case(case):
    period = case["period"]
    by_node = {s["node_id"]: s for s in case["stations"]}
    if len(by_node) != len(case["stations"]):
        raise ValueError("This adapter expects at most one station per graph node.")
    zones = []
    for index, node in enumerate(case["nodes"]):
        station = by_node.get(node["id"])
        sid = station["id"] if station else None
        kind = (station.get("kind") or "Station").replace("_", " ").title() if station else "Junction"
        angle = tau * index / len(case["nodes"])
        zones.append(dict(id=node["id"], station_id=sid, name=f"{sid} · {kind}" if sid else node["id"],
                          kind=kind, x=node.get("x_km", 2 * cos(angle)),
                          y=node.get("y_km", 2 * sin(angle)),
                          current=station["available"] if station else 0,
                          target=station["target"] if station else 0))
    roads = []
    for e in case["edges"]:
        times = e["travel_minutes"]
        base = min(times.values())
        roads.append(dict(id=e["id"], u=e["from"], v=e["to"], km=e["distance_km"],
                          base=base, multiplier=times[period] / base, blocked=False,
                          travel_minutes=dict(times)))
    starts = [v["start_node_id"] for v in case["trucks"]]
    truck_ids = [v["id"] for v in case["trucks"]]
    events = [dict(time=e["at_minute"], road=r, blocked=True) for e in case["events"] for r in e["edge_ids"]]
    return validate(dict(name=case["id"], period=period.title(), source="benchmarks_v2", directed=True,
                         source_case=deepcopy(case),
                         seed=case.get("seed", 0), deadline=case["deadline_minutes"], zones=zones,
                         roads=roads, starts=starts, truck_ids=truck_ids, events=events))


def solution_from_report(case, report):
    """Serialize each actually served stop with its executed, directed leg.

    For a hard deadline, export only the served prefix finishing inside the
    official window. The evaluator reports unmet demand or remaining van loads.
    """
    by_node = {s["node_id"]: s["id"] for s in case["stations"]}
    trucks = {t["id"]: t["start_node_id"] for t in case["trucks"]}
    roads = {e["id"]: e for e in case["edges"]}
    routes = []
    for sheet in report["route_sheets"]:
        tid = sheet["van"]
        cursor = trucks[tid]
        stops = []
        for service in sheet["services"]:
            if service["time"] > case["deadline_minutes"] + 1e-9:
                break
            edge_ids = list(service["edge_ids"])
            for rid in edge_ids:
                edge = roads[rid]
                if edge["from"] != cursor:
                    raise ValueError(f"Discontinuous route for {tid} at {rid}.")
                cursor = edge["to"]
            if service["zone"] != cursor:
                raise ValueError(f"Service node differs from actual route endpoint for {tid}.")
            delta = service["delta"]
            action = {"pickup": delta} if delta > 0 else {"drop": -delta}
            stops.append(dict(station_id=by_node[cursor], edge_ids=edge_ids, **action))
        routes.append(dict(truck_id=tid, stops=stops))
    return {"routes": routes}
