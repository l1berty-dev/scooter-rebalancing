"""Public simulation API, constraints, timing and export regression tests."""
import json
from copy import deepcopy

import pytest

from scooter_rebalancing.benchmark import fleet_comparison, load_scenario, write_json
from scooter_rebalancing.city import PERIODS, SCENARIOS, generate
from scooter_rebalancing.engine import Engine, GREEDY, HILL


def two_districts():
    # Two independent districts provide a unique schedule with hand-calculated totals.
    zones = [dict(id=node, name=node, kind="Residential", x=i, y=0, current=current, target=target)
             for i, (node, current, target) in enumerate([
                 ("A", 50, 40), ("B", 25, 35), ("C", 50, 40), ("D", 25, 35)])]
    return dict(name="Parallel", seed=1, period="Morning", deadline=9., zones=zones,
                starts=["A", "C"], events=[],
                roads=[dict(id="AB", u="A", v="B", km=9., base=2.5, multiplier=2., blocked=False),
                       dict(id="CD", u="C", v="D", km=3., base=3., multiplier=3., blocked=False)])


@pytest.mark.parametrize("deadline, blocked, future_event, expected, late", [
    (9., False, None, "Met", 0.),
    (8., False, None, "Missed", 1.),
    (9., True, None, "Unfinished", 0.),
    (9., True, 12., "Missed", 3.),
    (9., False, 20., "Met", 0.),
])
def test_deadline_outcome_uses_completion_time_or_unfinished_clock(
        deadline, blocked, future_event, expected, late):
    scenario = two_districts()
    scenario["deadline"] = deadline
    scenario["roads"][0]["blocked"] = blocked
    if future_event is not None:
        scenario["events"] = [dict(time=future_event, road="AB", blocked=True)]
    sim = Engine(scenario).run()
    assert sim.metrics()["deadline_status"] == expected
    assert sim.metrics()["lateness_minutes"] == pytest.approx(late)
    report = sim.report()
    assert report["time"] == sim.time
    assert report["finished"] is True


def test_pending_work_is_not_reported_as_a_missed_deadline():
    sim = Engine(two_districts())
    sim.advance(2.)
    assert sim.metrics()["deadline_status"] == "Pending"
    assert sim.metrics()["lateness_minutes"] == 0
    sim.advance(8.)
    assert sim.metrics()["deadline_status"] == "Met"


def test_already_balanced_run_meets_deadline_at_zero():
    scenario = two_districts()
    for zone in scenario["zones"]:
        zone["current"] = zone["target"]
    sim = Engine(scenario).run()
    assert sim.metrics()["deadline_status"] == "Met"
    assert sim.metrics()["lateness_minutes"] == 0


@pytest.mark.parametrize("algorithm", [GREEDY, HILL])
def test_parallel_clock_distance_services_and_capacity(algorithm):
    source = two_districts()
    original = deepcopy(source)
    sim = Engine(source, algorithm)
    assert sim.status == "Ready"
    start = sim.snapshot()
    assert start["metrics"]["remaining_imbalance"] == 20
    assert start["metrics"]["total_distance"] == 0
    assert [v["load"] for v in start["vans"]] == [0, 0]
    sim.advance(2.5)
    tick = sim.snapshot()
    assert tick["time"] == 2.5
    assert [v["edge"]["progress"] for v in tick["vans"]] == pytest.approx([0.5, 2.5/9])
    assert tick["metrics"]["total_distance"] == pytest.approx(4.5 + 2.5/3)
    assert [v["load"] for v in tick["vans"]] == [10, 10]
    assert sum(z["current"] for z in tick["zones"]) == 130
    sim.run()
    assert sim.time == 9
    m = sim.metrics()
    assert m["makespan"] == 9 and m["total_distance"] == 12
    assert m["deadline_met"] and m["remaining_imbalance"] == 0
    assert m["fleet_utilization"] == pytest.approx(100 * 14 / 18)
    sheets = sim.report()["route_sheets"]
    for s, path, duration in zip(sheets, (["A", "B"], ["C", "D"]), (5, 9)):
        assert s["visited_zones"] == path
        assert [x["delta"] for x in s["services"]] == [10, -10]
        assert s["services"][1]["path"] == path
        assert s["services"][1]["minutes"] == duration
        assert s["traversals"][0]["entered"] == 0
    assert source == original


