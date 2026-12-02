"""Dispatch metrics, map, event log and fleet comparison."""

from html import escape

import pandas as pd
import streamlit as st

from ..replay import prefilled_html, verify
from ..reporting import PLAN_COLUMNS, allocation_plan
from ..visuals import BALANCED, CLOSED_ROAD, DEFICIT, HEAVY_TRAFFIC, SURPLUS, fleet_chart, van_color
from . import livemap, session
from .controls import render_road_controls
from .results import render_downloads, render_route_sheets

state = st.session_state


def _verification(engine):
    """Evaluator check of a finished run, cached for reruns of the same state."""
    key = (id(engine), round(engine.time, 9), len(engine.events), len(engine.manual_road_changes))
    cached = state.get("verification")
    if cached and cached[0] == key:
        return cached[1]
    result = None
    if engine.finished:
        try:
            evaluation, case, solution, _ = verify(engine.report())
            result = dict(evaluation=evaluation, html=prefilled_html(case, solution, engine.report()["reroutes"]),
                          name=case["id"])
        except (ValueError, KeyError) as exc:
            result = dict(error=str(exc))
    state.verification = (key, result)
    return result


def render_summary(snap):
    metrics = snap["metrics"]
    mode = snap["status"]
    if mode == "Running" and not state.playing:
        mode = "Paused"
    makespan = metrics["makespan"]
    completion = "—" if makespan is None else f"{makespan:.1f} min"
    remaining = metrics["remaining_imbalance"]
    progress = int(round(metrics["progress"]))
    deadline_status = metrics["deadline_status"]
    st.html(f"""
        <section class="run-summary" aria-label="Results">
            <div class="section-heading">
                <h2>Results</h2>
                <span class="run-state state-{mode.lower()}">{mode}</span>
            </div>
            <div class="deficit">
                <div class="deficit-heading"><span>Remaining deficit</span><strong>{remaining} scooters</strong></div>
                <progress value="{progress}" max="100" aria-label="Deficit resolved"></progress>
                <small>{progress}% resolved · {metrics["replannings"]} replans</small>
            </div>
            <dl class="run-metrics">
                <div><dt>Metric 1 · last van finishes</dt><dd>{completion}</dd></div>
                <div><dt>Metric 2 · total distance</dt><dd>{metrics["total_distance"]:.2f} km</dd></div>
                <div><dt>Deadline +{snap["deadline"]:g} min</dt><dd class="deadline-{deadline_status.lower()}">{deadline_status}</dd></div>
            </dl>
        </section>
        """)
    if mode == "Stalled":
        st.warning("No more transfers are possible on the current roads.")
    if deadline_status == "Missed":
        st.warning(f'Deadline missed by {metrics["lateness_minutes"]:.2f} min.')
    check = _verification(state.engine)
    if check and "evaluation" in check:
        result = check["evaluation"]
        if result["complete"]:
            st.success(f'✓ Checked by the shared benchmark evaluator: '
                       f'{result["distance_km"]:.2f} km · {result["makespan_minutes"]:.2f} min')
        else:
            st.warning("The shared evaluator reports an incomplete solution.")
        st.download_button("Replay in benchmark viewer (HTML)", check["html"], file_name=f'{check["name"]}.replay.html',
                           mime="text/html", key="download_replay", on_click="ignore", width="stretch",
                           help="The other team's visualizer with this run preloaded. Opens offline in any browser.")
    elif check and "error" in check:
        st.caption(f'Shared evaluator: {check["error"]}')


