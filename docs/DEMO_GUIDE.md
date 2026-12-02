# Live demo

Start the app from the repository root and open the URL printed in the terminal.

```bash
python -m streamlit run app.py --server.address 127.0.0.1
```

## Close a road during a trip

1. Set **Scenario source** to **Our demonstration scenarios** and **Demonstration** to **Road closure**. Defaults are Morning, Greedy + Hill Climbing and seed 42. The period and seed are under **Advanced demonstration settings**.
2. Click **Step +1 min** seven times. At 07:07, V1 carries eight scooters on R02 from North Campus to Union Station. Its next road is R03.
3. Select **R03** under **Road**, then click **Close road**. V1 keeps its load and finishes crossing R02. Its route out of Union Station now goes via North Campus and Civic Square.
4. Expand the event log to see "Road R03 blocked" and "V1 route recalculated". Click **Run to end** and read the deficit, total van distance, last van finish time and deadline status. The case already schedules R03 to close at minute nine. Since the manual closure happened at minute seven, the later event leaves the road closed.
5. Use **Reopen road** to open R03 again or **Reset** to load the original case.

## Compare fleet sizes

Choose **Our demonstration scenarios**, then **Heavy traffic**, keeping the default seed 42. Open **Fleet comparison** and click **Compare fleets**. Two vans take 301.0 minutes and three take 245.9. Four and five both take 119.3 minutes, so four is the smallest fleet that meets the 180-minute deadline.

## Replay a shared solution

Open the [supplied visualizer](../shared/vizualizator.html). Load [edge_closure_detour.json](../shared/benchmarks_v2/cases/edge_closure_detour.json) as **Case JSON** and its [solution](../results/shared_v2/examples/edge_closure_detour.solution.json) as **Solution JSON**. The evaluator records a complete run with zero deficit, 8.00 minutes and 4.90 km. Click **Start** to replay the submitted path.
