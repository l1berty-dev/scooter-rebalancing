# ScooterRebalancing

A Streamlit simulator for moving shared scooters from surplus to deficit stations. Vans follow a weighted road graph, carry up to ten scooters each and replan when a road closes. The app and CLI use the same simulator.

## Run with Docker

Start Docker and run this from the repository root.

```bash
docker compose up --build
```

Open [localhost:8501](http://127.0.0.1:8501). The app includes the shared v2 cases and runs offline after the image is built. To use another port, set `SCOOTER_PORT=8502` in a local `.env` file before starting. Use `docker compose down` to stop the container.

To run the test suite in the same environment, build the test stage.

```bash
docker build --target test .
```

## Run with Python

Use Python 3.11 or later. Run these commands from the repository root. Once the dependencies are installed, the app runs offline.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, then run the last two commands with `.\.venv\Scripts\python.exe` in place of `python`. Open the URL printed by Streamlit.

The app starts with **Benchmark v2**, using the supplied `easy_daytime_s11` input. Click **Run to end** to solve it or **Play** to follow the vans. Playback speed is always visible beside Play, Run to end, Step and Reset. The sidebar selects the scenario; the planner uses Greedy + Hill Climbing; supplied cases retain their original IDs. **Our demo scenarios** contains our extra examples; its collapsed advanced settings include the traffic period, stock, fleet size and reproducibility seed. Provided cases use their fixed input files and need no seed setting.

The dashboard has two tabs. **Simulation** shows the animated road map, the four results the brief asks for (remaining deficit, metric 1: last van finishes, metric 2: total distance, deadline) and, below the map, the **Allocation plan** (which van serves which station, how many scooters, done/next/planned), the **Route sheets** (actual roads, times and distances, with JSON and CSV downloads) and the **Event log**. **Fleet comparison** runs the same case with two to five vans.

In **Fleet comparison**, click **Compare 2–5 vans**. The result names the smallest tested fleet that finishes every delivery on time, shows its finish time and deadline margin, explains why the next smaller fleet fails and what an extra van changes. A table and separate time/distance charts show all four options. Incomplete runs have no finish time; an already balanced city needs no transfers. These are independent runs of the original scenario, including its scheduled closures but excluding live road and period changes. The active simulation keeps its progress. Additional starting positions are fixed, not optimized, and a changed fleet size is a what-if simulation rather than an official score for the unchanged benchmark.

After a run finishes, the supplied evaluator replays it. The app checks every road entry, arrival, stop, scooter transfer and final inventory against the actual run before showing "Checked by the shared benchmark evaluator". **Replay in benchmark viewer (HTML)** downloads the benchmark team's unchanged visualizer with the verified run preloaded; it opens offline. Manual closures are added at their recorded minute and labelled as a modified case. The benchmark format cannot represent waiting, road reopenings, time-zero closures or traffic period changes. If a run cannot be reproduced exactly, the app explains why and keeps its actual history available as JSON and CSV.

The map is drawn on a canvas. Each Play, Step or road change runs a copy of the simulator to the end, and the browser animates that timeline: vans move continuously with a ten-cell load gauge, stops flash +n/−n, closures and replans (⟳) are marked. **Routes on map** shows all remaining routes, one van's route or none. Hover over a road to highlight it, then click to close it or click again to reopen it. For directed roads, each lane controls its own direction. The road selector below the map offers the same actions. Playback speed ranges from 0.1 to 30.0 simulated minutes per second, in increments of 0.1; use the slider's arrow keys for fine adjustments. Pausing, changing speed and changing a road preserve the elapsed simulation time.

A van already crossing a road finishes that crossing. Its replan marker appears when the changed route takes effect at the next junction; the event log records when the planner calculated the change.

For a live closure, choose **Our demo scenarios**, then **Road closure**. A van already on a road finishes crossing it. The simulator replans from its next junction and keeps the scooters on board. The [demo guide](docs/DEMO_GUIDE.md) specifies which road to close and when. **Fleet comparison** compares two to five vans on the same scenario and shows the smallest fleet that meets the deadline.

**Deadline status** is separate from inventory balance: **Pending**, **Met**, **Missed**, or **Unfinished**. A balanced city can still miss the deadline. The app shows how many simulated minutes late a run is.

Below **Vans and cargo**, **Route sheets** keeps the completed stops, transfers, load after service, actual roads, travel times and distances for every van. **Download results** saves the current report as JSON and the served stops as CSV, including during a partial or stalled run. The report includes the current clock and snapshot. For a shared v2 case, download the original case too. After a successful finished run, the app offers solution and evaluation JSON only if replay in the supplied evaluator is complete and matches the simulator's distance and makespan. These downloads do not restart or advance the simulation.

## Benchmarks and tests

```bash
python run.py simulate --scenario Medium --seed 42 --algorithm hill
python run.py benchmark --out results
python run.py shared-benchmark --jobs 4
python -m pytest -q
```

If Node.js is installed, `node tests/map_component.cjs` also checks the local map's message bridge, including delayed clicks after Reset.

The [shared v2 results](results/shared_v2/summary.csv) compare the original Greedy baseline and Greedy + Hill Climbing on 1,000 cases. Both completed every case by its deadline. Each submitted stop contains explicit road IDs so the supplied evaluator can check road entry times.

| Planner | Mean fleet distance | Mean makespan |
|---|---:|---:|
| Greedy | 67.14 km | 50.53 min |
| Greedy + hill climbing | 59.42 km | 50.46 min |

With hill climbing, fleet distance fell on 888 cases, stayed the same on 88 and rose on 24. The makespan is the time when the last van finishes. The planners are heuristics, so these runs give a comparison against this project's greedy planner.

See the [internal benchmark results](results/summary.csv) for stalled and late runs, the [fleet results](results/fleet.csv) for the comparison by fleet size and the [benchmark guide](docs/BENCHMARK_FORMAT.md) for exporting and replaying individual routes.

## CI/CD

GitHub Actions runs the test suite inside Docker on pull requests and pushes to `main`. It also starts the app with Compose and waits for the health check. After a successful run on `main`, the workflow publishes a Linux image for AMD64 and ARM64 to GitHub Container Registry. Use `latest` for the latest verified build or `sha-<full-commit-sha>` for a specific revision. [Workflow](.github/workflows/ci-cd.yml)

To run the published image, first sign in to GHCR with a GitHub account that has package access. Use a classic personal access token with `read:packages` as the password. [GitHub registry authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-to-the-container-registry)

```bash
docker login ghcr.io -u YOUR_GITHUB_USERNAME
docker run --rm --pull always -p 127.0.0.1:8501:8501 ghcr.io/l1berty-dev/scooter-rebalancing:latest
```

When changing `requirements.txt`, regenerate the Python 3.12 dependency pins used by Docker.

```bash
uv pip compile --python-version 3.12 --universal --no-header --no-annotate requirements.txt --output-file requirements.lock
```

## Implementation

- [Dashboard](scooter_rebalancing/dashboard/). `app.py` starts the app. The dashboard package keeps session state, widget callbacks, controls, views and styles in separate files.
- [Planner](scooter_rebalancing/planner.py). Greedy reserves each batch at both stations. Uniform-cost search picks the fastest open path between stops and breaks ties by distance. Hill climbing moves pickup and delivery pairs between positions or vans to improve the plan.
- [Simulator](scooter_rebalancing/engine.py). All vans share one clock. The simulator records pickups, deliveries, road events and the paths actually driven.
- [City and input formats](scooter_rebalancing/city.py). Internal scenarios generate starting inventories and targets for four time periods. The [v2 adapter](scooter_rebalancing/shared.py) imports directed roads and separate station and junction IDs.
- [CLI](run.py). Runs one simulation, compares fleet sizes or evaluates a batch. Shared v2 runs export explicit routes for the [supplied evaluator](shared/benchmarks_v2/).

The simulator uses synthetic stock and traffic, instantaneous loading and an aggregate model of rider demand. Charging is outside the simulation. A road closure can leave a deficit unreachable.

[Algorithm notes in Russian](docs/ALGORITHMS_EXPLAINED_RU.md) · [Defense and submission requirements](docs/REQUIREMENTS.md)