def map_panel(snap):
    roads = snap["roads"]
    closed = sum(road["blocked"] for road in roads)
    closed_class = " is-closed" if closed else ""
    with st.container(key="road_network"):
        st.html(f"""
            <div class="section-heading map-heading">
                <div><h2>Road network</h2><p>{snap["metrics"]["zones"]} zones, {len(roads)} roads</p></div>
                <span class="closure-count{closed_class}">{closed} closed</span>
            </div>
            """)
        options = ["all", *(van["id"] for van in snap["vans"]), "none"]
        if state.get("route_focus") not in options:
            state.route_focus = "all"
        st.radio("Routes on map", options, key="route_focus", horizontal=True,
                 format_func=lambda value: {"all": "All vans", "none": "Hide routes"}.get(value, value),
                 help="Show the remaining route of one van to read busy maps more easily.")
        livemap.render(session.map_html())
        st.caption("Lines: routes still ahead · dashed rings: next stops · cells under a van: its load. Hover for details.")
        items = [f'<span><i class="swatch" style="background:{color}"></i>{label}</span>'
                 for label, color in (("Surplus +", SURPLUS), ("Deficit −", DEFICIT), ("Balanced", BALANCED))]
        items.extend([
            f'<span><i class="line-key" style="--key-color:{HEAVY_TRAFFIC}"></i>Heavy traffic</span>',
            f'<span><i class="line-key closed-key" style="--key-color:{CLOSED_ROAD}"></i>Closed</span>',
            '<span><b style="color:#f5b54a">⟳</b>&nbsp;Replan</span>',
            '<span><i class="line-key" style="--key-color:#e3eef4"></i>Ring: stock vs target</span>',
        ])
        for index, van in enumerate(snap["vans"]):
            color = van_color(index)
            items.append(f'<span><i class="line-key" style="--key-color:{color}"></i>{escape(van["id"])}</span>')
        st.html('<div class="legend">' + ''.join(items) + '</div>')


def allocation_table():
    rows = allocation_plan(state.engine)
    if not rows:
        st.caption("Every station already meets its target. No transfers are needed.")
        return
    st.caption("Which van serves which station and how many scooters it moves. "
               "Times are minutes from the start and include scheduled closures.")
    st.dataframe(pd.DataFrame(rows, columns=PLAN_COLUMNS), hide_index=True, width="stretch",
                 height=min(38 + 35 * len(rows), 420),
                 column_config={"Time (min)": st.column_config.NumberColumn(format="%.1f")})


def event_table(snap):
    events = snap["events"]
    if events:
        st.dataframe(pd.DataFrame([{"Time (+min)": round(event["time"], 2),
                                    "Event": event["type"], "Details": event["message"]}
                                   for event in reversed(events)]), hide_index=True, width="stretch", height=320)
    else:
        st.caption("No events yet.")


def render_dispatch():
    if state.pop("refresh_controls", False) or session.update_playback():
        st.rerun()
    snap = state.engine.snapshot()
    snap["directed"] = state.engine.original.get("directed", False)
    with st.container(key="dispatch_layout"):
        network, summary = st.columns([2.35, 1], gap="medium")
        with network:
            map_panel(snap)
            render_road_controls(snap)
        with summary:
            render_summary(snap)
    plan, sheets, log = st.tabs(["Allocation plan", "Route sheets", f'Event log ({len(snap["events"])})'])
    with plan:
        allocation_table()
    with sheets:
        render_route_sheets(state.engine)
        render_downloads(state.engine, snap)
    with log:
        event_table(snap)


def render_fleet_comparison():
    benchmark = state.engine.original
    st.subheader("Compare fleet sizes")
    st.caption(f'Same starting stock, roads and {benchmark["deadline"]:g}-minute deadline for two to five vans.')
    st.button("Compare fleets", key="compare_fleets", type="primary", on_click=session.run_fleet)
    if state.fleet_result is not None:
        comparisons, recommended = state.fleet_result
        if recommended:
            st.success(f"Smallest fleet to meet the deadline: {recommended} vans.")
        else:
            st.warning("None of the tested fleets resolves every deficit by the deadline.")
        if any(row["makespan"] is not None for row in comparisons):
            st.plotly_chart(fleet_chart(comparisons, recommended), key="fleet_chart", theme=None,
                            config={"displayModeBar": False})
        st.dataframe(pd.DataFrame([{"Vans": r["vans"], "Makespan (min)": r["makespan"],
                                    "Distance (km)": round(r["total_distance"], 2),
                                    "Remaining deficit": r["remaining_imbalance"],
                                    "Deadline met": r["deadline_met"],
                                    "Utilization (%)": round(r["fleet_utilization"], 1)}
                                   for r in comparisons]), hide_index=True, width="stretch")
