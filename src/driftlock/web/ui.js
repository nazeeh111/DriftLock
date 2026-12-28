"use strict";
const standalone =
  typeof offlineData !== "undefined" ? portableEngine(offlineData) : null;
const $ = (id) => document.getElementById(id);
const names = {
  nominal: "Nominal",
  robust: "Robust",
  periodic: "Periodic",
  point: "Point feedback",
  information: "Information rate",
  gated: "Gated information",
  value: "Expected work",
};
const probeNames = {
  short: "One rotation",
  train: "Five rotations",
  "ramsey+": "Ramsey +",
  "ramsey-": "Ramsey −",
  reference: "Reference",
  continue: "Continue",
};
const typ = {
  diagnostic: "diagnostic",
  check: "change",
  program: "change",
  settle: "change",
  assessment: "change",
  work: "serve",
  idle: "idle",
  decision: "blocking",
  update: "blocking",
};
const titles = {
  decision: "Choose action",
  diagnostic: "Probe",
  update: "Update belief",
  program: "Program trim",
  settle: "Settle",
  check: "Recovery",
  assessment: "Assess recovery",
  work: "Service",
  idle: "Idle",
};
const fmt = (v, n = 0) =>
  v == null
    ? "—"
    : v.toLocaleString("en-US", {
        minimumFractionDigits: n,
        maximumFractionDigits: n,
      });
const us = (t) => fmt(t / 1000, 2) + " μs";
const pct = (x) => fmt(x * 100, 1) + "%";
const badge = (i) =>
  '<span class="arm ' + (i ? "b" : "") + '">' + (i ? "B" : "A") + "</span>";

const clean = (r) => ({ policy: r.policy, edits: structuredClone(r.edits) });
const byBatch = (r, n) => r.events.filter((e) => e.batch === n);
let data = null,
  selected = 6,
  historyList = [],
  busy = false,
  dirty = false;
