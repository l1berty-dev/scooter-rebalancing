"""Explain independent fleet-size trials as a dispatch decision."""
from html import escape
from math import isclose

import pandas as pd
import streamlit as st

from ..visuals import fleet_chart
from . import session


def comparison_rows(rows, recommended):
    """Keep unfinished delivery times and deadline margins unknown, not zero."""
    table = []
    for row in sorted(rows, key=lambda r: r["vans"]):
        complete = row["remaining_imbalance"] == 0 and row["makespan"] is not None
        outcome = "Incomplete" if not complete else "On time" if row["deadline_met"] else "Late"
        if complete and row["deadline_met"] and row["vans"] == recommended:
            outcome = "Recommended, on time"
        table.append({"Vans": row["vans"], "Outcome": outcome,
                      "Finish (min)": round(row["makespan"], 1) if complete else None,
                      "Deadline margin (min)": round(row["deadline"] - row["makespan"], 1) if complete else None,
                      "Distance (km)": round(row["total_distance"], 2),
                      "Undelivered scooters": row["remaining_imbalance"]})
    return table


def _extra_fleet(row, larger):
    prefix = f'{larger["vans"]} vans'
    if larger["remaining_imbalance"] or larger["makespan"] is None:
        return f'{prefix} still leave {larger["remaining_imbalance"]} scooters undelivered.'
    minutes = larger["makespan"] - row["makespan"]
    km = larger["total_distance"] - row["total_distance"]
    if isclose(minutes, 0, abs_tol=1e-8) and isclose(km, 0, abs_tol=1e-8):
        return f'{prefix} give no improvement in completion time or distance.'
    time = (f'finish {abs(minutes):.1f} min {"earlier" if minutes < 0 else "later"}'
            if abs(minutes) > 1e-8 else "finish at the same time")
    distance = (f'drive {abs(km):.2f} km {"less" if km < 0 else "more"}'
                if abs(km) > 1e-8 else "drive the same distance")
    return f'{prefix} {time} and {distance}.'


def fleet_verdict(rows, recommended, initial_deficit):
    """Recommendation is the smallest successful tested fleet, not a global optimum."""
    result = dict(kind="recommended", title="", reason="", extra="", finish=None, margin=None, distance=None)
    ordered = sorted(rows, key=lambda r: r["vans"])
    if initial_deficit == 0:
        return dict(result, kind="balanced", title="No transfers are needed",
                    reason="All stations already meet their targets. The vans can stay parked.")
    chosen = next((r for r in ordered if r["vans"] == recommended and r["deadline_met"]
                   and r["remaining_imbalance"] == 0 and r["makespan"] is not None), None)
    if chosen:
        result.update(title=f'{recommended} vans are enough', finish=chosen["makespan"],
                      margin=chosen["deadline"] - chosen["makespan"], distance=chosen["total_distance"])
        smaller = [r for r in ordered if r["vans"] < recommended]
        if smaller:
            previous = smaller[-1]
            if previous["remaining_imbalance"]:
                result["reason"] = f'{previous["vans"]} vans leave {previous["remaining_imbalance"]} scooters undelivered.'
            else:
                late = previous["makespan"] - previous["deadline"]
                result["reason"] = f'{previous["vans"]} vans finish {late:.1f} min late.'
        else:
            result["reason"] = "The smallest tested fleet already completes every delivery within the deadline."
        larger = next((r for r in ordered if r["vans"] > recommended), None)
        result["extra"] = _extra_fleet(chosen, larger) if larger else "This is the largest tested fleet."
        return result
    completed = [r for r in ordered if r["remaining_imbalance"] == 0 and r["makespan"] is not None]
    if completed:
        fastest = min(completed, key=lambda r: r["makespan"])
        return dict(result, kind="late", title="No tested fleet meets the deadline",
                    reason=f'Even the fastest tested fleet ({fastest["vans"]} vans) finishes '
                           f'{fastest["makespan"] - fastest["deadline"]:.1f} min late.',
                    extra="Review the deadline, road conditions or starting positions.")
    remaining = min(r["remaining_imbalance"] for r in ordered)
    return dict(result, kind="incomplete", title="No tested fleet completes all deliveries",
                reason=f'At least {remaining} scooters remain undelivered in every tested fleet.',
                extra="Review road connectivity and starting positions before adding more vans.")


