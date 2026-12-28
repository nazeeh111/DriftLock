"""Export a standalone editable timeline. No browser services or runtime downloads."""

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .clock import CHECKS, OBSERVE, PROGRAM, READOUT, RESET, ROUTE, SETTLE, UPDATE
from .diagnosis import branches, example
from .inference import INITIAL, JUMP, STATES
from .physics import PROBES
from .policy import HORIZON, PERIOD, POLICIES
from .pulses import DURATION
from .response import ERROR_LIMIT, LEAK_LIMIT, response
from .scenario import REGIMES, Tape, generate
from .workbench import WEB


def _streams(seed, n):
    """Same exogenous random numbers as replay.observer, grouped by shot role."""
    recordings = {}
    for role, idx, probes, length in (
        (0, 0, PROBES, 128),
        (0, 1, ["ramsey+"], 128),
        (1, 0, [CHECKS[0]], 64),
        (1, 1, [CHECKS[1]], 64),
    ):
        for probe in probes:
            key = f"{role}/{idx}/{probe}"
            j = list(PROBES).index(probe)
            recordings[key] = [
                np.random.default_rng([seed, b, role, j, idx]).random(length).tolist()
                for b in range(n)
            ]
    return recordings


def _coefficients(model):
    return {
        q: [s.get_coeffs().tolist() for s in v.fit]
        for q, v in {**model.metrics, **model.probes}.items()
    }


def payload(tape=None):
    seed = 17 if tape is None else tape.seed
    n = max(16, len(tape.demand.requests) if tape else 0)
    if n > 64:
        raise ValueError("Standalone editor supports up to 64 batches")
    # Only exogenous shots are tied to a seed. The controller is recomputed on edits.
    streams = {seed: _streams(seed, n)}
    if seed != 5:
        streams[5] = _streams(5, 3)
    seeds = {r: asdict(generate(r, seed)) for r in REGIMES}
    knots = response().metrics["nominal"].fit[0].get_knots()
    return {
        "seed": seed,
        "designs": seeds,
        "start": asdict(tape) if tape else None,
        "demo": {"tape": asdict(example()), "arms": branches()},
        "uniforms": streams,
        "states": STATES.tolist(),
        "initial": INITIAL.tolist(),
        "jump": JUMP.tolist(),
        "surfaces": [_coefficients(response(i)) for i in (False, True)],
        "knots": [k.tolist() for k in knots],
        "limits": [ERROR_LIMIT, LEAK_LIMIT],
        "pulse": DURATION,
        "probes": PROBES,
        "checks": CHECKS,
        "policies": POLICIES,
        "timing": {
            "reset": RESET,
            "readout": READOUT,
            "route": ROUTE,
            "update": UPDATE,
            "program": PROGRAM,
            "settle": SETTLE,
            "assess": OBSERVE,
            "lookahead": HORIZON,
            "period": PERIOD,
        },
    }


def export(path, tape=None):
    src = (WEB / "index.html").read_text()
    data = json.dumps(payload(tape), allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    src = src.replace(
        '<link rel="stylesheet" href="/ui.css">',
        "<style>" + (WEB / "ui.css").read_text() + "</style>",
    )
    src = src.replace('<script src="/ui.js" defer></script>', "")
    body = (
        "const offlineData="
        + data
        + ";\n"
        + (WEB / "portable.js").read_text()
        + "\n"
        + (WEB / "ui.js").read_text()
    )
    src = src.replace("</body>", "<script>" + body + "</script>\n</body>")
    Path(path).write_text(src, encoding="utf-8")


def main():
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path)
    cli.add_argument("--tape", type=Path)
    args = cli.parse_args()
    export(args.path, Tape.load(args.tape) if args.tape else None)


if __name__ == "__main__":
    main()