for (const s of ["first", "second"]) {
  for (const [k, v] of Object.entries(names)) $(s).add(new Option(v, k));
}
$("first").value = "information";
$("second").value = "value";
function say(s, bad = false) {
  $("status").textContent = s;
  $("status").classList.toggle("error", bad);
}
function summary() {
  const [a, b] = data.runs,
    t = data.tape;
  $("clock").textContent =
    fmt((t.demand.requests.length * t.demand.batch_ns) / 1e6, 3) +
    " ms · " +
    fmt(a.totals.requested) +
    " requests";
  $("stats").innerHTML = data.runs
    .map((r, i) => {
      const x = r.totals;
      return (
        "<tr><td>" +
        badge(i) +
        names[r.policy] +
        (Object.keys(r.edits).length ? " *" : "") +
        "</td><td>" +
        fmt(x.throughput) +
        "</td><td>" +
        fmt(x.qualified) +
        "</td><td>" +
        fmt(x.missed) +
        "</td><td>" +
        fmt(x.rejected) +
        "</td><td>" +
        us(x.downtime_ns) +
        "</td></tr>"
      );
    })
    .join("");
  const delta = b.totals.qualified - a.totals.qualified;
  $("difference").innerHTML =
    (delta
      ? "B delivers <b>" +
        fmt(Math.abs(delta)) +
        (delta > 0 ? " more" : " fewer") +
        " qualifying gates</b> than A."
      : "Both policies deliver the same number of qualifying gates.") +
    " Missed gates expired unserved. Rejected gates failed a limit." +
    (data.runs.some((r) => Object.keys(r.edits).length)
      ? " * Edited run."
      : "");
}
function chart() {
  if (!data) return;
  const t = data.tape,
    n = t.demand.requests.length,
    total = n * t.demand.batch_ns,
    j = +$("signal").value;
  const values = t.knots.map((k) => k[j] * (j === 2 ? 100 : 1));
  const lo = Math.min(0, ...values),
    hi = Math.max(0, ...values) || (!lo ? 1 : 0);
  const box = $("chart"),
    width = Math.max(620, box.clientWidth, n * 26 + 76);
  const left = 64,
    right = width - 12,
    step = (right - left) / n,
    x = (u) => left + ((right - left) * u) / total;
  const y = (v) => 18 + ((hi - v) * 84) / (hi - lo);
  const points = t.knots.map((k, i) => x(k[0]) + "," + y(values[i])).join(" ");
  let inner =
    '<polygon class="area" points="' +
    left +
    "," +
    y(0) +
    " " +
    points +
    " " +
    right +
    "," +
    y(0) +
    '"/>';
  for (const val of [lo, (hi + lo) / 2, hi]) {
    inner +=
      '<line class="grid" x1="' +
      left +
      '" x2="' +
      right +
      '" y1="' +
      y(val) +
      '" y2="' +
      y(val) +
      '"/><text x="52" text-anchor="end" y="' +
      (y(val) + 4) +
      '">' +
      fmt(val, j === 2 ? 1 : 2) +
      "</text>";
  }
  inner += '<polyline class="curve" points="' + points + '"/>';
  for (let i = 0; i <= n; i++) {
    const xx = left + i * step;
    inner +=
      '<line class="grid" x1="' + xx + '" x2="' + xx + '" y1="12" y2="206"/>';
  }
  data.runs.forEach((r, i) => {
    const h = 124 + i * 44;
    inner +=
      '<text class="mark" x="50" y="' +
      (h + 18) +
      '" text-anchor="end">' +
      (i ? "B" : "A") +
      "</text>";
    for (const e of r.events) {
      inner +=
        '<rect x="' +
        x(e.start) +
        '" y="' +
        h +
        '" height="28" width="' +
        (x(e.end) - x(e.start)) +
        '" class="' +
        typ[e.kind] +
        '"><title>' +
        titles[e.kind] +
        " · " +
        us(e.end - e.start) +
        "</title></rect>";
    }
  });
  inner += '<text x="52" y="230" text-anchor="end">Batch</text>';
  for (let i = 0; i < n; i++) {
    const xx = left + i * step;
    inner +=
      '<text x="' +
      (xx + step / 2) +
      '" y="230" text-anchor="middle" class="' +
      (i === selected ? "mark" : "") +
      '">' +
      (i + 1) +
      "</text>";
    inner +=
      '<rect role="button" aria-label="Select batch ' +
      (i + 1) +
      '" aria-pressed="' +
      (i === selected) +
      '" tabindex="0" data-batch="' +
      i +
      '" class="target ' +
      (i === selected ? "selected" : "") +
      '" x="' +
      xx +
      '" y="7" width="' +
      step +
      '" height="233" rx="4"><title>Batch ' +
      (i + 1) +
      " · " +
      fmt(t.demand.requests[i]) +
      " requests</title></rect>";
  }
  box.innerHTML =
    '<svg xmlns="http://www.w3.org/2000/svg" width="' +
    width +
    '" height="252" aria-label="Drift and device occupancy by batch">' +
    inner +
    "</svg>";
  const xx = left + selected * step;
  if (
    xx < box.scrollLeft + 20 ||
    xx + step > box.scrollLeft + box.clientWidth - 20
  )
    box.scrollLeft = Math.max(0, xx - box.clientWidth / 2);
}
function describe(e) {
  let name = titles[e.kind],
    note = "";
  if (e.probe) {
    name +=
      " · " +
      probeNames[e.probe] +
      " · " +
      e.bright +
      "/" +
      e.shots +
      " bright";
    const p = e.posterior;
    note =
      "Detuning " +
      fmt(p.mean[0], 2) +
      " ± " +
      fmt(p.sd[0], 2) +
      " MHz, gain error " +
      pct(p.mean[1]) +
      " ± " +
      pct(p.sd[1]) +
      ". Pass estimate " +
      pct(e.pass_probability);
  } else if (e.kind === "program") {
    note =
      "Frequency " +
      fmt(e.to[0] * 0.35, 2) +
      " MHz, drive ×" +
      fmt(1 / (1 + 0.02 * e.to[1]), 4);
  } else if (e.kind === "work") {
    note =
      fmt(e.count) +
      " of " +
      fmt(e.requested) +
      " served · " +
      e.pulse +
      " pulse · phase " +
      fmt((e.phase * 360) / 20000, 1) +
      "° at start";
  } else if (e.kind === "assessment") {
    note =
      "Pass estimate " +
      pct(e.before) +
      " → " +
      pct(e.after) +
      " · " +
      e.status;
  } else if (e.kind === "decision") {
    note = e.probes.length
      ? e.probes.map((k) => probeNames[k]).join(", ")
      : "Continue work";
  } else if (e.kind === "update" && e.applied) {
    note =
      String(e.trim) === String(e.applied)
        ? "Hold current settings"
        : "Change control settings";
  }
  return (
    '<div class="event ' +
    typ[e.kind] +
    '"><time>' +
    fmt((e.end - e.start) / 1000, 2) +
    "</time><div><b>" +
    name +
    "</b>" +
    (note ? "<small>" + note + "</small>" : "") +
    "</div></div>"
  );
}
function detail() {
  const b = selected,
    spec = data.tape.demand,
    run = data.runs[1],
    edit = run.edits[b] || {};
  $("previous").disabled = b === 0;
  $("next").disabled = b + 1 === spec.requests.length;
  $("batch").textContent = "Batch " + (b + 1) + " of " + spec.requests.length;
  $("range").textContent =
    fmt((b * spec.batch_ns) / 1000, 1) +
    "–" +
    us((b + 1) * spec.batch_ns) +
    " · " +
    fmt(spec.requests[b]) +
    " requested";
  $("detail").innerHTML = data.runs
    .map((r, i) => {
      const q = r.batches[b];
      return (
        '<div class="trail"><h3>' +
        badge(i) +
        names[r.policy] +
        '</h3><p class="note">' +
        fmt(q.qualified) +
        " qualified · " +
        fmt(q.missed) +
        " missed · " +
        fmt(q.rejected) +
        " rejected<br>" +
        (q.served
          ? "Infidelity " +
            fmt(q.infidelity * 1e6, 1) +
            " ppm · leakage " +
            fmt(q.leakage * 1e6, 1) +
            " ppm<br>"
          : "") +
        "Times in μs · estimates show mean ± 1 SD</p>" +
        byBatch(r, b).map(describe).join("") +
        "</div>"
      );
    })
    .join("");
  const fixed = ["nominal", "robust"].includes(run.policy);
  $("edit").hidden = fixed;
  $("probe").value = edit.probe || "auto";
  const manual = Array.isArray(edit.apply);
  $("move").value = manual ? "manual" : edit.apply || "auto";
  $("manual").hidden = !manual;
  $("frequency").required = $("gain").required = manual;
  const start = byBatch(run, b)[0].trim;
  $("frequency").value = manual ? edit.apply[0] : start[0];
  $("gain").value = manual ? edit.apply[1] : start[1];
  const list = Object.keys(run.edits).map((k) => Number(k) + 1);
  $("edits").textContent = fixed
    ? "Choose a feedback policy for B to branch."
    : list.length
      ? "B edited at " + list.join(", ")
      : "No edits in B";
  $("clear").disabled = !list.length;
  $("undo").disabled = !historyList.length;
  const choices =
    byBatch(run, b).find((x) => x.kind === "decision")?.choices || {};
  $("forecasts").innerHTML = Object.keys(choices).length
    ? "<p>Expected gates include up to two more batches at fixed drift. Information in natural units (nats) concerns detuning and gain before a change.</p><table><thead><tr><th>Action</th><th>Block</th><th>Nats/s</th><th>Expected gates</th></tr></thead><tbody>" +
      Object.entries(choices)
        .map(
          ([q, v]) =>
            "<tr><td>" +
            probeNames[q] +
            "</td><td>" +
            us(v.ns) +
            "</td><td>" +
            fmt(v.rate, 1) +
            "</td><td>" +
            fmt(v.expected, 1) +
            "</td></tr>",
        )
        .join("") +
      "</tbody></table>"
    : "<p>This policy has a fixed schedule.</p>";
  const pairs = [
    [
      "Served infidelity (ppm)",
      (r) =>
        r.totals.infidelity == null ? "—" : fmt(r.totals.infidelity * 1e6, 2),
    ],
    [
      "Leakage (ppm)",
      (r) => (r.totals.leakage == null ? "—" : fmt(r.totals.leakage * 1e6, 2)),
    ],
    ["Shots", (r) => fmt(r.totals.shots)],
    ["Changes", (r) => fmt(r.totals.corrections)],
    ["Reset", (r) => us(r.charges.reset_ns || 0)],
    ["Probe pulses and Ramsey waits", (r) => us(r.charges.pulse_ns || 0)],
    ["Readout", (r) => us(r.charges.readout_ns || 0)],
    ["Extra wait", (r) => us(r.charges.wait_ns || 0)],
    [
      "Program and settle",
      (r) => us((r.charges.program || 0) + (r.charges.settle || 0)),
    ],
    ["Blocking decisions", (r) => us(r.totals.blocking_ns)],
    ["Service", (r) => us(r.totals.work_ns)],
    ["Idle", (r) => us(r.totals.idle_ns)],
    ["Whole horizon", (r) => us(r.totals.horizon_ns)],
  ];
  $("quality").innerHTML =
    "<table><thead><tr><th>Whole trajectory</th><th>A</th><th>B</th></tr></thead><tbody>" +
    pairs
      .map(
        ([k, f]) =>
          "<tr><td>" +
          k +
          "</td><td>" +
          f(data.runs[0]) +
          "</td><td>" +
          f(data.runs[1]) +
          "</td></tr>",
      )
      .join("") +
    "</tbody></table>";
}
function select(i) {
  if (!data || busy) return;
  selected = Math.max(0, Math.min(i, data.tape.demand.requests.length - 1));
  chart();
  detail();
}
function lock() {
  for (const id of [
    "play",
    "fork",
    "pin",
    "undo",
    "clear",
    "applyPath",
    "path",
    "save",
    "demo",
    "open",
  ]) {
    $(id).disabled =
      busy ||
      (!data && ["save", "path"].includes(id)) ||
      (dirty && ["pin", "fork", "undo", "clear"].includes(id));
  }
  if (data && !busy && !dirty) {
    $("undo").disabled = !historyList.length;
    $("clear").disabled = !Object.keys(data.runs[1].edits).length;
  }
  for (const input of document.querySelectorAll(
    "#experiment select,#experiment input",
  ))
    input.disabled = busy;
  $("scale").disabled = busy || $("regime").value === "custom";
}
async function request(payload, mode = "new", at = selected) {
  if (busy) return;
  busy = true;
  lock();
  say("Simulating both schedules and scoring requests…");
  try {
    let result;
    if (standalone) {
      await new Promise((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(resolve)),
      );
      result = standalone(payload);
    } else {
      const reply = await fetch("/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      result = await reply.json();
      if (!reply.ok) throw new Error(result.error);
    }
    if (mode === "new") historyList = [];
    else if (mode === "undo") historyList.pop();
    else historyList.push(data.runs.map(clean));
    data = result;
    dirty = false;
    busy = false;
    $("first").value = data.runs[0].policy;
    $("second").value = data.runs[1].policy;
    if (mode === "new" && !payload.design) $("regime").value = "custom";
    $("seed").value = data.tape.seed;
    $("wait").value = data.tape.demand.extra_ns;
    $("view").hidden = false;
    if ($("editor").open) $("editor").close();
    say(
      (payload.example ? "Recovery example · " : "") +
        "Same input for A and B · Seed " +
        data.tape.seed +
        (standalone
          ? " · Offline replay"
          : " · " + data.runs[0].tape_id.slice(0, 12)),
    );
    summary();
    select(at);
    return true;
  } catch (e) {
    say("Replay failed. " + e.message, true);
    $("editError").textContent = e.message;
    return false;
  } finally {
    busy = false;
    lock();
  }
}
function launch() {
  const arms = [$("first").value, $("second").value].map((policy) => ({
    policy,
    edits: {},
  }));
  if ($("regime").value === "custom" && data) {
    const tape = structuredClone(data.tape);
    tape.seed = +$("seed").value;
    tape.demand.extra_ns = +$("wait").value;
    return request({ tape, arms });
  }
  if (standalone) $("seed").value = offlineData.seed;
  return request({
    design: {
      regime: $("regime").value,
      seed: +$("seed").value,
      scale: +$("scale").value,
      extra_ns: +$("wait").value,
    },
    arms,
  });
}
function rerun(arms, mode = "edit") {
  return request({ tape: data.tape, arms }, mode);
}
$("chart").onclick = (e) => {
  if (e.target.hasAttribute("data-batch")) select(+e.target.dataset.batch);
};
$("chart").onkeydown = (e) => {
  if (
    ["Enter", " ", "ArrowRight", "ArrowLeft"].includes(e.key) &&
    e.target.hasAttribute("data-batch")
  ) {
    e.preventDefault();
    select(
      +e.target.dataset.batch +
        (e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0),
    );
    $("chart")
      .querySelector('[data-batch="' + selected + '"]')
      .focus();
  }
};
$("previous").onclick = () => select(selected - 1);
$("next").onclick = () => select(selected + 1);
$("signal").onchange = chart;
new ResizeObserver(chart).observe($("chart"));
$("experiment").onsubmit = (e) => {
  e.preventDefault();
  launch();
};
$("experiment").oninput = () => {
  dirty = true;
  lock();
  say("Settings changed. Run comparison to replace the current branches.");
};
$("demo").onclick = () => request({ example: true }, "new", 1);
$("move").onchange = () => {
  $("manual").hidden = $("move").value !== "manual";
  $("frequency").required = $("gain").required = !$("manual").hidden;
};
$("edit").onsubmit = (e) => {
  e.preventDefault();
  const arms = data.runs.map(clean),
    apply =
      $("move").value === "manual"
        ? [+$("frequency").value, +$("gain").value]
        : $("move").value;
  const probe = $("probe").value;
  if (apply === "auto" && probe === "auto") delete arms[1].edits[selected];
  else arms[1].edits[selected] = { probe, apply };
  rerun(arms);
};
$("pin").onclick = () => rerun([clean(data.runs[1]), clean(data.runs[1])]);
$("undo").onclick = () => rerun(historyList.at(-1), "undo");
$("clear").onclick = () =>
  rerun([clean(data.runs[0]), { policy: data.runs[1].policy, edits: {} }]);
$("path").onclick = () => {
  $("editError").textContent = "";
  $("source").value = JSON.stringify(data.tape, null, 2);
  $("editor").showModal();
};
$("cancel").onclick = () => $("editor").close();
$("pathForm").onsubmit = (e) => {
  e.preventDefault();
  try {
    request({
      tape: JSON.parse($("source").value),
      arms: data.runs.map(clean),
    });
  } catch (err) {
    $("editError").textContent = err.message;
  }
};
$("save").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = "driftlock-" + data.tape.seed + "-branches.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("open").onclick = () => $("upload").click();
$("upload").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    if (file.size > 16000000) throw new Error("Select a JSON file under 16 MB");
    const obj = JSON.parse(await file.text());
    const arms =
      obj.runs?.length >= 2
        ? obj.runs.slice(0, 2).map(clean)
        : [$("first").value, $("second").value].map((policy) => ({
            policy,
            edits: {},
          }));
    await request({ tape: obj.tape || obj, arms }, "new", 0);
  } catch (err) {
    say("Import failed. " + err.message, true);
  } finally {
    e.target.value = "";
  }
};
if (standalone) {
  $("seed").value = offlineData.seed;
  $("seed").readOnly = true;
  $("seed").title =
    "This file contains a fixed shot stream. Export another seed from the command line.";
  if (offlineData.start)
    request({
      tape: offlineData.start,
      arms: ["information", "value"].map((policy) => ({ policy, edits: {} })),
    });
  else launch();
} else launch();
