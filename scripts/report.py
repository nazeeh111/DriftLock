"""Render the paired break-even map and generate reader-facing tables from the CSV files."""

import csv
import json
import os
from pathlib import Path

import matplotlib
import numpy as np

os.environ.setdefault("MPL_IGNORE_SYSTEM_FONTS", "1")
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
REGIMES = ["quiet", "gradual", "abrupt", "readout", "mismatch"]
NAMES = ["Quiet", "Gradual", "Abrupt", "Readout shift", "Mismatch"]
POLICIES = ["nominal", "robust", "periodic", "point", "information", "gated", "value"]
LABELS = ["Nominal", "Robust", "Periodic", "Point", "Information", "Gated", "Work"]


def rows(name):
    with (OUT / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def ci(row, scale=1, decimals=2):
    a, b, c = [float(row[k]) * scale for k in ("mean", "low", "high")]
    return f"{a:.{decimals}f} [{b:.{decimals}f}, {c:.{decimals}f}]"


def heatmap():
    data = {
        (r["second"], float(r["scale"]), int(r["extra_ns"])): r
        for r in rows("map_paired")
        if r["metric"] == "throughput" and r["first"] == "value"
    }
    scales = sorted({k[1] for k in data})
    costs = sorted({k[2] for k in data})
    color = LinearSegmentedColormap.from_list(
        "work",
        [(0, "#944322"), (0.36, "#edb78c"), (0.5, "#f7f7f4"), (0.68, "#9fd3cc"), (1, "#006157")],
    )
    ink = "#192a31"
    plt.rcParams.update(
        {
            "text.color": ink,
            "axes.labelcolor": ink,
            "font.size": 10,
            "xtick.color": ink,
            "ytick.color": ink,
            "font.family": "DejaVu Sans",
        }
    )
    fig, axs = plt.subplots(2, 1, figsize=(7.35, 5.45))
    fig.subplots_adjust(left=0.155, bottom=0.12, right=0.992, top=0.92, hspace=0.58)
    for ax, base, tag in zip(axs, ["nominal", "robust"], ["a", "b"], strict=True):
        ax.set_xlim(-0.5, len(scales) - 0.5)
        ax.set_ylim(len(costs) - 0.5, -0.5)
        ax.set_xticks(range(len(scales)), [f"{s:g}" for s in scales])
        ax.set_yticks(range(len(costs)), [str(c) if c < 2000 else "2000†" for c in costs])
        ax.set_title(
            f"({tag})  Expected work minus {base} pulse",
            loc="left",
            fontsize=11,
            fontweight="bold",
            pad=7,
        )
        ax.set_ylabel("Wait (ns/shot)", labelpad=7)
        ax.tick_params(length=0, pad=5, labelsize=9.5)
        ax.spines[:].set_visible(False)
        for y, cost in enumerate(costs):
            for x, scale in enumerate(scales):
                r = data[base, scale, cost]
                m = float(r["mean"]) / 1e6
                crosses = float(r["low"]) <= 0 <= float(r["high"])
                rgb = color(float(np.clip(0.5 + m / 32, 0, 1)))
                ax.add_patch(
                    Rectangle((x - 0.5, y - 0.5), 1, 1, facecolor=rgb, edgecolor="white", lw=1.3)
                )
                a = f"{m:+.2f}" + ("*" if crosses else "")
                ax.text(
                    x,
                    y,
                    a,
                    ha="center",
                    va="center",
                    fontsize=9,
                    color="white" if m >= 11.8 or m <= -12 else "#102728",
                )
        ax.axhline(3.5, color=ink, ls="--", lw=1.1)
    axs[-1].set_xlabel("Gradual drift multiplier", labelpad=6)
    fig.savefig(OUT / "break-even.png", dpi=280, facecolor="white")
    plt.close(fig)


def chart():
    data = {
        (r["regime"], r["second"]): r
        for r in rows("main_paired")
        if r["metric"] == "throughput" and r["first"] == "value"
    }
    fig, ax = plt.subplots(figsize=(8.8, 3.85))
    fig.subplots_adjust(left=0.195, right=0.96, bottom=0.20, top=0.80)
    for i, (key, tone, label, marker) in enumerate(
        [
            ("nominal", "#00766c", "Fixed nominal", "o"),
            ("information", "#c0682e", "Information rate", "s"),
            ("gated", "#455c84", "Gated information", "D"),
        ]
    ):
        r = [data[g, key] for g in REGIMES]
        m, lo, hi = np.array([[float(x[k]) / 1e6 for x in r] for k in ("mean", "low", "high")])
        ax.errorbar(
            m,
            np.arange(5) + (i - 1) * 0.21,
            xerr=[m - lo, hi - m],
            color=tone,
            marker=marker,
            label=label,
            capsize=2.5,
            ms=5,
            lw=1.7,
            linestyle="none",
        )
    ax.set_ylim(4.55, -0.55)
    ax.set_yticks(range(5), NAMES)
    ax.set_xlim(-4, 17)
    ax.set_xticks(np.arange(-4, 17, 2))
    ax.grid(axis="x", color="#d8e0df", lw=0.7)
    ax.axvline(0, color="#405457", lw=1)
    ax.legend(loc="lower left", ncol=3, bbox_to_anchor=(0, 1.04), frameon=False, borderaxespad=0)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=8)
    ax.set_xlabel(
        "Expected work minus comparator  ·  million qualifying gates per simulated second",
        labelpad=10,
    )
    fig.savefig(OUT / "paired.png", dpi=230, facecolor="white")
    plt.close(fig)


