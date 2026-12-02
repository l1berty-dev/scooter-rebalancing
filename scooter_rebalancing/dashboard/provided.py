"""Explain and expose the supplied benchmark tools without editing their source."""
from html import escape

import streamlit as st
import streamlit.components.v1 as components

from ..replay import VISUALIZER, check, prefilled_html, replay_inputs
from . import session


def isolated_visualizer_html(source):
    return ('<iframe title="Provided benchmark visualizer" sandbox="allow-scripts allow-downloads" '
            'style="width:100%;height:860px;border:0;border-radius:14px" '
            f'srcdoc="{escape(source, quote=True)}"></iframe>')


def _slug(name):
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name).strip("._") or "run"


def render_replay():
    """Open the finished run in the other team's visualizer, already loaded."""
    report = session.state.engine.report()
    if not report["finished"]:
        st.markdown("The benchmark team's visualizer replays a **finished** run. "
                    "Finish the run here, or in the Simulation tab after closing roads, to open it.")
        st.button("Run to end and open replay", key="solve_for_visualizer", type="primary",
                  on_click=session.finish_run)
        return
    try:
        case, solution, note = replay_inputs(report)
        evaluation = check(case, solution)
    except (ValueError, KeyError) as exc:
        st.warning(f"This run cannot be replayed in the benchmark visualizer. {exc}")
        return
    if not VISUALIZER.is_file():
        st.warning("The provided HTML viewer is missing from this installation.")
        return
    reroutes = report["reroutes"]
    status = "complete" if evaluation["complete"] else "incomplete"
    info, download = st.columns([4, 1.2], vertical_alignment="center")
    info.markdown(f'Supplied evaluator: **{status}** · {evaluation["distance_km"]:.2f} km · '
                  f'{evaluation["makespan_minutes"]:.2f} min · {len(reroutes)} replans after closures')
    html = prefilled_html(case, solution, reroutes, VISUALIZER.read_text(encoding="utf-8"))
    download.download_button("Download replay (HTML)", html, file_name=f'{_slug(case["id"])}.replay.html',
                             mime="text/html", key="download_replay", on_click="ignore", width="stretch",
                             help="One offline file with the viewer, case, our solution and replans.")
    makespan = report["metrics"]["makespan"]
    if makespan is not None and abs(makespan - evaluation["makespan_minutes"]) > 1e-6:
        st.caption(f"Our simulator finished at {makespan:.2f} min. The viewer has no waiting action, "
                   "so vans that waited for a new assignment start earlier there. Distances are identical.")
    if note:
        st.caption(note)
    components.html(isolated_visualizer_html(html), height=880, scrolling=False)
    st.caption("Viewer by the benchmark team, used unchanged. Press Start or Space to play; click a station for details.")


def render_evaluation_guide():
    st.subheader("What belongs to whom")
    st.table([
        {"Part": "Provided benchmark cases", "Owner": "Other teams", "Role": "1,000 fixed cities with stock, targets, vans, traffic, deadlines and closures."},
        {"Part": "Route planning and simulation", "Owner": "Our team", "Role": "Greedy allocation, UCS paths, hill climbing, live road changes and route sheets."},
        {"Part": "Provided evaluator", "Owner": "Other teams", "Role": "Replays our submitted roads and checks stock, van capacity, closures and the deadline."},
        {"Part": "Provided visualizer", "Owner": "Other teams", "Role": "Replays the input case with our solution and replan log in the Replay tab."},
    ])
    st.markdown("**A successful result** resolves every station's deficit, leaves all vans empty and meets the deadline. "
                "Compare total fleet distance and the last van's completion time after checking these conditions.")
    st.markdown("**Our demonstration scenarios** are extra examples for showing a manual closure, heavy traffic, "
                "an unreachable destination or a missed deadline. They do not replace the supplied benchmark.")
    st.markdown("**A reproducibility seed** is just a number used to generate the same demonstration city again. "
                "It does not select an algorithm and is not needed to run a provided case.")
    st.markdown("**Road closures:** the shared cases contain scheduled events. To demonstrate a new event arriving during a trip, "
                "choose Our demonstration scenarios → Road closure, step to minute 7 and close R03. "
                "The van finishes its current crossing and replans from the next junction. "
                "After Run to end, the Replay tab shows the same closure and the ⟳ replan in the benchmark visualizer.")
    with st.expander("Technical details and benchmark format"):
        st.caption(f'Input ID: {session.state.engine.original["name"]}')
        st.markdown("Solutions contain explicit `edge_ids`, so the provided evaluator checks our own paths. "
                    "Verified downloads also match each van's actual road and stop times. "
                    "The planners are heuristics; successful replay does not prove a global optimum.")
