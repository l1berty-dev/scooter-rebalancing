/* Protocol tests for our local Streamlit bridge. Run with node tests/map_component.cjs. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname,
  "../scooter_rebalancing/dashboard/map_component/index.html"), "utf8");
const script = source.match(/<script>([\s\S]*?)<\/script>/)[1];
const sent = [];
const parent = { postMessage: message => sent.push(message) };
const child = { postMessage: () => {} };
const iframe = { style: {}, contentWindow: child, srcdoc: "" };
let receive;
const context = { window: { parent, addEventListener: (_, handler) => { receive = handler; } },
  document: { getElementById: () => iframe } };
vm.runInNewContext(script, context);
function render(run_id, html) {
  receive({ source: parent, data: { type: "streamlit:render", args: { run_id, html, height: 480 } } });
}
function click(run_id, event_id) {
  receive({ source: child, data: { type: "scooter:road", run_id, event_id, road: "R03", blocked: true } });
}
render("old-run", "old-map");
render("new-run", "new-map");
const count = sent.length;
click("old-run", "queued-before-reset");
assert.equal(sent.length, count, "a click queued in the old iframe must not be relabelled as a new-run click");
click("new-run", "current-click");
const value = sent.at(-1).value;
assert.equal(value.run_id, "new-run");
assert.equal(value.event_id, "current-click");
assert.equal(value.road, "R03");
assert.equal(value.blocked, true);
receive({ source: {}, data: { type: "scooter:road", run_id: "new-run" } });
assert.equal(sent.at(-1).value, value, "messages from other frames must be ignored");
console.log("Map component protocol checks passed");
