# Scenario JSON

## Shared benchmark v2

Select a case in **Shared v2** or import a v2 JSON file. The adapter keeps the station IDs, directed roads, travel times, van starts, deadline and road events. Cases without coordinates use a schematic map.

```bash
python run.py simulate --input shared/benchmarks_v2/cases/edge_closure_detour.json --solution detour.solution.json --out detour.report.json
python shared/benchmarks_v2/benchmark.py evaluate shared/benchmarks_v2/cases/edge_closure_detour.json detour.solution.json
python run.py shared-benchmark --jobs 4
```

Each stop gives its station ID, pickup or drop-off count and the `edge_ids` driven to reach it. Use `[]` for a stop at the current node. Load the original case and exported solution together in the [supplied visualizer](../shared/vizualizator.html).

In the app, **Download results** provides the exact original v2 case. Once the run finishes, **Download solution (JSON)** and **Download evaluation (JSON)** appear when the supplied evaluator confirms a complete result with matching distance, makespan, and each van's actual road and stop times. Changed traffic periods, missed deadlines, unfinished runs, or manual road edits that prevent matching replay keep these verified downloads unavailable. The report JSON and completed-stop CSV remain available for inspecting the actual run.

**Route sheets** shows served stops even after their assignments have completed. The CSV contains one row per served stop, ordered by van and stop number. Times are simulated minutes from the start. In-progress exports contain only the served prefix; the report's `time`, `finished`, and `snapshot` describe the state at download preparation. Its metrics include `deadline_status` and `lateness_minutes` in addition to `deadline_met`.

The evaluator checks each submitted edge at its entry time. It has no wait action, so the simulator keeps assigned stops after a closure when they still cover all demand and can be reached. The evaluator counts reroutes only for paths it builds itself.

[summary.csv](../results/shared_v2/summary.csv) contains evaluator metrics. [routes.jsonl.gz](../results/shared_v2/routes.jsonl.gz) has one record per case and algorithm, with the original and revised assignments, the solution and the evaluator replay. Read it with Python's `gzip.open(path, "rt", encoding="utf-8")`. The [examples](../results/shared_v2/examples/) contain separate solution and evaluation files.

## Internal case format

Use a UTF-8 JSON object. The [internal fixtures](../benchmarks/) can be loaded directly.

| Key | Meaning |
|---|---|
| `name`, `seed` | Scenario name and integer seed. An explicit JSON file carries its own data. |
| `period` | `Morning`, `Daytime`, `Evening` or `Night`. |
| `deadline` | Positive minutes available from simulation time zero. |
| `zones` | Objects with unique string `id`, display `name`, `kind`, finite numeric coordinates `x,y`, integer `current,target`. Optional positive `size` weights future demand. |
| `roads` | Objects with unique `id`, endpoints `u,v`, positive distance `km`, positive free-flow minutes `base`, positive `multiplier`, and Boolean `blocked`. Each endpoint pair defines one undirected road. |
| `starts` | An ordered list of two to five zone IDs. Entry 1 is the start of van V1. Every van starts empty. |
| `events` | A list of road updates with nonnegative `time` in minutes, `road` ID, and Boolean `blocked`. Use an empty list for a static input. |

Totals for current and target must match and lie between 150 and 200. Counts must be nonnegative. A disconnected graph is valid and can produce an unfinished result. Coordinates are schematic. `km` determines physical distance. Scheduling uses `base × multiplier` minutes.

The event `{"time":9,"road":"R03","blocked":true}` closes R03 at minute 9. Set `blocked` to `false` to reopen it.

The summary CSV gives one result per case and algorithm. Detailed reports contain each plan, transfer and road crossing. If stations still have deficits at the end, `makespan` is null. The report still gives distance and last activity.
