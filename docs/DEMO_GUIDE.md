# Live demo

Start the app from the repository root and open the URL printed in the terminal.

```bash
python -m streamlit run app.py --server.address 127.0.0.1
```

## Close a road during a trip

1. Set **Scenario source** to **Our demo scenarios** and **Demonstration** to **Road closure**. Defaults are Morning, Greedy + Hill Climbing and seed 42. The period and seed are under **Advanced demonstration settings**.
2. Click **Step +1 min** seven times. At 07:07, V1 carries eight scooters on R02 from North Campus to Union Station. Its next road is R03.
3. Select **R03** under **Road**, then click **Close road**. V1 keeps its load and finishes crossing R02. Its route out of Union Station now goes via North Campus and Civic Square.
4. Expand the event log to see "Road R03 blocked" and "V1 route recalculated". Click **Run to end** and read the deficit, total van distance, last van finish time and deadline status. The case already schedules R03 to close at minute nine. Since the manual closure happened at minute seven, the later event leaves the road closed.
5. Use **Reopen road** to open R03 again or **Reset** to load the original case.

## Compare fleet sizes

Choose **Our demo scenarios**, then **Heavy traffic**, keeping the default seed 42. Open **Fleet comparison** and click **Compare fleets**. Two vans take 301.0 minutes and three take 245.9. Four and five both take 119.3 minutes, so four is the smallest fleet that meets the 180-minute deadline.

## Replay a shared solution

After the closure demo, open **Replay in benchmark visualizer**. The viewer already holds the case, our solution and replan log. R03 turns red at minute 7 and V1 shows a ⟳ marker at Union Station. Press **Start**.

For a supplied case, choose **Benchmark v2** and **edge_closure_detour**, click **Run to end** and open the Replay tab. The evaluator reports a complete run with 8.00 minutes and 4.90 km, and v0 reroutes via X_C and C_D after X_D closes at minute 1. **Download replay (HTML)** keeps an offline copy in case the app cannot start.
