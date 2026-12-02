"""Playback callbacks use the clock at the moment of the user's action."""
from types import SimpleNamespace

import pytest

from scooter_rebalancing.city import generate
from scooter_rebalancing.dashboard import session
from scooter_rebalancing.engine import Engine


class State(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


@pytest.fixture
def playback(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    state = State(engine=Engine(generate("Road closure")), playing=False, speed=3,
                  algorithm="Greedy + Hill Climbing", road_selection="R03")
    monkeypatch.setattr(session, "state", state)
    monkeypatch.setattr(session, "monotonic", lambda: clock.now)
    session.toggle_run()
    return state, clock


def test_pause_preserves_time_since_last_refresh(playback):
    state, clock = playback
    clock.now += 1
    session.toggle_run()
    assert state.engine.time == pytest.approx(3)
    assert not state.playing
    clock.now += 5
    session.toggle_run()
    clock.now += 0.5
    session.update_playback()
    assert state.engine.time == pytest.approx(4.5)


def test_road_change_is_recorded_at_current_playback_time(playback):
    state, clock = playback
    clock.now += 1
    session.set_road(True)
    assert state.engine.time == pytest.approx(3)
    assert state.engine.manual_road_changes == [dict(time=3, road="R03", blocked=True)]
    assert state.playing


def test_speed_change_flushes_old_rate_even_for_short_interval(playback):
    state, clock = playback
    clock.now += 0.01
    state.speed = 0.5
    session.change_speed()
    clock.now += 2
    session.update_playback()
    assert state.engine.time == pytest.approx(1.03)


def test_period_change_flushes_playback_first(playback):
    state, clock = playback
    clock.now += 1
    state.period_input = "Night"
    session.change_period()
    assert state.engine.period_start == pytest.approx(3)
    assert state.engine.events[-1]["time"] == pytest.approx(3)


def test_stale_map_event_is_ignored_after_reset(playback):
    state, clock = playback
    state.run_id = "new-run"
    clock.now += 1
    session.map_road_click(dict(run_id="old-run", event_id="one", road="R03", blocked=True))
    assert not state.engine.manual_road_changes
    assert state.engine.time == 0


def test_map_click_changes_road_once_and_preserves_playback(playback):
    state, clock = playback
    state.run_id = "current"
    clock.now += 1
    event = dict(run_id="current", event_id="one", road="R03", blocked=True)
    session.map_road_click(event)
    clock.now += 1
    session.map_road_click(event)
    assert state.engine.manual_road_changes == [dict(time=3, road="R03", blocked=True)]
    assert state.playing and state.engine.time == pytest.approx(3)
    session.map_road_click(dict(event, event_id="two", blocked=False))
    assert not state.engine.roads["R03"]["blocked"]
    assert state.engine.manual_road_changes[-1]["time"] == pytest.approx(6)