def make_table(headers, lines):
    def line(values):
        return "| " + " | ".join(values) + " |"

    return "\n".join(
        [line(headers), line(["---"] + ["---:"] * (len(headers) - 1)), *[line(r) for r in lines]]
    )


def tables():
    means = {(r["regime"], r["policy"], r["metric"]): r for r in rows("main_means")}
    pair = {(r["regime"], r["first"], r["second"], r["metric"]): r for r in rows("main_paired")}
    doc = [
        "# Simulation results",
        """Each row summarizes 64 matched trajectories of 2.304 ms. Brackets give pointwise 95% percentile intervals from 4,000 bootstrap resamples of whole trajectories. All rates use the entire simulated device clock. Each comparison subtracts the second policy from the first on the same path. Positive throughput differences favor the first policy. Negative time and error differences favor the first policy.

## Qualifying gates per simulated second

Values are in millions. Work chooses a probe or continued service by expected qualifying requests. Gated skips the information-maximizing probe if the forecast favors continued service.""",
    ]
    doc.append(
        make_table(
            ["Regime", *LABELS],
            [
                [name] + [f"{float(means[g, p, 'throughput']['mean']) / 1e6:.2f}" for p in POLICIES]
                for g, name in zip(REGIMES, NAMES)
            ],
        )
    )
    doc += [
        "![Paired differences for three comparators](paired.png)",
        "## Paired throughput differences (millions/s)",
    ]
    doc.append(
        make_table(
            ["Regime", "Work − nominal", "Work − information", "Work − gated"],
            [
                [label]
                + [
                    ci(pair[g, "value", b, "throughput"], 1e-6)
                    for b in ("nominal", "information", "gated")
                ]
                for g, label in zip(REGIMES, NAMES)
            ],
        )
    )
    doc += [
        """At the default cost, expected work increases useful throughput relative to the nominal pulse under gradual drift and the specified model mismatch. Quiet and shifted-readout paths lose throughput. The abrupt-path interval straddles zero. The comparison with gated information is unresolved in all five regimes. The data do not establish a general advantage for the probe ranking itself.

## How work changes service

These are paired differences for expected work minus information rate. Missed requests expire unserved. Rejected gates were served but failed at least one limit. Infidelity and leakage are per-served-gate averages in parts per million (ppm). Calibration includes probes, resets, readout, waits, control changes, settling and recovery. Downtime adds blocking decisions. The remaining idle time reflects unused capacity."""
    ]
    for metrics in [
        [
            ("missed", "Missed", 1, 0),
            ("rejected", "Rejected", 1, 0),
            ("qualified", "Qualified", 1, 0),
        ],
        [("infidelity", "Infidelity (ppm)", 1e6, 1), ("leakage", "Leakage (ppm)", 1e6, 3)],
        [
            ("calibration_ns", "Calibration (μs)", 1e-3, 1),
            ("downtime_ns", "Downtime (μs)", 1e-3, 1),
            ("shots", "Shots", 1, 1),
        ],
    ]:
        doc.append(
            make_table(
                ["Regime"] + [x[1] for x in metrics],
                [
                    [label]
                    + [ci(pair[g, "value", "information", m], s, d) for m, _, s, d in metrics]
                    for g, label in zip(REGIMES, NAMES)
                ],
            )
        )
    doc += [
        """On gradual paths, fewer missed requests outweigh additional rejected gates. The higher rate comes with worse mean infidelity among served gates. Every change is followed by fresh measurements, which update the next decision. That evidence has a cost.

## Checking recovery

In the [posterior audit](recovery_check.csv), the work policy used 414 diagnostic blocks in gradual drift. The root mean squared error for detuning fell from 0.557 to 0.400 MHz. The gain error fell from 3.13 to 2.51 percentage points. These errors increased slightly on quiet and shifted-readout paths. Among the 120 supported changes under mismatch, 14 were followed by a failed first gate. The [trajectory totals](recovery_paths.csv) allow clustered resampling. A supported check is a model-based assessment.

## Correcting versus holding

Both branches use exactly the same information-policy history and diagnostic up to the batch 7 decision. One branch holds. The other takes the highest-scoring feasible nonzero trim, even when holding would be preferable. This estimates the effect of that intervention including the mandatory recovery check, conditional on this diagnostic schedule. Later decisions can differ."""
    ]
    doc.append(
        make_table(
            ["Regime", "Change in batch 7 qualified", "Change in full-path rate (millions/s)"],
            [
                [
                    label,
                    ci(pair[g, "correct", "hold", "local_qualified"], 1, 1),
                    ci(pair[g, "correct", "hold", "throughput"], 1e-6),
                ]
                for g, label in zip(REGIMES, NAMES)
            ],
        )
    )
    doc += [
        """## Break-even map

Each cell is the paired mean difference across 32 further seeds in millions of qualifying gates per second. Green means expected work gained service and orange means it lost service. An asterisk marks an interval containing zero. The dagger marks the row where no correction fits. The horizontal axis multiplies the gradual drift parameters before clipping at the supported range. The vertical axis adds a wait after each diagnostic or check shot. The sampled cells do not imply an interpolated boundary.""",
        "![Two paired break-even maps](break-even.png)",
        """Against nominal, the sign flips between multipliers 0.25 and 0.50 for added waits from 0 to 1,100 ns in this grid. At 2,000 ns a 40-shot diagnostic plus a bounded change and its 24 check shots cannot fit in a 144 μs batch. All 224 paths at this cost had zero corrections under either active objective. The work policy pays 25.6 μs for choosing to continue. Its advantage over information at that cost is entirely from declining infeasible calibration attempts. At large drift and high costs, a longer static robust pulse can beat feedback.

## What changes at lighter loads

In a supplemental [load sweep](load_paths.csv) on 32 further gradual paths, keeping the same drift while dividing each batch request count by three changed the work-minus-robust comparison from +8.41 [6.02, 10.74] to −0.53 [−0.76, −0.32] million/s. At one-third demand even the largest batch fits the long pulse. See the [paired estimates for each load](load_paired.csv).

## When leakage is decisive

The independent leakage limit rejected no additional gates in the main runs or map. An exploratory [anharmonicity sweep](leakage_stress.csv) kept both thresholds fixed. Among 108 pulse and offset settings, leakage alone rejected 12 at three levels and one at each of four and five levels. In a [four-level closed-loop replay](four_level.csv) on eight gradual and eight mismatch paths, three of eight information schedules changed under mismatch. Larger models can change decisions even when the final sign of a paired mean is stable.

## Data and checks

* [Primary path rows](main_paths.csv), [absolute estimates](main_means.csv), [all paired intervals](main_paired.csv), [study manifest](main_manifest.json)
* [Map path rows](map_paths.csv), [absolute estimates](map_means.csv), [paired cells](map_paired.csv), [map manifest](map_manifest.json)
* [Selected recovery example](recovery.json), [solver comparisons](numerics.json), [rescored schedules](rescore.json), [experimental comparison](experiment.json)

The assignment shift and mismatch stress tests use assumed values. These simulated rates make no claim about a physical processor or a particular laboratory.""",
    ]
    (OUT / "summary.md").write_text("\n\n".join(doc) + "\n")
    print("Paired table for the paper")
    for g in REGIMES:
        print(
            g,
            [
                ci(pair[g, "value", "information", k], factor, dec)
                for k, factor, dec in (
                    ("missed", 1e-3, 2),
                    ("infidelity", 1e6, 0),
                    ("leakage", 1e6, 3),
                    ("calibration_ns", 0.001, 0),
                    ("downtime_ns", 0.001, 0),
                )
            ],
        )
    print("Map size", json.loads((OUT / "map_manifest.json").read_text())["rows"])


if __name__ == "__main__":
    heatmap()
    chart()
    tables()
