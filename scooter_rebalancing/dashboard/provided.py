"""Explain and expose the supplied benchmark tools without editing their source."""
import io
import json
import zipfile
from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from ..reporting import evaluated_solution
from . import session

VISUALIZER = Path(__file__).resolve().parents[2] / "shared" / "vizualizator.html"


def isolated_visualizer_html(source):
    return ('<iframe title="Provided benchmark visualizer" sandbox="allow-scripts allow-downloads" '
            'style="width:100%;height:920px;border:0" '
            f'srcdoc="{escape(source, quote=True)}"></iframe>')


def visualizer_bundle(case, solution, evaluation):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in (("case.json", case), ("solution.json", solution), ("evaluation.json", evaluation)):
            archive.writestr(name, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))
        archive.writestr("READ_ME.txt", "These are the provided input and our verified solution.\n"
                         "In the provided visualizer, load case.json as Case JSON and solution.json as Solution JSON.\n"
                         "Press Start to replay. evaluation.json records the independent evaluator results.\n")
    return stream.getvalue()


def render_provided_visualizer():
    st.subheader("Replay our result in the other team's visualizer")
    st.markdown("The supplied HTML is a **viewer**, not our solver. It animates the case and solution files you load. "
                "Our own simulation is in the first tab. The viewer below is embedded from the original file without editing it.")
    report = session.state.engine.report()
    case = report["scenario"].get("source_case")
    if not isinstance(case, dict) or case.get("version") != 2:
        st.info("Select Provided benchmark cases in the sidebar to prepare files for this viewer.")
    else:
        solution, evaluation, reason = evaluated_solution(report)
        if solution is None:
            st.button("Calculate this case for the visualizer", key="solve_for_visualizer", on_click=session.finish_run,
                      disabled=report["finished"])
            st.caption(reason)
        else:
            st.success(f'Our solution passes the provided evaluator: {evaluation["distance_km"]:.2f} km, '
                       f'{evaluation["makespan_minutes"]:.2f} min, no remaining deficit.')
            st.download_button("Download visualizer files (ZIP)", visualizer_bundle(case, solution, evaluation),
                               file_name="visualizer-files.zip", mime="application/zip", key="visualizer_bundle", on_click="ignore")
    st.markdown("1. Calculate the case above and download the ZIP.\n"
                "2. Extract it. In the viewer, choose **case.json** under **Case JSON** and **solution.json** under **Solution JSON**.\n"
                "3. Press **Start** inside the viewer. Its distance and completion time should match our result.")
    if VISUALIZER.is_file():
        st.download_button("Download original visualizer (HTML)", VISUALIZER.read_bytes(), file_name="vizualizator.html",
                           mime="text/html", key="download_visualizer", on_click="ignore")
        if st.checkbox("Open the provided visualizer here", key="show_provided_visualizer"):
            components.html(isolated_visualizer_html(VISUALIZER.read_text(encoding="utf-8")), height=950, scrolling=True)
    else:
        st.warning("The provided HTML viewer is missing from this installation.")
    st.caption("The files can also be opened locally in a separate browser window. No account or internet connection is needed.")


def render_evaluation_guide():
    st.subheader("What belongs to whom")
    st.table([
        {"Part": "Provided benchmark cases", "Owner": "Other teams", "Role": "1,000 fixed cities with stock, targets, vans, traffic, deadlines and closures."},
        {"Part": "Route planning and simulation", "Owner": "Our team", "Role": "Greedy allocation, UCS paths, hill climbing, live road changes and route sheets."},
        {"Part": "Provided evaluator", "Owner": "Other teams", "Role": "Replays our submitted roads and checks stock, van capacity, closures and the deadline."},
        {"Part": "Provided visualizer", "Owner": "Other teams", "Role": "An independent animation of the input case and our exported solution."},
    ])
    st.markdown("**A successful result** resolves every station's deficit, leaves all vans empty and meets the deadline. "
                "Compare total fleet distance and the last van's completion time after checking these conditions.")
    st.markdown("**Our demonstration scenarios** are extra examples for showing a manual closure, heavy traffic, "
                "an unreachable destination or a missed deadline. They do not replace the supplied benchmark.")
    st.markdown("**A reproducibility seed** is just a number used to generate the same demonstration city again. "
                "It does not select an algorithm and is not needed to run a provided case.")
    st.markdown("**Road closures:** the shared cases contain scheduled events. To demonstrate a new event arriving during a trip, "
                "choose Our demonstration scenarios → Road closure, step to minute 7 and close R03. "
                "The van finishes its current crossing and replans from the next junction.")
    with st.expander("Technical details and benchmark format"):
        st.caption(f'Input ID: {session.state.engine.original["name"]}')
        st.markdown("Solutions contain explicit `edge_ids`, so the provided evaluator checks our own paths. "
                    "Verified downloads also match each van's actual road and stop times. "
                    "The planners are heuristics; successful replay does not prove a global optimum.")
