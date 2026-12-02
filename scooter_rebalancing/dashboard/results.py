"""Completed route sheets and downloads for the current simulation snapshot."""
import json
import re

import pandas as pd
import streamlit as st

from ..engine import ALGORITHM_BY_TAG
from ..reporting import ROUTE_COLUMNS, route_sheet_csv, route_sheet_rows


def _download_json(label, value, filename, key):
    st.download_button(label, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                       file_name=filename, mime="application/json", key=key, on_click="ignore")


def render_route_sheets(engine):
    report = engine.report()
    rows = route_sheet_rows(report)
    st.caption("Actually served stops and roads. Arrival times are minutes from the start of the run.")
    if not report["finished"]:
        st.caption("The run is not finished. These tables contain only stops already served.")
    for sheet in report["route_sheets"]:
        van = sheet["van"]
        served = [row for row in rows if row["Van"] == van]
        with st.expander(f'{van} · {len(served)} served stops', expanded=len(report["route_sheets"]) <= 2):
            st.caption(f'Completed roads: {sheet["km"]:.2f} km · {sheet["driving_minutes"]:.2f} min driving · '
                       f'Load {sheet["final_load"]}/10')
            if served:
                st.dataframe(pd.DataFrame(served, columns=ROUTE_COLUMNS), hide_index=True, width="stretch",
                             column_config={name: st.column_config.NumberColumn(format="%.2f")
                                            for name in ("Arrival (min)", "Travel (min)", "Distance (km)")})
            else:
                st.caption("No stops served yet.")



def render_downloads(engine, snap):
    report = engine.report()
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", report["scenario"]["name"]).strip("._") or "simulation"
    tag = next(tag for tag, name in ALGORITHM_BY_TAG.items() if name == report["algorithm"])
    prefix = f'{slug}.{tag}.t{report["time"]:g}'
    report["snapshot"] = snap
    left, right, _ = st.columns([1, 1, 2])
    with left:
        _download_json("Download report (JSON)", report, f"{prefix}.report.json", "download_report")
    with right:
        st.download_button("Download routes (CSV)", route_sheet_csv(report), file_name=f"{prefix}.routes.csv",
                           mime="text/csv", key="download_routes", on_click="ignore")