def _render_verdict(verdict):
    metrics = ""
    if verdict["finish"] is not None:
        metrics = f'''<dl class="fleet-metrics">
            <div><dt>Finish</dt><dd>{verdict["finish"]:.1f} <small>min</small></dd></div>
            <div><dt>Time to spare</dt><dd>{max(0., verdict["margin"]):.1f} <small>min</small></dd></div>
            <div><dt>Total distance</dt><dd>{verdict["distance"]:.2f} <small>km</small></dd></div>
        </dl>'''
    extra = f'<p class="fleet-extra">{escape(verdict["extra"])}</p>' if verdict["extra"] else ""
    st.html(f'''<section class="fleet-verdict fleet-{verdict["kind"]}" aria-label="Fleet recommendation">
        <h2>{escape(verdict["title"])}</h2>
        <p>{escape(verdict["reason"])}</p>{metrics}
        {extra}
    </section>''')


def render_fleet_comparison():
    state = st.session_state
    scenario = state.engine.original
    deadline = scenario["deadline"]
    initial_deficit = sum(max(0, z["target"] - z["current"]) for z in scenario["zones"])
    st.subheader("How many vans do you need?")
    st.caption(f'Original scenario: {scenario["name"]}. Deadline: {deadline:g} min. '
               'Each fleet starts from the beginning, includes scheduled closures and excludes live changes.')
    st.button("Compare 2–5 vans", key="compare_fleets", type="primary", on_click=session.run_fleet,
              help="Run the same starting stock, traffic, deadline and scheduled road events with two to five vans.")
    if state.fleet_result is None:
        st.caption("Find the smallest tested fleet that completes all deliveries before the deadline. "
                   "Your current simulation will keep its progress.")
        return
    rows, recommended = state.fleet_result
    verdict = fleet_verdict(rows, recommended, initial_deficit)
    _render_verdict(verdict)
    effective_recommendation = recommended if verdict["kind"] == "recommended" else None
    st.caption("Recommended means the smallest successful fleet among 2–5 vans with these starting positions. "
               f'The original scenario uses {len(scenario["starts"])} vans.')
    st.dataframe(pd.DataFrame(comparison_rows(rows, effective_recommendation)), hide_index=True, width="stretch",
                 column_config={"Finish (min)": st.column_config.NumberColumn(format="%.1f"),
                                "Deadline margin (min)": st.column_config.NumberColumn(
                                    format="%+.1f", help="Positive: time to spare. Negative: minutes late. Blank: deliveries unfinished."),
                                "Distance (km)": st.column_config.NumberColumn(format="%.2f")})
    if initial_deficit:
        with st.container(key="fleet_charts"):
            time_panel, distance_panel = st.columns(2, gap="large")
            with time_panel:
                st.markdown("#### Time to finish")
                st.plotly_chart(fleet_chart(rows, effective_recommendation), key="fleet_time_chart", theme=None,
                                config={"displayModeBar": False})
            with distance_panel:
                st.markdown("#### Total distance")
                st.plotly_chart(fleet_chart(rows, effective_recommendation, metric="distance"),
                                key="fleet_distance_chart", theme=None, config={"displayModeBar": False})
        st.caption("Incomplete fleets have no finish time. Their distance includes only the driving they completed.")
    with st.expander("How this comparison works"):
        st.write("Every option is an independent simulation using our Greedy + Hill Climbing planner. "
                 "The selected case's starting stock, targets, traffic and scheduled closures stay the same. "
                 "Manual road edits and period changes from the live simulation are not included.")
        st.write("Vans shared by two options keep their starting positions. Extra vans use fixed additional starts; "
                 "we do not optimize depot placement. Changing the fleet size creates a what-if scenario, "
                 "not an official score for the unchanged supplied benchmark.")
