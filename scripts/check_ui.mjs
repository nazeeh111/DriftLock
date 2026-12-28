// Deterministic unit test of the exported event handlers with small DOM doubles.
// Run against a trusted, locally generated file. This does not check CSS rendering.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { runInNewContext } from "node:vm";
const text = readFileSync(process.argv[2], "utf8");
const byId = Object.fromEntries(
  [...text.matchAll(/\sid="([a-zA-Z]+)"/g)].map(([, id]) => [
    id,
    {
      id,
      hidden: false,
      innerHTML: "",
      textContent: "",
      value: "",
      disabled: false,
      clientWidth: 980,
      scrollLeft: 0,
      open: false,
      classList: { toggle() {} },
      add() {},
      showModal() {
        this.open = true;
      },
      close() {
        this.open = false;
      },
      click() {
        this.clicked = true;
      },
    },
  ]),
);
const el = (id) => {
  assert.ok(byId[id], "Missing " + id);
  return byId[id];
};
Object.assign(el("seed"), { value: "17" });
el("regime").value = "gradual";
el("scale").value = "1";
el("wait").value = "180";
el("signal").value = "1";
const urls = [];
const context = {
  structuredClone,
  Blob,
  setTimeout: (f) => f(),
  requestAnimationFrame: (f) => f(),
  ResizeObserver: class {
    observe() {}
  },
  Option: class {},
  URL: {
    createObjectURL: (b) => {
      urls.push(b);
      return "tmp";
    },
    revokeObjectURL() {},
  },
  document: {
    getElementById: el,
    createElement: () => ({ click() {} }),
    querySelectorAll: () => [],
  },
};
const ui = readFileSync(
  new URL("../src/driftlock/web/ui.js", import.meta.url),
  "utf8",
);
const engine = readFileSync(
  new URL("../src/driftlock/web/portable.js", import.meta.url),
  "utf8",
);
assert.ok(text.includes(ui) && text.includes(engine));
context.offlineData = JSON.parse(
  text.split("const offlineData=")[1].split(";\n")[0],
);
runInNewContext(engine + "\n" + ui, context);
const flush = () => new Promise((resolve) => setImmediate(resolve));
const submit = async (id) => {
  el(id).onsubmit({ preventDefault() {} });
  await flush();
};
const click = async (id) => {
  assert.ok(!el(id).disabled, id + " unexpectedly disabled");
  await el(id).onclick();
  await flush();
};
await flush();
assert.match(el("status").textContent, /Offline replay/);
assert.match(el("stats").innerHTML, /67,901/);
assert.match(el("chart").innerHTML, /Select batch 16/);
await click("next");
assert.match(el("batch").textContent, /Batch 8/);
await click("previous");
assert.match(el("batch").textContent, /Batch 7/);
await click("demo");
assert.match(el("stats").innerHTML, /12,866/);
assert.match(el("detail").innerHTML, /19\/40/);
el("move").value = "hold";
await submit("edit");
assert.match(el("difference").innerHTML, /same number/);
await click("undo");
assert.match(el("stats").innerHTML, /12,866/);
await click("pin");
assert.match(el("difference").innerHTML, /same number/);
el("move").value = "manual";
el("move").onchange();
el("frequency").value = "5";
await submit("edit");
assert.match(el("status").textContent, /exceeds/);
await click("path");
const edited = JSON.parse(el("source").value);
edited.demand.requests[2] = 10;
el("source").value = JSON.stringify(edited);
await submit("pathForm");
assert.equal(el("editor").open, false);
await click("save");
const archived = JSON.parse(await urls.at(-1).text());
assert.equal(archived.runs[1].totals.qualified, 3076);
el("upload").files = [urls.at(-1)];
await el("upload").onchange({ target: el("upload") });
assert.match(el("stats").innerHTML, /3,076/);
console.log(
  "Offline form actions, timing selection, edits, undo, copy, limits, JSON path change and round trip passed.",
);
