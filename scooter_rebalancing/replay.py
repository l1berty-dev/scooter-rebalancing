"""Prepare a finished run for the other team's visualizer without editing its HTML.

The visualizer replays a case file and a solution file. We build both from the
simulator's report, check them with the supplied Python evaluator and append a
small loader script, so the viewer opens with our run already selected.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from .shared import solution_from_report

VISUALIZER = Path(__file__).resolve().parents[1] / "shared" / "vizualizator.html"
PERIOD_KEYS = ("morning", "daytime", "evening", "night")


def _internal_case(scenario):
    """Express one of our generated scenarios in the shared v2 case format."""
    period = scenario["period"].lower()
    edges = []
    for road in scenario["roads"]:
        minutes = road["base"] * road["multiplier"]
        times = {key: minutes for key in PERIOD_KEYS}
        edges.append(dict(id=road["id"], **{"from": road["u"], "to": road["v"]},
                          distance_km=road["km"], travel_minutes=dict(times)))
        if not scenario.get("directed"):
            edges.append(dict(id=f'{road["id"]}~', **{"from": road["v"], "to": road["u"]},
                              distance_km=road["km"], travel_minutes=dict(times)))
    trucks = scenario.get("truck_ids", [f"V{i + 1}" for i in range(len(scenario["starts"]))])
    events = []
    for road in scenario["roads"]:
        if road.get("blocked"):
            # The evaluator needs a positive closure time. The viewer uses the same value for manual closures.
            events.append(dict(at_minute=0.001, edge_ids=_both(road["id"], scenario)))
    return dict(
        version=2, id=scenario["name"], difficulty="demo", period=period, day_type="weekday",
        deadline_minutes=scenario["deadline"], synthetic=True, distance_model="weighted_graph",
        nodes=[dict(id=z["id"], x_km=z["x"], y_km=z["y"]) for z in scenario["zones"]],
        edges=edges,
        stations=[dict(id=z["id"], node_id=z["id"], kind=z["kind"].lower().replace(" ", "_"),
                       available=z["current"], target=z["target"]) for z in scenario["zones"]],
        trucks=[dict(id=tid, start_node_id=node, capacity=10, initial_load=0)
                for tid, node in zip(trucks, scenario["starts"])],
        events=events,
    )


def _both(road_id, scenario):
    return [road_id] if scenario.get("directed") else [road_id, f"{road_id}~"]


def _closures(report):
    """Scheduled and manual closures. The viewer cannot reopen a road, so reopenings are reported."""
    scenario = report["scenario"]
    changes = [dict(time=e["time"], road=e["road"], blocked=e["blocked"]) for e in scenario.get("events", [])]
    changes += report.get("manual_road_changes", [])
    reopened = sorted({c["road"] for c in changes if not c["blocked"]})
    closures = [c for c in changes if c["blocked"] and c["road"] not in reopened]
    return closures, reopened


def replay_inputs(report):
    """Return (case, solution, note) for a finished run, or raise ValueError with the reason."""
    if not report["finished"]:
        raise ValueError("Finish the run to replay it in the benchmark visualizer.")
    scenario = report["scenario"]
    if report["period"] != scenario["period"]:
        raise ValueError("The traffic period changed during this run, so it cannot be replayed from one case file.")
    closures, reopened = _closures(report)
    source = scenario.get("source_case")
    if isinstance(source, dict) and source.get("version") == 2:
        case = deepcopy(source)
        solution = solution_from_report(source, report)
        manual = [c for c in report.get("manual_road_changes", []) if c["blocked"] and c["road"] not in reopened]
        for change in manual:
            case["events"].append(dict(at_minute=change["time"], edge_ids=[change["road"]]))
    else:
        case = _internal_case(scenario)
        for change in closures:
            case["events"].append(dict(at_minute=change["time"], edge_ids=_both(change["road"], scenario)))
        solution = _internal_solution(case, report)
    case["events"].sort(key=lambda event: event["at_minute"])
    note = ""
    if reopened:
        note = ("The viewer cannot reopen roads, so these reopened roads are shown as open: "
                + ", ".join(reopened) + ".")
    return case, solution, note


def _internal_solution(case, report):
    directed = {(e["from"], e["to"]): e["id"] for e in case["edges"]}
    routes = []
    for sheet in report["route_sheets"]:
        stops = []
        for service in sheet["services"]:
            path = service["path"]
            edge_ids = [directed[(a, b)] for a, b in zip(path, path[1:])]
            delta = service["delta"]
            action = {"pickup": delta} if delta > 0 else {"drop": -delta}
            stops.append(dict(station_id=service["zone"], edge_ids=edge_ids, **action))
        routes.append(dict(truck_id=sheet["van"], stops=stops))
    return {"routes": routes}


def check(case, solution):
    """Score the files with the supplied Python evaluator, as the viewer will do in the browser."""
    from shared.benchmarks_v2.benchmark import evaluate

    return evaluate(case, solution)


def _script_json(value):
    # Keep "</script>" sequences inside data from closing the loader script.
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def prefilled_html(case, solution, reroutes, source=None):
    """The original visualizer plus a loader that opens our case, solution and reroute log."""
    html = source if source is not None else VISUALIZER.read_text(encoding="utf-8")
    loader = f"""
<script>
/* Added by ScooterRebalancing: open our run on load. The viewer code above is unchanged. */
(function () {{
  try {{
    caseData = {_script_json(case)};
    solutionData = {_script_json(solution)};
    solutionName = "ScooterRebalancing";
    resetView();
    initSim(false);
    rerouteLog = {_script_json(reroutes)};
    rerouteName = rerouteLog.length ? "our replans" : "none";
    document.getElementById("lbl-reroutes").textContent = rerouteName;
    rebuild();
  }} catch (err) {{
    showError("Could not open the prepared run: " + err.message);
  }}
}})();
</script>
"""
    marker = "</body>"
    index = html.rfind(marker)
    if index < 0:
        return html + loader
    return html[:index] + loader + html[index:]


def verify(report):
    """Check a finished run with the supplied evaluator. Returns (evaluation, case, solution) or raises."""
    case, solution, note = replay_inputs(report)
    return check(case, solution), case, solution, note
