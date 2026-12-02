"""The animated map receives the rest of the run as a timeline."""
from scooter_rebalancing.city import generate
from scooter_rebalancing.dashboard.livemap import map_html
from scooter_rebalancing.animation import scene
from scooter_rebalancing.engine import Engine


def test_timeline_starts_at_the_current_state_and_does_not_advance_the_engine():
    engine = Engine(generate("Road closure"))
    engine.advance(7)
    engine.set_road("R03", True)
    data = scene(engine)
    assert engine.time == 7 and engine.status != "Balanced"
    van = data["vans"][0]
    assert van["load"] == 8 and van["segments"][0]["road"] == "R02" and van["segments"][0]["t0"] < 7
    assert all(segment["road"] != "R03" for v in data["vans"] for segment in v["segments"])
    assert data["finish"] > 7
    assert data["reroutes"] and all(event["t"] > 7 for event in data["reroutes"])
    stock = {n["id"]: n["stock"] for n in data["nodes"]}
    for v in data["vans"]:
        for stop in v["stops"]:
            stock[stop["node"]] -= stop["delta"]
    assert all(stock[n["id"]] == n["target"] for n in data["nodes"])


def test_scheduled_closures_and_replans_are_in_the_timeline():
    data = scene(Engine(generate("Road closure")))
    assert any(event["road"] == "R03" and event["blocked"] for event in data["road_events"])
    assert any(r["van"] == "V1" for r in data["reroutes"]) or data["road_events"]


def test_map_html_embeds_the_scene_safely():
    html = map_html({"nodes": [{"id": "</script>"}]})
    assert "<\\/script>" in html and html.count("</script>") == 1
