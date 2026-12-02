"""Completed-stop exports and replay against the unchanged shared evaluator."""
import csv
import io
import json

import pytest

from scooter_rebalancing.city import generate
from scooter_rebalancing.benchmark import parse_scenario
from scooter_rebalancing.engine import Engine
from scooter_rebalancing.shared import DATA, convert_case


def control_case():
    return json.loads((DATA / "cases/edge_closure_detour.json").read_text())


def test_v2_adapter_preserves_the_exact_input_as_an_independent_copy():
    raw = control_case()
    scenario = convert_case(raw)
    assert scenario["source_case"] == raw
    raw["stations"][0]["available"] = 999
    assert scenario["source_case"]["stations"][0]["available"] == 6


def test_completed_route_sheet_keeps_quantities_roads_and_travel_times():
    from scooter_rebalancing.reporting import route_sheet_rows

    sim = Engine(convert_case(control_case())).run()
    rows = route_sheet_rows(sim.report())
    assert len(rows) == 4
    pickup, delivery = [row for row in rows if row["Van"] == "v0"]
    assert (pickup["Station"], pickup["Pickup"], pickup["Drop-off"], pickup["Load after"]) == ("a", 6, 0, 6)
    assert (delivery["Station"], delivery["Pickup"], delivery["Drop-off"], delivery["Load after"]) == ("d", 0, 6, 0)
    assert delivery["Arrival (min)"] == 8
    assert delivery["Travel (min)"] == 8
    assert delivery["Distance (km)"] == pytest.approx(3.4)
    assert delivery["Road IDs"] == "A_X → X_C → C_D"
    assert delivery["Path"] == "A → X → C → D"
    assert all(not van.visits for van in sim.vans)


def test_csv_exports_served_prefix_and_quotes_station_names():
    from scooter_rebalancing.reporting import route_sheet_csv

    scenario = convert_case(control_case())
    scenario["zones"][0]["name"] = 'Campus, "North"'
    sim = Engine(scenario)
    sim.advance(1)
    rows = list(csv.DictReader(io.StringIO(route_sheet_csv(sim.report()))))
    assert len(rows) == 2
    assert rows[0]["Zone"] == 'Campus, "North"'
    assert rows[0]["Pickup"] == "6"
    assert all(row["Drop-off"] == "0" for row in rows)


def test_empty_route_csv_still_has_column_headers():
    from scooter_rebalancing.reporting import route_sheet_csv

    reader = csv.DictReader(io.StringIO(route_sheet_csv(Engine(generate("Already balanced")).report())))
    assert "Van" in reader.fieldnames and "Road IDs" in reader.fieldnames
    assert list(reader) == []


def test_finished_v2_export_is_complete_and_matches_hand_checked_metrics():
    from scooter_rebalancing.reporting import evaluated_solution

    sim = Engine(convert_case(control_case())).run()
    solution, evaluation, reason = evaluated_solution(sim.report())
    assert not reason
    assert set(solution) == {"routes"}
    assert evaluation["complete"] is True
    assert evaluation["makespan_minutes"] == 8
    assert evaluation["distance_km"] == pytest.approx(4.9)
    assert all("edge_ids" in stop for route in solution["routes"] for stop in route["stops"])


def test_partial_run_has_no_apparently_complete_shared_export():
    from scooter_rebalancing.reporting import evaluated_solution

    sim = Engine(convert_case(control_case()))
    sim.advance(1)
    solution, evaluation, reason = evaluated_solution(sim.report())
    assert solution is None and evaluation is None and reason


def test_reopened_official_closure_cannot_export_an_invalid_solution():
    from scooter_rebalancing.reporting import evaluated_solution

    sim = Engine(convert_case(control_case()))
    sim.advance(1)
    sim.set_road("X_D", False)
    sim.run()
    assert sim.metrics()["total_distance"] == pytest.approx(3.5)
    solution, evaluation, reason = evaluated_solution(sim.report())
    assert solution is None and evaluation is None and reason


def test_changed_period_is_not_scored_as_the_original_period():
    from scooter_rebalancing.reporting import evaluated_solution

    sim = Engine(convert_case(control_case()))
    sim.set_period("Evening")
    sim.run()
    solution, evaluation, reason = evaluated_solution(sim.report())
    assert solution is None and evaluation is None and reason


def test_native_import_does_not_trust_source_case_metadata():
    raw = generate("Already balanced")
    raw["source_case"] = "supplier-2026"
    scenario = parse_scenario(raw)
    assert "source_case" not in scenario
    assert raw["source_case"] == "supplier-2026"


def test_waiting_van_is_not_verified_from_matching_fleet_aggregates():
    from scooter_rebalancing.reporting import evaluated_solution

    case = control_case()
    case["events"] = []
    case["nodes"].append({"id": "F"})
    case["edges"] = [edge for edge in case["edges"] if edge["id"] not in {"B_D", "D_B"}]
    case["edges"].append(dict(id="BF", **{"from": "B", "to": "F"}, distance_km=1.5,
                              travel_minutes=dict.fromkeys(("morning", "daytime", "evening", "night"), 1)))
    case["stations"][2]["target"] = 144
    case["stations"].append(dict(id="f", node_id="F", available=0, target=6))
    sim = Engine(convert_case(case))
    sim.set_road("BF", True)
    sim.advance(1)
    sim.set_road("BF", False)
    sim.run()
    assert sim.metrics()["makespan"] == 4
    assert sim.metrics()["total_distance"] == pytest.approx(3.5)
    assert sim.report()["route_sheets"][1]["services"][-1]["time"] == 2
    solution, evaluation, reason = evaluated_solution(sim.report())
    assert solution is None and evaluation is None and reason


def test_visualizer_zip_contains_the_original_case_and_a_replayable_solution():
    import zipfile
    from scooter_rebalancing.dashboard.provided import visualizer_bundle
    from scooter_rebalancing.reporting import evaluated_solution
    from shared.benchmarks_v2.benchmark import evaluate

    case = control_case()
    solution, evaluation, reason = evaluated_solution(Engine(convert_case(case)).run().report())
    assert not reason
    with zipfile.ZipFile(io.BytesIO(visualizer_bundle(case, solution, evaluation))) as bundle:
        exported_case = json.loads(bundle.read("case.json"))
        assert exported_case == case
        replay = evaluate(exported_case, json.loads(bundle.read("solution.json")))
        assert replay["complete"] and replay["makespan_minutes"] == 8
        assert replay["distance_km"] == pytest.approx(4.9)
        assert json.loads(bundle.read("evaluation.json"))["complete"]


def test_embedded_viewer_has_an_opaque_origin_and_preserves_its_source():
    from html.parser import HTMLParser
    from scooter_rebalancing.dashboard.provided import isolated_visualizer_html

    class Frames(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags = []

        def handle_starttag(self, tag, attrs):
            self.tags.append((tag, dict(attrs)))

    source = '<html><body>"quoted" & text</body><script>window.parent</script></html>'
    parser = Frames()
    parser.feed(isolated_visualizer_html(source))
    assert len(parser.tags) == 1
    tag, attrs = parser.tags[0]
    assert tag == "iframe"
    assert attrs["srcdoc"] == source
    assert "allow-scripts" in attrs["sandbox"].split()
    assert "allow-same-origin" not in attrs["sandbox"].split()
