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


def test_reviewer_landing_explains_shared_tools_and_hides_generator_settings():
    app = open_app()
    assert {tab.label for tab in app.tabs} >= {"Simulation", "Replay in benchmark visualizer", "How we evaluate"}
    assert app.selectbox(key="dataset").label == "Scenario source"
    assert "provided" in app.selectbox(key="shared_case").label.lower()
    assert not [widget for widget in app.number_input if widget.key == "config_seed"]
    assert any("benchmark team" in text.value for text in app.markdown)
    app.button(key="solve_for_visualizer").click().run()
    labels = {button.proto.label for button in app.get("download_button")}
    assert "Download replay (HTML)" in labels
    assert app.session_state["engine"].metrics()["deadline_met"]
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
    assert not any(expander.select_slider for expander in app.expander)
    app.button(key="step_sim").click().run()
    app.select_slider(key="speed").set_value(10).run()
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


def test_completed_route_sheets_and_verified_downloads_survive_reruns():
    app = open_app()
    app.selectbox(key="shared_case").set_value("edge_closure_detour").run()
    app.button(key="finish_sim").click().run()
    sheets = [frame.value for frame in app.dataframe if "Road IDs" in frame.value.columns]
    assert len(sheets) == 2
    delivery = sheets[0][sheets[0]["Station"] == "d"].iloc[0]
    assert delivery["Drop-off"] == 6 and delivery["Arrival (min)"] == 8
    assert delivery["Road IDs"] == "A_X → X_C → C_D"
    labels = {button.proto.label for button in app.get("download_button")}
    assert {"Download report (JSON)", "Download routes (CSV)", "Download case (JSON)",
            "Download solution (JSON)", "Download evaluation (JSON)"} <= labels
    app.run()
    assert len([frame for frame in app.dataframe if "Road IDs" in frame.value.columns]) == 2
    assert app.session_state["engine"].time == 8
    app.button(key="reset_sim").click().run()
    assert "Download solution (JSON)" not in {button.proto.label for button in app.get("download_button")}
    assert not [frame for frame in app.dataframe if "Road IDs" in frame.value.columns]
    assert not app.exception


def test_internal_and_partial_runs_offer_report_and_csv_without_shared_solution():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.button(key="step_sim").click().run()
    labels = {button.proto.label for button in app.get("download_button")}
    assert {"Download report (JSON)", "Download routes (CSV)"} <= labels
    assert "Download solution (JSON)" not in labels
    assert "Download case (JSON)" not in labels
    assert app.session_state["engine"].time == 1
    assert not app.exception


def test_manual_closure_is_replayed_with_our_replan_in_the_benchmark_visualizer():
    app = open_app()
    app.selectbox(key="dataset").set_value("Internal").run()
    app.selectbox(key="benchmark_choice").set_value("Road closure").run()
    for _ in range(7):
        app.button(key="step_sim").click().run()
    app.selectbox(key="road_selection").set_value("R03").run()
    app.button(key="block_road").click().run()
    app.button(key="finish_sim").click().run()
    engine = app.session_state["engine"]
    assert engine.reroutes and engine.reroutes[0]["closed_edge_ids"] == ["R03"]
    assert "Download replay (HTML)" in {button.proto.label for button in app.get("download_button")}
    assert not app.exception


def test_route_focus_hides_other_routes():
    app = open_app()
    app.radio(key="route_focus").set_value("v0").run()
    assert app.session_state["route_focus"] == "v0"
    app.radio(key="route_focus").set_value("none").run()
    assert not app.exception
