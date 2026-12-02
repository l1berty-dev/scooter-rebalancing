"""Prepare a finished run for the other team's visualizer without editing its HTML.

The visualizer replays a case file and a solution file. We build both from the
simulator's report, check them with the supplied Python evaluator and append a
small loader script, so the viewer opens with our run already selected.
"""
from __future__ import annotations

import json
from copy import deepcopy
from math import isclose
from pathlib import Path

from .shared import solution_from_report
from .reporting import _matches_execution

VISUALIZER = Path(__file__).resolve().parents[1] / "shared" / "vizualizator.html"
PERIOD_KEYS = ("morning", "daytime", "evening", "night")


class ReplayUnsupported(ValueError):
    """The simulation history is outside the supplied replay format's features."""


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
    return dict(
        version=2, id=scenario["name"], difficulty="demo", period=period, day_type="weekday",
        deadline_minutes=scenario["deadline"], synthetic=True, distance_model="weighted_graph",
        nodes=[dict(id=z["id"], x_km=z["x"], y_km=z["y"]) for z in scenario["zones"]],
        edges=edges,
        stations=[dict(id=z["id"], node_id=z["id"], kind=z["kind"].lower().replace(" ", "_"),
                       available=z["current"], target=z["target"]) for z in scenario["zones"]],
        trucks=[dict(id=tid, start_node_id=node, capacity=10, initial_load=0)
                for tid, node in zip(trucks, scenario["starts"])],
        events=[],
    )


def _both(road_id, scenario):
    return [road_id] if scenario.get("directed") else [road_id, f"{road_id}~"]


def _closures(report):
    """Collect closures and detect reopenings unsupported by the benchmark format."""
    scenario = report["scenario"]
    changes = [dict(time=e["time"], road=e["road"], blocked=e["blocked"]) for e in scenario.get("events", [])]
    changes += report.get("manual_road_changes", [])
    reopened = sorted({c["road"] for c in changes if not c["blocked"]})
    closures = [c for c in changes if c["blocked"]]
    return closures, reopened


def replay_inputs(report):
    """Return (case, solution, note) for a finished run, or raise ValueError with the reason."""
    if not report["finished"]:
        raise ValueError("Finish the run to replay it in the benchmark visualizer.")
    scenario = report["scenario"]
    if (report["period"] != scenario["period"]
            or any(event["type"] == "Traffic update" for event in report["events"])):
        raise ReplayUnsupported("The traffic period changed during this run, so it cannot be replayed from one case file.")
    closures, reopened = _closures(report)
    if reopened:
        raise ReplayUnsupported("Roads were reopened during this run. The benchmark format only supports permanent closures. Your simulation results remain available in JSON and CSV.")
    if (any(change["time"] <= 0 for change in closures)
            or any(road.get("blocked") for road in scenario["roads"])):
        raise ReplayUnsupported("The benchmark format cannot represent roads closed at the start of the run. Download the report for the actual history.")
    source = scenario.get("source_case")
    if isinstance(source, dict) and source.get("version") == 2:
        case = deepcopy(source)
        solution = solution_from_report(source, report)
        manual = report.get("manual_road_changes", [])
        for change in manual:
            case["events"].append(dict(at_minute=change["time"], edge_ids=[change["road"]]))
    else:
        case = _internal_case(scenario)
        for change in closures:
            case["events"].append(dict(at_minute=change["time"], edge_ids=_both(change["road"], scenario)))
        solution = _internal_solution(case, report)
    case["events"].sort(key=lambda event: event["at_minute"])
    note = ""
    if report.get("manual_road_changes"):
        note = "Checked against a modified case with your manual road closures, not the original benchmark input."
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
    """Verify the actual history, not just a feasible route or matching fleet totals."""
    case, solution, note = replay_inputs(report)
    evaluation = check(case, solution)
    metrics = report["metrics"]
    if (not isclose(evaluation["distance_km"], metrics["total_distance"], rel_tol=0, abs_tol=1e-8)
            or not isclose(evaluation["makespan_minutes"], metrics["last_activity"], rel_tol=0, abs_tol=1e-8)
            or not _matches_execution(report, evaluation, case)):
        raise ValueError("The evaluator replay differs from this run. Its format cannot reproduce waiting between stops. Download the report for the actual history.")
    return evaluation, case, solution, note
