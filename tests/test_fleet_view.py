"""Fleet recommendations explain actual completion, deadlines and marginal gains."""
import pytest

from scooter_rebalancing.dashboard import fleet
from scooter_rebalancing.visuals import fleet_chart


def rows():
    return [dict(vans=n, makespan=t, deadline=180, total_distance=km,
                 remaining_imbalance=0, deadline_met=t <= 180)
            for n, t, km in [(2, 301, 59.17), (3, 246, 73.64), (4, 119, 49.51), (5, 119, 49.51)]]


def test_recommendation_explains_smaller_and_next_larger_fleet():
    verdict = fleet.fleet_verdict(rows(), 4, initial_deficit=30)
    assert verdict["title"] == "4 vans are enough"
    assert verdict["finish"] == 119 and verdict["margin"] == 61
    assert "3 vans" in verdict["reason"] and "66.0 min late" in verdict["reason"]
    assert "5 vans" in verdict["extra"] and "no improvement" in verdict["extra"]


def test_more_vans_can_be_faster_but_drive_farther():
    cases = rows()
    cases[-1].update(makespan=100, total_distance=60)
    verdict = fleet.fleet_verdict(cases, 4, initial_deficit=30)
    assert "19.0 min earlier" in verdict["extra"]
    assert "10.49 km more" in verdict["extra"]


def test_incomplete_is_never_presented_as_zero_minutes_or_on_time():
    cases = rows()
    cases[0].update(makespan=None, remaining_imbalance=8, deadline_met=False)
    table = fleet.comparison_rows(cases, 4)
    assert table[0]["Outcome"] == "Incomplete"
    assert table[0]["Finish (min)"] is None
    assert table[0]["Deadline margin (min)"] is None
    assert table[0]["Undelivered scooters"] == 8
    assert table[1]["Outcome"] == "Late"
    assert table[1]["Deadline margin (min)"] == -66
    assert table[2]["Outcome"] == "Recommended, on time"


def test_all_late_has_no_recommended_fleet():
    cases = rows()
    for row in cases:
        row.update(deadline=100, deadline_met=False)
    verdict = fleet.fleet_verdict(cases, None, initial_deficit=30)
    assert verdict["kind"] == "late"
    assert "No tested fleet meets the deadline" == verdict["title"]
    assert "19.0 min late" in verdict["reason"]
    assert verdict["finish"] is None


def test_all_incomplete_explains_remaining_deliveries():
    cases = rows()
    for row in cases:
        row.update(makespan=None, remaining_imbalance=8, deadline_met=False)
    verdict = fleet.fleet_verdict(cases, None, initial_deficit=30)
    assert verdict["kind"] == "incomplete"
    assert "8 scooters" in verdict["reason"]
    assert all(r["Outcome"] == "Incomplete" for r in fleet.comparison_rows(cases, None))


def test_already_balanced_does_not_claim_two_vans_are_needed():
    cases = rows()
    for row in cases:
        row.update(makespan=0, total_distance=0, deadline_met=True)
    verdict = fleet.fleet_verdict(cases, 2, initial_deficit=0)
    assert verdict["kind"] == "balanced"
    assert verdict["title"] == "No transfers are needed"
    assert verdict["finish"] is None


def test_time_chart_always_shows_deadline_even_when_there_is_plenty_of_time():
    cases = rows()
    for row in cases:
        row.update(makespan=5, deadline=420, deadline_met=True)
    chart = fleet_chart(cases, 2)
    assert any(shape.y0 == 420 and shape.y1 == 420 for shape in chart.layout.shapes)
    assert chart.layout.yaxis.range[1] > 420


def test_distance_chart_marks_incomplete_routes_and_does_not_plot_a_deadline():
    cases = rows()
    cases[0].update(makespan=None, remaining_imbalance=8, deadline_met=False)
    chart = fleet_chart(cases, 4, metric="distance")
    assert list(chart.data[0].y) == pytest.approx([59.17, 73.64, 49.51, 49.51])
    assert "incomplete" in chart.data[0].text[0].lower()
    assert not chart.layout.shapes
