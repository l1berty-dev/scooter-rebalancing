# Live demo

Start the app from the repository root and open the URL printed in the terminal.

```bash
python -m streamlit run app.py --server.address 127.0.0.1
```

## Close a road during a trip

1. Set **Scenario source** to **Our demo scenarios** and **Demonstration** to **Road closure**. The planner is Greedy + Hill Climbing. Keep Morning and seed 42 under **Advanced demonstration settings**.
2. Click **Step +1 min** seven times. At 07:07, V1 carries eight scooters on R02 from North Campus to Union Station. Its next road is R03.
3. Select **R03** under **Road**, then click **Close road**. V1 keeps its load and finishes crossing R02. Its route out of Union Station now goes via North Campus and Civic Square.
4. Expand the event log to see "Road R03 blocked" and "V1 route recalculated". Click **Run to end** and read the deficit, total van distance, last van finish time and deadline status. The case already schedules R03 to close at minute nine. Since the manual closure happened at minute seven, the later event leaves the road closed.
5. Use **Reopen road** to open R03 again or **Reset** to load the original case.

## Compare fleet sizes

Choose **Our demo scenarios**, then **Heavy traffic**, keeping seed 42. Open **Fleet comparison** and click **Compare 2–5 vans**. The recommendation says **4 vans are enough**, with a finish at 119.3 minutes and 60.7 minutes to spare. Three vans finish 65.9 minutes late. Five give no improvement in completion time or distance. The table and two charts show the full comparison. Every option starts the original case from the beginning; live road/period edits are excluded and the active simulation is not changed.

## Suggested demo order (3–4 minutes)

1. **Benchmark case.** Choose **Benchmark v2** and a hard case, set speed to 10 min/s and press **Play**. The closures written in the case fire at minutes 2 and 7; the map marks them and shows ⟳ where a van replans.
2. **Live closure.** Run the Road closure steps above. V1 keeps its eight scooters, finishes R02 and takes the detour.
3. **Expected results.** Open **Allocation plan** and **Route sheets** under the map. The panel on the right shows metric 1 (last van finishes) and metric 2 (total distance).
4. **Check and bonus.** Switch to **Benchmark v2**, select **edge_closure_detour**, and run it to the end. Point to "Checked by the shared benchmark evaluator". The manually modified demonstration may contain waiting or reopenings unsupported by the shared export format. Then open **Fleet comparison** on Heavy traffic.

## Shared evaluator and viewer

When a run finishes, the supplied evaluator replays it and the panel shows its distance and time. For edge_closure_detour it reports 8.00 minutes and 4.90 km, with v0 rerouting via X_C and C_D after X_D closes at minute 1. **Replay in benchmark viewer (HTML)** downloads the other team's visualizer with this run preloaded. Open it only if asked, or as an offline backup.
