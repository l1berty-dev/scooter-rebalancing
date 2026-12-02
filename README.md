# ScooterRebalancing

A Streamlit simulator for moving shared scooters from surplus to deficit stations. Vans follow a weighted road graph, carry up to ten scooters each and replan when a road closes. The app and CLI use the same simulator.

## Run locally

Use Python 3.11 or later. Run these commands from the repository root. Once the dependencies are installed, the app runs offline.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, then run the last two commands with `.\.venv\Scripts\python.exe` in place of `python`. Open the URL printed by Streamlit.

The app starts with the shared case `easy_daytime_s11`. Select **Internal** to set the time period, scooter count, fleet size and seed. Both [JSON formats](docs/BENCHMARK_FORMAT.md) work with the file uploader.

For a live closure, use the internal **Road closure** scenario. A van already on a road finishes crossing it. The simulator replans from its next junction and keeps the scooters on board. The [demo guide](docs/DEMO_GUIDE.md) specifies which road to close and when. **Fleet size** compares two to five vans on the same scenario and shows the smallest fleet that meets the deadline.

## Benchmarks and tests

```bash
python run.py simulate --scenario Medium --seed 42 --algorithm hill
python run.py benchmark --out results
python run.py shared-benchmark --jobs 4
python -m pytest -q
```

The [shared v2 results](results/shared_v2/summary.csv) compare the project's two planners on 1,000 cases. Both completed every case by its deadline. Each submitted stop contains explicit road IDs so the supplied evaluator can check road entry times.

| Planner | Mean fleet distance | Mean makespan |
|---|---:|---:|
| Greedy | 67.14 km | 50.53 min |
| Greedy + hill climbing | 59.42 km | 50.46 min |

With hill climbing, fleet distance fell on 888 cases, stayed the same on 88 and rose on 24. The makespan is the time when the last van finishes. The planners are heuristics, so these runs give a comparison against this project's greedy planner.

See the [internal benchmark results](results/summary.csv) for stalled and late runs, the [fleet results](results/fleet.csv) for the comparison by fleet size and the [benchmark guide](docs/BENCHMARK_FORMAT.md) for exporting and replaying individual routes.

## Implementation

- [Dashboard](scooter_rebalancing/dashboard/). `app.py` starts the app. The dashboard package keeps session state, widget callbacks, controls, views and styles in separate files.
- [Planner](scooter_rebalancing/planner.py). Greedy reserves each batch at both stations. Uniform-cost search picks the fastest open path between stops and breaks ties by distance. Hill climbing moves pickup and delivery pairs between positions or vans to improve the plan.
- [Simulator](scooter_rebalancing/engine.py). All vans share one clock. The simulator records pickups, deliveries, road events and the paths actually driven.
- [City and input formats](scooter_rebalancing/city.py). Internal scenarios generate starting inventories and targets for four time periods. The [v2 adapter](scooter_rebalancing/shared.py) imports directed roads and separate station and junction IDs.
- [CLI](run.py). Runs one simulation, compares fleet sizes or evaluates a batch. Shared v2 runs export explicit routes for the [supplied evaluator](shared/benchmarks_v2/).

The simulator uses synthetic stock and traffic, instantaneous loading and an aggregate model of rider demand. Charging is outside the simulation. A road closure can leave a deficit unreachable.

[Algorithm notes in Russian](docs/ALGORITHMS_EXPLAINED_RU.md) · [Defense and submission requirements](docs/REQUIREMENTS.md)
