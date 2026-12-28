// Independent browser replay of the pinned finite-shot protocol. All arrays come from the wheel.
function portableEngine(db) {
  const N = db.states.length,
    C = db.timing,
    duration = db.pulse.nominal;
  const probes = Object.keys(db.probes),
    models = new Map();
  const check = (ok, msg) => {
    if (!ok) throw new Error(msg);
  };
  const integer = (x, a, b) => Number.isInteger(x) && a <= x && x <= b;
  const sum = (a) => a.reduce((x, y) => x + y, 0);
  const grid = () => new Float64Array(N);
  const clip = (v, min, max) => Math.max(min, Math.min(max, v));
  const same = (a, b) => a[0] === b[0] && a[1] === b[1];
  const feasible = (x, y) => integer(x, -6, 6) && integer(y, -5, 5);
  const reachable = (a, b) =>
    feasible(...b) && Math.abs(a[0] - b[0]) <= 2 && Math.abs(a[1] - b[1]) <= 2;
  const pass = (m) => m[0] <= db.limits[0] && m[1] <= db.limits[1];
  // Evaluate a tensor product of degree-five B-splines on the solved support.
  const wx = new Float64Array(6),
    wy = wx.slice(),
    left = wx.slice(),
    right = wx.slice();
  function basis(k, x, w) {
    let i = 5;
    while (i < k.length - 7 && x >= k[i + 1]) i++;
    w[0] = 1;
    for (let j = 1; j <= 5; j++) {
      left[j] = x - k[i + 1 - j];
      right[j] = k[i + j] - x;
      let last = 0;
      for (let r = 0; r < j; r++) {
        const a = w[r] / (right[r + 1] + left[j - r]);
        w[r] = last + right[r + 1] * a;
        last = left[j - r] * a;
      }
      w[j] = last;
    }
    return i - 5;
  }
  function surface(m, q, d, g, tr) {
    const a = basis(db.knots[0], d - tr[0] * 0.35, wx),
      b = basis(db.knots[1], (1 + g) / (1 + 0.02 * tr[1]), wy);
    const coeff = db.surfaces[m][q],
      width = db.knots[1].length - 6;
    let one = 0,
      two = 0;
    for (let i = 0; i <= 5; i++) {
      const off = (i + a) * width + b;
      for (let j = 0; j <= 5; j++) {
        const v = wx[i] * wy[j];
        one += v * coeff[0][off + j];
        two += v * coeff[1][off + j];
      }
    }
    return [one, two];
  }
  function bright([p0, p1], b) {
    return (
      p0 * clip(0.045 + 0.3 * b, 0.004, 0.996) +
      p1 * clip(0.935 + 0.75 * b, 0.004, 0.996) +
      (1 - p0 - p1) * clip(0.76 + 0.55 * b, 0.004, 0.996)
    );
  }
  function model(tr) {
    const key = tr.join(",");
    if (models.has(key)) return models.get(key);
    const ok = [],
      obs = Object.fromEntries(probes.map((q) => [q, grid()]));
    for (let i = 0; i < N; i += 3) {
      const [d, g] = db.states[i];
      if (pass(surface(0, "nominal", d, g, tr))) ok.push(i / 3);
      for (const q of probes) {
        const pop = surface(0, q, d, g, tr);
        for (let j = i; j < i + 3; j++)
          obs[q][j] = bright(pop, db.states[j][2]);
      }
    }
    const item = { ok, obs };
    models.set(key, item);
    return item;
  }
  function marginal(p) {
    const a = new Float64Array(N / 3);
    for (let i = 0; i < a.length; i++)
      a[i] = p[3 * i] + p[3 * i + 1] + p[3 * i + 2];
    return a;
  }
  function probability(p, tr) {
    const a = marginal(p);
    let v = 0;
    for (const k of model(tr).ok) v += a[k];
    return v;
  }
  function predict(p) {
    for (const [stride, n, w] of [
      [45, 17, 0.115],
      [3, 15, 0.1],
      [1, 3, 0.035],
    ]) {
      const z = p.slice();
      for (let i = 0; i < N - stride; i++)
        if (Math.floor(i / stride) % n < n - 1) {
          const delta = w * (p[i + stride] - p[i]);
          z[i] += delta;
          z[i + stride] -= delta;
        }
      p = z;
    }
    return p.map((v, j) => 0.93 * v + 0.07 * db.jump[j]);
  }
  function stats(p) {
    const mean = [0, 0, 0],
      sd = [0, 0, 0];
    let best = 0,
      corr = 0,
      mass = 0;
    for (let i = 0; i < N; i++) {
      const s = db.states[i];
      if (p[i] > p[best]) best = i;
      if (s[2] !== 0) mass += p[i];
      for (let j = 0; j < 3; j++) mean[j] += s[j] * p[i];
    }
    for (let i = 0; i < N; i++) {
      const s = db.states[i];
      corr += p[i] * (s[0] - mean[0]) * (s[1] - mean[1]);
      for (let j = 0; j < 3; j++) sd[j] += p[i] * (s[j] - mean[j]) ** 2;
    }
    const dev = sd.map(Math.sqrt);
    return {
      mean,
      sd: dev,
      map: db.states[best],
      correlation: corr / Math.max(1e-14, dev[0] * dev[1]),
      drift_bias_mass: mass,
    };
  }
  function near(tr) {
    const f = [];
    for (let i = -2; i <= 2; i++)
      for (let j = -2; j <= 2; j++) {
        const a = [tr[0] + i, tr[1] + j];
        if (feasible(...a)) f.push(a);
      }
    const dist = (a) => (a[0] - tr[0]) ** 2 + (a[1] - tr[1]) ** 2;
    return f.sort((a, b) => dist(a) - dist(b));
  }
  const stride = (q, s) => C.reset + db.probes[q] + C.readout + s.extra_ns;
  const cost = (q, s) => stride(q, s) * s.shots + C.update;
  const intervention = (s) =>
    C.program +
    C.settle +
    C.assess +
    s.check_shots * sum(db.checks.map((q) => stride(q, s)));
  const bestIndex = (a) => a.reduce((j, v, i) => (v > a[j] ? i : j), 0);
  function terminal(s, b, tr, ns) {
    const cap = (t) =>
      Math.min(s.requests[b], Math.floor(t / duration)) +
      sum(
        s.requests
          .slice(b + 1, b + C.lookahead)
          .map((v) => Math.min(v, Math.floor(s.batch_ns / duration))),
      );
    const extra = intervention(s);
    return (ns < extra ? [tr] : near(tr)).map((a, j) => ({
      a,
      ok: model(a).ok,
      n: cap(ns - (j ? extra : 0)),
    }));
  }
  function reward(m, actions) {
    return actions.map(({ ok, n }) => {
      let p = 0;
      for (const j of ok) p += m[j];
      return n * p;
    });
  }
  function scores(s, b, p, tr) {
    const remaining = s.batch_ns - C.route,
      base = marginal(p);
    const expected = reward(base, terminal(s, b, tr, remaining))[0];
    const choices = { continue: { expected, nats: 0, rate: 0, ns: C.route } };
    for (const q of probes) {
      const expense = cost(q, s);
      if (expense > remaining) continue;
      const actions = terminal(s, b, tr, remaining - expense),
        r = model(tr).obs[q];
      const joint = grid(),
        m = new Float64Array(N / 3);
      let gain = 0,
        value = 0,
        logChoose = 0;
      const l0 = r.map((v) => Math.log(1 - v)),
        l1 = r.map(Math.log);
      for (let k = 0; k <= s.shots; k++) {
        let pk = 0;
        for (let i = 0; i < N; i++)
          joint[i] =
            p[i] * Math.exp(logChoose + k * l1[i] + (s.shots - k) * l0[i]);
        for (let i = 0; i < m.length; i++) {
          m[i] = joint[3 * i] + joint[3 * i + 1] + joint[3 * i + 2];
          pk += m[i];
        }
        for (let i = 0; i < m.length; i++)
          if (m[i] > 0 && base[i] * pk > 0)
            gain += m[i] * Math.log(m[i] / (base[i] * pk));
        value += Math.max(...reward(m, actions));
        if (k < s.shots) logChoose += Math.log((s.shots - k) / (k + 1));
      }
      const ns = C.route + expense,
        nats = Math.max(0, gain);
      choices[q] = { nats, rate: (nats * 1e9) / ns, expected: value, ns };
    }
    return choices;
  }
  function decide(policy, s, b, p, tr) {
    if (policy === "periodic") {
      const pair = ["train", "ramsey+"];
      return [
        b % C.period === 0 &&
        C.route + sum(pair.map((q) => cost(q, s))) <= s.batch_ns
          ? pair
          : [],
        {},
      ];
    }
    const table = scores(s, b, p, tr),
      names = Object.keys(table);
    const goal = policy === "value" ? "expected" : "rate";
    const q = names[bestIndex(names.map((k) => table[k][goal]))];
    const skip =
      policy === "gated" && table[q].expected <= table.continue.expected;
    return [q === "continue" || skip ? [] : [q], table];
  }
  function pathAt(tape) {
    const knots = tape.knots;
    let j = 0;
    return (t) => {
      while (j < knots.length - 2 && t > knots[j + 1][0]) j++;
      while (j > 0 && t < knots[j][0]) j--;
      const a = knots[j],
        b = knots[j + 1],
        frac = (t - a[0]) / (b[0] - a[0]);
      return [1, 2, 3].map((i) => a[i] + frac * (b[i] - a[i]));
    };
  }
  function sensor(tape) {
    const s = tape.demand,
      at = pathAt(tape);
    return (b, t, tr, q, role, i, n) => {
      const u =
        db.uniforms[tape.seed][[+(role === "check"), i, q].join("/")][b];
      let k = 0;
      for (let j = 0; j < n; j++) {
        const [d, g, o] = at(t + j * stride(q, s) + C.reset + db.probes[q] / 2);
        if (u[j] < bright(surface(+tape.mismatch, q, d, g, tr), o)) k++;
      }
      return k;
    };
  }
  function schedule(s, policy, edits, observe) {
    let p = Float64Array.from(db.initial),
      t = 0,
      phase = 0,
      intercept = 0,
      tr = [0, 0],
      b = 0;
    const fixed = Object.hasOwn(db.pulse, policy),
      pulse = fixed ? policy : "nominal",
      events = [];
    check(db.policies.includes(policy), "Unknown policy");
    check(
      !fixed || Object.keys(edits).length === 0,
      "Select a feedback controller for edits",
    );
    for (const key of Object.keys(edits))
      check(
        integer(+key, 0, s.requests.length - 1) && key === String(+key),
        "Invalid batch",
      );
    function tick(kind, length, fields = {}) {
      check(
        length >= 0 && t + length <= (b + 1) * s.batch_ns,
        "Operation exceeds the deadline",
      );
      const e = {
        kind,
        batch: b,
        start: t,
        end: t + length,
        phase,
        trim: tr,
        intercept,
        ...fields,
      };
      t += length;
      phase = (((phase + 7 * tr[0] * length) % 20000) + 20000) % 20000;
      e.phase_end = phase;
      events.push(e);
      return e;
    }
    function sample(q, role, index, n) {
      const k = observe(b, t, tr, q, role, index, n),
        pr = model(tr).obs[q];
      const z = 1.959963984540054,
        h = k / n,
        den = 1 + (z * z) / n,
        mid = (h + (z * z) / (2 * n)) / den;
      const half =
        (z * Math.sqrt((h * (1 - h)) / n + (z * z) / (4 * n * n))) / den;
      p = p.map(
        (v, i) =>
          v * Math.exp(k * Math.log(pr[i]) + (n - k) * Math.log(1 - pr[i])),
      );
      const scale = sum(p);
      p = p.map((v) => v / scale);
      tick(role, n * stride(q, s), {
        probe: q,
        index,
        shots: n,
        bright: k,
        reset_ns: C.reset,
        readout_ns: C.readout,
        pulse_ns: db.probes[q],
        wait_ns: s.extra_ns,
        interval: [k === 0 ? 0 : mid - half, k === n ? 1 : mid + half],
        posterior: stats(p),
        pass_probability: probability(p, tr),
      });
    }
    for (b = 0; b < s.requests.length; b++) {
      const end = (b + 1) * s.batch_ns;
      if (!fixed) {
        if (b) p = predict(p);
        let [qs, choices] = decide(policy, s, b, p, tr);
        const change = edits[b] || {},
          q = change.probe || "auto",
          apply = change.apply || "auto";
        check(
          ["auto", "continue", ...probes].includes(q),
          "Unknown diagnostic",
        );
        if (q !== "auto") qs = q === "continue" ? [] : [q];
        check(
          qs.length || apply === "auto" || apply === "hold",
          "A change requires a fresh diagnostic",
        );
        check(
          ["auto", "correct", "hold"].includes(apply) ||
            (Array.isArray(apply) && apply.length === 2),
          "Unknown response",
        );
        tick("decision", C.route, { choices, probes: qs, prior: stats(p) });
        let block;
        qs.forEach((v, j) => {
          sample(v, "diagnostic", j, s.shots);
          block = tick("update", C.update);
        });
        if (qs.length) {
          const act = terminal(s, b, tr, end - t),
            v = reward(marginal(p), act);
          let j = bestIndex(v);
          if (["point", "periodic"].includes(policy)) {
            const mu = stats(p).mean;
            j = bestIndex(
              act.map(
                ({ a }) =>
                  -(
                    ((a[0] * 0.35 - mu[0]) / 0.35) ** 2 +
                    ((a[1] * 0.02 - mu[1]) / 0.02) ** 2
                  ),
              ),
            );
          }
          let target = act[j].a;
          if (apply === "hold") target = tr;
          if (apply === "correct") {
            check(act.length > 1, "No time for a change and recovery check");
            target = act[1 + bestIndex(v.slice(1))].a;
          }
          if (Array.isArray(apply)) target = apply;
          Object.assign(block, {
            suggested: act[j].a,
            applied: target,
            hold_value: v[0],
            change_value: v.length > 1 ? Math.max(...v.slice(1)) : null,
          });
          if (!same(tr, target)) {
            check(
              reachable(tr, target),
              "Trim exceeds an actuator or step limit",
            );
            check(
              intervention(s) <= end - t,
              "Recovery check would exceed the deadline",
            );
            tick("program", C.program, { to: target });
            tr = target;
            intercept = (((phase - 7 * t * tr[0]) % 20000) + 20000) % 20000;
            tick("settle", C.settle);
            const before = probability(p, tr);
            db.checks.forEach((v, i) => sample(v, "check", i, s.check_shots));
            const after = probability(p, tr);
            tick("assessment", C.assess, {
              before,
              after,
              status: after >= 0.9 ? "supported" : "uncertain",
            });
          }
        }
      }
      const requested = s.requests[b],
        count = Math.min(requested, Math.floor((end - t) / db.pulse[pulse]));
      tick("work", count * db.pulse[pulse], { pulse, requested, count });
      if (t < end) tick("idle", end - t);
    }
    return events;
  }
  function score(tape, arm) {
    const { policy, edits = {} } = arm,
      s = tape.demand,
      events = schedule(s, policy, edits, sensor(tape));
    const horizon = s.batch_ns * s.requests.length,
      batches = [],
      charges = {},
      at = pathAt(tape);
    const totals = {
      horizon_ns: horizon,
      requested: sum(s.requests),
      served: 0,
      qualified: 0,
      over_error: 0,
      over_leakage: 0,
      corrections: 0,
      shots: 0,
    };
    let errors = 0,
      leaks = 0;
    const charge = (k, v) => {
      charges[k] = (charges[k] || 0) + v;
    };
    for (const e of events) {
      charge(e.kind, e.end - e.start);
      if (e.kind === "program") totals.corrections++;
      if (e.shots) {
        totals.shots += e.shots;
        charge(e.kind + "_shots", e.shots);
        for (const key of ["reset_ns", "pulse_ns", "readout_ns", "wait_ns"])
          charge(key, e.shots * e[key]);
      }
      if (e.kind !== "work") continue;
      let err = 0,
        leak = 0,
        ok = 0,
        oe = 0,
        ol = 0;
      for (let i = 0; i < e.count; i++) {
        const [d, g] = at(e.start + (i + 0.5) * db.pulse[e.pulse]);
        const m = surface(+tape.mismatch, e.pulse, d, g, e.trim);
        err += m[0];
        leak += m[1];
        if (pass(m)) ok++;
        if (m[0] > db.limits[0]) oe++;
        if (m[1] > db.limits[1]) ol++;
      }
      errors += err;
      leaks += leak;
      totals.qualified += ok;
      totals.served += e.count;
      totals.over_error += oe;
      totals.over_leakage += ol;
      batches.push({
        batch: e.batch,
        requested: e.requested,
        served: e.count,
        missed: e.requested - e.count,
        rejected: e.count - ok,
        qualified: ok,
        over_error: oe,
        over_leakage: ol,
        infidelity: e.count ? err / e.count : null,
        leakage: e.count ? leak / e.count : null,
      });
    }
    const cal = sum(
      ["diagnostic", "check", "program", "settle"].map((k) => charges[k] || 0),
    );
    const block = sum(
      ["decision", "update", "assessment"].map((k) => charges[k] || 0),
    );
    Object.assign(totals, {
      infidelity: totals.served ? errors / totals.served : null,
      leakage: totals.served ? leaks / totals.served : null,
      throughput: (totals.qualified * 1e9) / horizon,
      missed: totals.requested - totals.served,
      rejected: totals.served - totals.qualified,
      missed_useful: totals.requested - totals.qualified,
      calibration_ns: cal,
      blocking_ns: block,
      downtime_ns: cal + block,
      idle_ns: charges.idle || 0,
      work_ns: charges.work,
    });
    return { events, edits, totals, batches, policy, charges };
  }
  return (input) => {
    const request = input.example ? db.demo : input;
    let tape = request.tape;
    if (!tape) {
      const settings = request.design;
      tape = structuredClone(db.designs[settings.regime]);
      tape.demand.extra_ns = settings.extra_ns;
      for (const k of tape.knots) {
        k[1] = clip(k[1] * settings.scale, -2.8, 2.8);
        k[2] = clip(k[2] * settings.scale, -0.14, 0.14);
      }
    }
    const spec = tape.demand,
      m = spec.requests.length,
      knots = tape.knots;
    check(
      integer(tape.seed, 0, 4294967295) &&
        Object.hasOwn(db.uniforms, tape.seed) &&
        m <= db.uniforms[tape.seed]["0/0/train"].length,
      "This standalone file has fixed shot seeds and batch capacity. Export another path with driftlock timeline.",
    );
    check(
      typeof tape.mismatch === "boolean" &&
        integer(spec.batch_ns, 10000, 500000) &&
        integer(spec.extra_ns, 0, 20000) &&
        integer(spec.shots, 1, 128) &&
        integer(spec.check_shots, 1, 64) &&
        m > 0 &&
        spec.requests.every((r) => integer(r, 0, 100000)),
      "Invalid timing or requests",
    );
    check(
      knots.length >= 2 &&
        knots.length <= 2048 &&
        knots[0][0] === 0 &&
        knots.at(-1)[0] === spec.batch_ns * m &&
        knots.every(
          (k, i) =>
            k.length === 4 &&
            k.every(Number.isFinite) &&
            (!i || k[0] > knots[i - 1][0]) &&
            Math.abs(k[1]) <= 2.8 &&
            Math.abs(k[2]) <= 0.14 &&
            Math.abs(k[3]) <= 0.2,
        ),
      "Invalid trajectory knots",
    );
    check(request.arms.length === 2, "Select two schedules");
    return {
      schema: "driftlock/portable/1",
      limits: db.limits,
      tape,
      runs: request.arms.map((a) => score(tape, a)),
    };
  };
}
