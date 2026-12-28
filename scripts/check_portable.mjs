// Execute the exact embedded numerical engine in Node. No browser or network.
import { readFileSync, writeFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
const file = readFileSync(process.argv[2], "utf8");
const engine = readFileSync(
  new URL("../src/driftlock/web/portable.js", import.meta.url),
  "utf8",
);
const data = JSON.parse(file.split("const offlineData=")[1].split(";\n")[0]);
if (!file.includes(engine)) throw new Error("Stale portable engine");
const simulate = runInNewContext(engine + "\nportableEngine", {
  structuredClone,
})(data);
const arms = (policies) => policies.map((policy) => ({ policy, edits: {} }));
const set = [
  { example: true },
  { tape: data.designs.gradual, arms: arms(["information", "value"]) },
  { tape: data.designs.readout, arms: arms(["periodic", "point"]) },
  { tape: data.designs.abrupt, arms: arms(["gated", "robust"]) },
  { tape: data.designs.mismatch, arms: arms(["nominal", "value"]) },
  {
    tape: data.designs.quiet,
    arms: [
      {
        policy: "information",
        edits: { 6: { probe: "train", apply: "hold" } },
      },
      {
        policy: "information",
        edits: { 6: { probe: "train", apply: "correct" } },
      },
    ],
  },
];
const out = set.map((config) => simulate(config));
for (const pair of out)
  console.log(
    pair.runs.map((r) => r.policy + " " + r.totals.qualified).join(" / "),
  );
writeFileSync(process.argv[3], JSON.stringify(out));
