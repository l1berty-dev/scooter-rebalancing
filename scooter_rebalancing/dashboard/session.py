"""Session state and widget callbacks."""

import json
from time import monotonic
from uuid import uuid4

import streamlit as st

from ..benchmark import fleet_comparison, load_scenario, parse_scenario
from ..city import generate
from ..engine import HILL, Engine
from ..shared import DATA, load_manifest
from . import livemap

DEFAULT_CASE = "easy_daytime_s11"
state = st.session_state


@st.cache_data(show_spinner=False)
def shared_index():
    manifest = load_manifest()
    return {entry["id"]: entry["file"] for entry in manifest["cases"]}


def activate(scenario):
    state.engine = Engine(scenario, state.algorithm)
    state.run_id = uuid4().hex
    state.playing = False
    state.period_input = scenario["period"]
    state.fleet_result = None
    state.config_scooters = sum(z["current"] for z in scenario["zones"])
    state.config_vans = len(scenario["starts"])
    state.config_seed = scenario["seed"]
    state.pop("road_selection", None)
    state.pop("error", None)
    state.pop("map_event", None)
    state.pop("map_cache", None)
    state.pop("verification", None)


def select_benchmark():
    # Streamlit discards widgets hidden by a source change. Keep their choices separately.
    for key in ("shared_case", "benchmark_choice"):
        if key in state:
            state[f"saved_{key}"] = state[key]
    if state.dataset == "Shared v2":
        case_id = state.get("shared_case", state.get("saved_shared_case", DEFAULT_CASE))
        state.shared_case = case_id
        activate(load_scenario(DATA / shared_index()[case_id]))
    elif state.dataset == "Imported JSON":
        activate(state.imported)
    else:
        state.benchmark_choice = state.get("benchmark_choice", state.get("saved_benchmark_choice", "Medium"))
        activate(generate(state.benchmark_choice))


def configure():
    if state.dataset == "Internal":
        activate(generate(
            state.benchmark_choice,
            seed=state.config_seed,
            total=state.config_scooters,
            vans=state.config_vans,
            period=state.period_input,
        ))


def import_uploaded():
    file = state.get("uploaded_json")
    if file is None:
        return
    try:
        scenario = parse_scenario(json.loads(file.getvalue()))
    except (ValueError, KeyError, TypeError) as exc:
        state.error = f"Could not load benchmark. {exc}"
        return
    state.imported = scenario
    state.dataset = "Imported JSON"
    activate(scenario)


def change_period():
    update_playback()
    state.engine.set_period(state.period_input)


def reset_run():
    activate(state.engine.original)


def toggle_run():
    if state.playing:
        update_playback()
        state.playing = False
        return
    if state.engine.finished:
        return
    state.playing = True
    state.last_tick = monotonic()
    state.play_speed = state.speed
    state.play_started = state.last_tick


def update_playback():
    """Advance the clock and report whether playback just finished."""
    if not state.playing:
        return False
    now = monotonic()
    elapsed = now - state.last_tick
    if elapsed > 0:
        state.engine.advance(elapsed * state.get("play_speed", state.speed))
        state.last_tick = now
    if state.engine.finished:
        state.playing = False
        return True
    return False


def change_speed():
    """Keep progress at the old speed, then continue at the new one."""
    if state.playing:
        update_playback()
    state.play_speed = state.speed


# Animated map. The browser animates a timeline; the HTML must stay identical between
# reruns of one playback segment, or the iframe reloads and the animation restarts.
def _map_signature(playing):
    engine = state.engine
    base = (state.run_id, len(engine.manual_road_changes), engine.period, state.get("route_focus", "all"))
    if playing:
        return base + ("play", state.get("play_speed", state.speed), state.get("play_started"))
    return base + ("still", round(engine.time, 9), len(engine.events), engine.replannings)


def map_html():
    playing = state.playing
    key = _map_signature(playing)
    cached = state.get("map_cache")
    if cached and cached[0] == key:
        return cached[1]
    focus = state.get("route_focus", "all")
    if playing:
        html = livemap.build(state.engine, end=None, rate=state.get("play_speed", state.speed),
                             focus=focus, server_clock=True, run_id=state.run_id)
    else:
        html = livemap.build(state.engine, focus=focus, run_id=state.run_id)
    state.map_cache = (key, html)
    return html


def step_run():
    state.playing = False
    engine = state.engine
    # Animate the minute over 0.6 s from the state before it.
    html = livemap.build(engine, start=engine.time, end=engine.time + 1.0, rate=1 / 0.6,
                         focus=state.get("route_focus", "all"), run_id=state.run_id)
    engine.advance(1.0)
    state.map_cache = (_map_signature(False), html)


def finish_run():
    update_playback()
    state.playing = False
    state.engine.run()


def set_road(blocked):
    update_playback()
    if state.engine.set_road(state.road_selection, blocked):
        state.refresh_controls = True


def map_road_click(event=None):
    """Apply one map action, ignoring old iframe values after reruns or resets."""
    event = state.get("dispatch_map") if event is None else event
    if (not isinstance(event, dict) or event.get("run_id") != state.run_id
            or not isinstance(event.get("event_id"), str) or not event["event_id"]
            or event["event_id"] == state.get("map_event")
            or event.get("road") not in state.engine.roads
            or not isinstance(event.get("blocked"), bool)):
        return
    state.map_event = event["event_id"]
    state.road_selection = event["road"]
    set_road(event["blocked"])


def run_fleet():
    state.fleet_result = fleet_comparison(state.engine.original, state.algorithm)


def available_datasets():
    datasets = ["Shared v2", "Internal"] if (DATA / "manifest.json").is_file() else ["Internal"]
    if "imported" in state:
        datasets.append("Imported JSON")
    return datasets


def initialize():
    if "engine" in state:
        if state.algorithm != HILL or hasattr(state.engine, "settings"):
            state.algorithm = HILL
            activate(state.engine.original)
        if "run_id" not in state:
            state.run_id = uuid4().hex
        return
    state.algorithm = HILL
    state.dataset = available_datasets()[0]
    state.benchmark_choice = "Medium"
    state.shared_case = DEFAULT_CASE
    select_benchmark()