def test_replan_preserves_committed_crossing_and_blocks_later_entries():
    sim = Engine(generate("Road closure"))
    sim.advance(1.)
    before = sim.snapshot()
    assert any(v["edge"] for v in before["vans"])
    first = sim.vans[0].crossing
    log_prefix = deepcopy(sim.events)
    assert sim.set_road(first.road_id, True)
    after = sim.snapshot()
    assert sim.vans[0].crossing == first
    assert [v["load"] for v in before["vans"]] == [v["load"] for v in after["vans"]]
    assert sim.events[:len(log_prefix)] == log_prefix
    assert before["metrics"]["total_distance"] == after["metrics"]["total_distance"]
    assert before["zones"] == after["zones"]
    assert not sim.set_road(first.road_id, True)
    sim.run()
    for sheet in sim.report()["route_sheets"]:
        assert all(e["road"] != first.road_id or e["entered"] < 1 for e in sheet["traversals"])


def test_demonstration_r03_has_detour_before_and_after_incident():
    sim = Engine(generate("Road closure", seed=42))
    sim.advance(1.)
    def uses(v, a, b):
        return any({x,y} == {a,b} for x,y in zip(v["route"], v["route"][1:]))
    assert any(uses(v, "Z03", "Z04") for v in sim.snapshot()["vans"])
    sim.set_road("R03", True)
    after = sim.snapshot()
    assert any(v["changed"] for v in after["vans"])
    assert not any(uses(v, "Z03", "Z04") for v in after["vans"])
    assert any(uses(v, "Z05", "Z04") for v in after["vans"])
    sim.run()
    assert sim.status == "Balanced" and sim.metrics()["replannings"] == 1


def test_scheduled_reopening_resumes_a_stranded_plan():
    s = two_districts()
    s["roads"][0]["blocked"] = True
    s["events"] = [dict(time=14., road="AB", blocked=False)]
    sim = Engine(s)
    sim.advance(10)
    assert sim.status == "Stalled" and sim.has_pending_events
    assert sim.metrics()["makespan"] is None
    sim.run()
    assert sim.status == "Balanced"
    assert sim.metrics()["makespan"] == 19 and not sim.metrics()["deadline_met"]


def test_loaded_van_recovery_and_period_change_from_actual_state():
    s = two_districts()
    sim = Engine(s)
    sim.advance(2.)
    before = sim.snapshot()
    sim.set_road("AB", True)
    sim.set_period("Evening")
    after = sim.snapshot()
    assert [z["current"] for z in after["zones"]] == [z["current"] for z in before["zones"]]
    assert [v["edge"] for v in after["vans"]] == [v["edge"] for v in before["vans"]]
    assert after["period_start"] == 2
    assert after["deadline"] == 2 + PERIODS["Evening"]
    assert after["roads"][0]["blocked"]
    assert before["roads"][0]["time"] != after["roads"][0]["time"]
    sim.run()
    assert sim.time >= 9
    assert sum(sim.current.values()) + sum(v.load for v in sim.vans) == sim.total


def test_edge_blocked_before_departures_at_the_same_instant():
    s = two_districts()
    s["events"] = [dict(time=0., road="AB", blocked=True)]
    sim = Engine(s).run()
    assert sim.status == "Stalled"
    assert all(e["road"] != "AB" for v in sim.vans for e in v.traversals)


@pytest.mark.parametrize("name", SCENARIOS)
@pytest.mark.parametrize("algorithm", [GREEDY, HILL])
def test_scenario_replay_terminates_without_invariant_violations(name, algorithm):
    s = generate(name, seed=42)
    sim = Engine(s, algorithm).run()
    report = sim.report()
    assert sum(sim.current.values()) + sum(v.load for v in sim.vans) == sim.total
    assert all(v["final_load"] >= 0 for v in report["route_sheets"])
    for sheet in report["route_sheets"]:
        load = 0
        for service in sheet["services"]:
            load += service["delta"]
            assert 0 <= load <= 10
            assert load == service["load_after"]
        assert sum(e["km"] for e in sheet["traversals"]) == pytest.approx(sheet["km"])
    assert sim.metrics()["total_distance"] == pytest.approx(sum(v.km for v in sim.vans))
    if name == "Unreachable":
        assert sim.status == "Stalled" and sim.metrics()["makespan"] is None
    else:
        assert sim.status == "Balanced" and sim.current == sim.target
    if name == "Short deadline":
        assert not sim.metrics()["deadline_met"]
    if name == "Already balanced":
        assert sim.metrics()["makespan"] == sim.metrics()["total_distance"] == 0
    assert [e["time"] for e in sim.events] == sorted(e["time"] for e in sim.events)


def test_fleet_recommendation_and_external_json(tmp_path):
    s = two_districts()
    path = tmp_path / "example.json"
    write_json(path, s)
    assert load_scenario(path) == s
    rows, recommendation = fleet_comparison(s)
    assert recommendation == 2 and [r["vans"] for r in rows] == [2,3,4,5]
    s["deadline"] = 1
    assert fleet_comparison(s)[1] is None
    s["zones"][0]["target"] += 1
    path.write_text(json.dumps(s))
    with pytest.raises(ValueError):
        load_scenario(path)
