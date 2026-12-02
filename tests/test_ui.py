"""Exercise the UI through real Streamlit widget reruns."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def open_app():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    return app


def test_reruns_preserve_inflight_cargo_and_closure():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.selectbox(key="benchmark_choice").set_value("Road closure").run()
    for _ in range(7):
        app.button(key="step_sim").click().run()
    engine = app.session_state["engine"]
    assert engine.time == 7
    before = engine.snapshot()["vans"][0]
    assert before["load"] == 8 and before["edge"]["road"] == "R02"
    app.selectbox(key="road_selection").set_value("R03").run()
    app.button(key="block_road").click().run()
    engine = app.session_state["engine"]
    after = engine.snapshot()["vans"][0]
    assert engine.time == 7 and engine.roads["R03"]["blocked"] is True
    assert (after["load"], after["edge"]) == (before["load"], before["edge"])
    assert after["changed"] and after["route"] != before["route"]
    app.button(key="reopen_road").click().run()
    assert app.session_state["engine"].roads["R03"]["blocked"] is False
    app.button(key="finish_sim").click().run()
    assert app.session_state["engine"].status == "Balanced"
    app.button(key="reset_sim").click().run()
    assert app.session_state["engine"].time == 0
    assert not app.exception


def test_shared_default_and_fleet_comparison():
    app = open_app()
    assert app.selectbox(key="dataset").value == "Shared v2"
    assert app.selectbox(key="shared_case").value == "easy_daytime_s11"
    assert not [widget for widget in app.number_input if widget.key == "config_seed"]
    app.button(key="step_sim").click().run()
    app.button(key="compare_fleets").click().run()
    rows, _ = app.session_state["fleet_result"]
    assert [r["vans"] for r in rows] == [2, 3, 4, 5]
    assert app.session_state["engine"].time == 1
    assert not app.exception


def test_landing_shows_only_simulation_and_fleet_tabs():
    app = open_app()
    labels = [tab.label for tab in app.tabs]
    assert labels[0] == "Simulation" and labels[-1] == "Fleet comparison" and len(labels) == 5
    assert app.selectbox(key="dataset").label == "Scenario source"
    assert "provided" in app.selectbox(key="shared_case").label.lower()
    assert not [widget for widget in app.number_input if widget.key == "config_seed"]
    assert not app.get("file_uploader")
    assert {tab.label for tab in app.tabs} >= {"Allocation plan", "Route sheets"}
    assert not app.exception

def test_source_round_trip_keeps_selected_case_and_engine_in_sync():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    assert app.selectbox(key="benchmark_choice").value == app.session_state["engine"].original["name"]
    app.selectbox(key="dataset").set_value("Shared v2").run()
    assert app.selectbox(key="shared_case").value == app.session_state["engine"].original["name"]
    assert not app.exception


def test_original_case_names_and_always_visible_speed_controls():
    app = open_app()
    assert "easy_daytime_s11" in app.selectbox(key="shared_case").options
    assert any(heading.value == "easy_daytime_s11" for heading in app.subheader)
    assert not any(expander.slider for expander in app.expander)
    app.button(key="step_sim").click().run()
    app.slider(key="speed").set_value(10.0).run()
    assert app.session_state["speed"] == 10
    assert app.session_state["engine"].time == 1
    app.selectbox(key="shared_case").set_value("edge_closure_detour").run()
    assert any(heading.value == "edge_closure_detour" for heading in app.subheader)
    assert app.session_state["speed"] == 10
    assert not app.exception


def test_late_balanced_run_shows_a_deadline_warning():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.selectbox(key="benchmark_choice").set_value("Short deadline").run()
    app.button(key="finish_sim").click().run()
    assert app.session_state["engine"].status == "Balanced"
    assert any("Deadline missed" in warning.value for warning in app.warning)
    assert not app.exception


def test_finished_run_shows_route_sheets_plan_and_evaluator_check():
    app = open_app()
    app.selectbox(key="shared_case").set_value("edge_closure_detour").run()
    app.button(key="finish_sim").click().run()
    sheets = [frame.value for frame in app.dataframe if "Road IDs" in frame.value.columns]
    assert len(sheets) == 2
    delivery = sheets[0][sheets[0]["Station"] == "d"].iloc[0]
    assert delivery["Drop-off"] == 6 and delivery["Arrival (min)"] == 8
    assert delivery["Road IDs"] == "A_X → X_C → C_D"
    plans = [frame.value for frame in app.dataframe if "Action" in frame.value.columns]
    assert len(plans) == 1 and set(plans[0]["Status"]) == {"Done"} and plans[0]["Scooters"].sum() == 24
    assert any("shared benchmark evaluator" in item.value and "4.90 km" in item.value for item in app.success)
    labels = {button.proto.label for button in app.get("download_button")}
    assert {"Download report (JSON)", "Download routes (CSV)", "Replay in benchmark viewer (HTML)"} <= labels
    app.run()
    assert app.session_state["engine"].time == 8
    app.button(key="reset_sim").click().run()
    assert "Replay in benchmark viewer (HTML)" not in {button.proto.label for button in app.get("download_button")}
    assert not [frame for frame in app.dataframe if "Road IDs" in frame.value.columns]
    assert not app.exception

def test_partial_run_offers_report_and_plan_with_next_stop():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.button(key="step_sim").click().run()
    labels = {button.proto.label for button in app.get("download_button")}
    assert {"Download report (JSON)", "Download routes (CSV)"} <= labels
    assert "Replay in benchmark viewer (HTML)" not in labels
    plan = next(frame.value for frame in app.dataframe if "Action" in frame.value.columns)
    assert "Next" in set(plan["Status"]) and "Planned" in set(plan["Status"])
    assert app.session_state["engine"].time == 1
    assert not app.exception

def test_manual_closure_is_checked_and_replayable():
    app = open_app()
    app.selectbox(key="shared_case").set_value("edge_closure_detour").run()
    app.button(key="step_sim").click().run()
    app.selectbox(key="road_selection").set_value("D_B").run()
    app.button(key="block_road").click().run()
    app.button(key="finish_sim").click().run()
    engine = app.session_state["engine"]
    assert engine.manual_road_changes == [dict(time=1, road="D_B", blocked=True)]
    assert "Replay in benchmark viewer (HTML)" in {button.proto.label for button in app.get("download_button")}
    assert any("modified case" in item.value for item in app.caption)
    assert not app.exception

def test_route_focus_hides_other_routes():
    app = open_app()
    app.radio(key="route_focus").set_value("v0").run()
    assert app.session_state["route_focus"] == "v0"
    app.radio(key="route_focus").set_value("none").run()
    assert not app.exception


def test_fine_speed_adjustment_keeps_paused_progress():
    app = open_app()
    app.button(key="step_sim").click().run()
    for speed in (0.1, 0.5, 1.7, 29.9, 30.0):
        app.slider(key="speed").set_value(speed).run()
        assert app.session_state["speed"] == speed
        assert app.session_state["engine"].time == 1
    assert not app.exception


def test_delayed_run_does_not_show_a_false_evaluator_success():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.selectbox(key="benchmark_choice").set_value("Road closure").run()
    app.button(key="finish_sim").click().run()
    assert not any("shared benchmark evaluator" in item.value for item in app.success)
    assert any("differs from this run" in item.value for item in app.warning)
    assert "Replay in benchmark viewer (HTML)" not in {b.proto.label for b in app.get("download_button")}
    assert "Download report (JSON)" in {b.proto.label for b in app.get("download_button")}


def test_original_planner_is_the_only_dashboard_method():
    app = open_app()
    assert not [widget for widget in app.selectbox if widget.key == "algorithm"]
    assert app.session_state["engine"].algorithm == "Greedy + Hill Climbing"
    assert app.session_state["engine"].time == 0
    app.button(key="finish_sim").click().run()
    assert app.session_state["engine"].metrics()["deadline_met"]
    assert not app.exception


def test_reopening_explains_export_limit_without_an_error_warning():
    app = open_app()
    app.selectbox(key="shared_case").set_value("edge_closure_detour").run()
    app.button(key="step_sim").click().run()
    app.selectbox(key="road_selection").set_value("X_D").run()
    app.button(key="reopen_road").click().run()
    app.button(key="finish_sim").click().run()
    assert app.session_state["engine"].status == "Balanced"
    assert not any("reopen" in item.value.lower() for item in app.warning)
    assert any("permanent closures" in item.value for item in app.caption)
    assert "Download report (JSON)" in {b.proto.label for b in app.get("download_button")}
    assert "Replay in benchmark viewer (HTML)" not in {b.proto.label for b in app.get("download_button")}
    assert not app.exception


def test_fleet_comparison_leads_with_a_recommendation_and_why():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.selectbox(key="benchmark_choice").set_value("Heavy traffic").run()
    app.button(key="compare_fleets").click().run()
    html = "\n".join(item.value for item in app.get("html"))
    assert "4 vans are enough" in html
    assert "65.9 min late" in html and "no improvement" in html
    table = next(frame.value for frame in app.dataframe if "Deadline margin (min)" in frame.value.columns)
    assert list(table["Vans"]) == [2, 3, 4, 5]
    assert table.loc[2, "Deadline margin (min)"] == 60.7
    assert len(app.get("plotly_chart")) == 2
    assert any("excludes live changes" in caption.value for caption in app.caption)
    assert app.session_state["engine"].time == 0
    assert not app.exception


def test_fleet_comparison_empty_state_explains_the_decision():
    app = open_app()
    assert any(heading.value == "How many vans do you need?" for heading in app.subheader)
    assert app.button(key="compare_fleets").label == "Compare 2–5 vans"
    assert any("smallest tested fleet" in caption.value for caption in app.caption)
