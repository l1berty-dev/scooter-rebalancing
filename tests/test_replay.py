"""The benchmark visualizer receives our case, solution and replan log unchanged."""
import json

import pytest

from scooter_rebalancing.benchmark import load_scenario
from scooter_rebalancing.city import generate
from scooter_rebalancing.engine import Engine
from scooter_rebalancing.replay import VISUALIZER, check, prefilled_html, replay_inputs, verify
from scooter_rebalancing.shared import DATA


def test_reference_closure_replays_with_actual_junction_time():
    engine = Engine(load_scenario(DATA / "cases" / "edge_closure_detour.json")).run()
    report = engine.report()
    assert report["reroutes"] == [dict(at_minute=2, truck_id="v0", node_id="X", station_id="d",
                                       closed_edge_ids=["X_D"], old_edge_ids=["X_D"],
                                       new_edge_ids=["X_C", "C_D"])]
    case, solution, _ = replay_inputs(report)
    evaluation = check(case, solution)
    assert evaluation["complete"] and evaluation["distance_km"] == 4.9 and evaluation["makespan_minutes"] == 8


def test_reroute_marker_waits_until_the_van_reaches_the_junction():
    from scooter_rebalancing.animation import scene

    engine = Engine(load_scenario(DATA / "cases/edge_closure_detour.json"))
    engine.advance(1)
    assert engine.vans[0].crossing.arrives == 2
    assert engine.report()["reroutes"] == []
    assert scene(engine)["reroutes"] == [dict(t=2, van="v0", node="X")]
    engine.advance(1)
    assert engine.report()["reroutes"][0]["at_minute"] == 2
    assert engine.report()["reroutes"][0]["node_id"] == "X"


def test_manual_closure_is_added_to_the_replayed_case():
    engine = Engine(generate("Road closure"))
    engine.advance(7)
    engine.set_road("R03", True)
    report = engine.run().report()
    case, solution, note = replay_inputs(report)
    assert any(event["at_minute"] == 7 and "R03" in event["edge_ids"] for event in case["events"])
    evaluation = check(case, solution)
    assert evaluation["complete"] and abs(evaluation["distance_km"] - report["metrics"]["total_distance"]) < 1e-9
    assert "manual" in note


def test_prefilled_html_keeps_the_original_viewer_and_escapes_data():
    original = VISUALIZER.read_text(encoding="utf-8")
    html = prefilled_html({"id": "</script>"}, {"routes": []}, [], original)
    assert html.startswith(original[:original.rfind("</body>")])
    assert "<\\/script>" in html and html.count("</script>") == original.count("</script>") + 1


def test_unfinished_run_is_not_replayed():
    engine = Engine(generate("Easy"))
    engine.advance(1)
    try:
        replay_inputs(engine.report())
    except ValueError as exc:
        assert "Finish" in str(exc)
    else:
        raise AssertionError("expected a ValueError")


def test_delayed_departure_is_not_verified_as_an_earlier_run():
    report = Engine(generate("Road closure")).run().report()
    with pytest.raises(ValueError, match="differs from this run"):
        verify(report)


def test_matching_metrics_cannot_hide_a_shifted_stop():
    report = Engine(load_scenario(DATA / "cases/edge_closure_detour.json")).run().report()
    report["route_sheets"][1]["services"][-1]["time"] += 0.5
    with pytest.raises(ValueError, match="differs from this run"):
        verify(report)


def test_matching_endpoints_cannot_hide_a_different_road_id():
    report = Engine(load_scenario(DATA / "cases/edge_closure_detour.json")).run().report()
    report["route_sheets"][0]["traversals"][0]["road"] = "not-the-executed-road"
    with pytest.raises(ValueError, match="differs from this run"):
        verify(report)


def test_reopening_is_reported_instead_of_silently_removed():
    engine = Engine(load_scenario(DATA / "cases/edge_closure_detour.json"))
    engine.advance(1)
    engine.set_road("X_D", False)
    with pytest.raises(ValueError, match="reopen"):
        replay_inputs(engine.run().report())


def test_period_round_trip_is_not_verified_as_unchanged():
    engine = Engine(generate("Easy"))
    engine.advance(1)
    engine.set_period("Night")
    engine.set_period(engine.original["period"])
    with pytest.raises(ValueError, match="period changed"):
        replay_inputs(engine.run().report())


def test_closure_at_zero_is_never_shifted_in_time():
    engine = Engine(generate("Easy"))
    engine.set_road("R03", True)
    with pytest.raises(ValueError, match="start of the run"):
        replay_inputs(engine.run().report())


def test_verified_modified_case_is_labelled_as_modified():
    engine = Engine(load_scenario(DATA / "cases/edge_closure_detour.json"))
    engine.advance(1)
    engine.set_road("D_B", True)
    evaluation, _, _, note = verify(engine.run().report())
    assert evaluation["complete"]
    assert "manual" in note.lower()


def test_internal_reroute_uses_the_exported_reverse_edge_ids():
    scenario = dict(name="Reverse detour", seed=0, period="Morning", deadline=20,
                    starts=["A", "C"], events=[dict(time=1, road="DX", blocked=True)],
                    zones=[dict(id=node, name=node, kind="Residential", x=i, y=0,
                                current=current, target=target)
                           for i, (node, current, target) in enumerate([
                               ("A", 6, 0), ("X", 0, 0), ("C", 144, 144), ("D", 0, 6)])],
                    roads=[dict(id=rid, u=u, v=v, km=1, base=minutes, multiplier=1, blocked=False)
                           for rid, u, v, minutes in [
                               ("XA", "X", "A", 2), ("DX", "D", "X", 2),
                               ("CX", "C", "X", 3), ("DC", "D", "C", 3)]])
    report = Engine(scenario).run().report()
    evaluation, case, _, _ = verify(report)
    assert evaluation["complete"] and evaluation["makespan_minutes"] == 8
    assert report["reroutes"] == [dict(at_minute=2, truck_id="V1", node_id="X", station_id="D",
                                       closed_edge_ids=["DX~"], old_edge_ids=["DX~"],
                                       new_edge_ids=["CX~", "DC~"])]
    assert {"DX~", "CX~", "DC~"} <= {edge["id"] for edge in case["edges"]}
