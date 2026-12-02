"""The benchmark visualizer receives our case, solution and replan log unchanged."""
import json

from scooter_rebalancing.benchmark import load_scenario
from scooter_rebalancing.city import generate
from scooter_rebalancing.engine import Engine
from scooter_rebalancing.replay import VISUALIZER, check, prefilled_html, replay_inputs
from scooter_rebalancing.shared import DATA


def test_reference_closure_matches_the_visualizer_guide():
    engine = Engine(load_scenario(DATA / "cases" / "edge_closure_detour.json")).run()
    report = engine.report()
    assert report["reroutes"] == [dict(at_minute=1, truck_id="v0", node_id="X", station_id="d",
                                       closed_edge_ids=["X_D"], old_edge_ids=["X_D"],
                                       new_edge_ids=["X_C", "C_D"])]
    case, solution, _ = replay_inputs(report)
    evaluation = check(case, solution)
    assert evaluation["complete"] and evaluation["distance_km"] == 4.9 and evaluation["makespan_minutes"] == 8


def test_manual_closure_is_added_to_the_replayed_case():
    engine = Engine(generate("Road closure"))
    engine.advance(7)
    engine.set_road("R03", True)
    report = engine.run().report()
    case, solution, note = replay_inputs(report)
    assert any(event["at_minute"] == 7 and "R03" in event["edge_ids"] for event in case["events"])
    evaluation = check(case, solution)
    assert evaluation["complete"] and abs(evaluation["distance_km"] - report["metrics"]["total_distance"]) < 1e-9
    assert note == ""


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
