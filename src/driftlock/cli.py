"""Command-line entry points. All simulation commands work offline."""

import argparse
import json
from pathlib import Path

from . import __version__
from .policy import POLICIES
from .replay import replay, write_json
from .scenario import REGIMES, Tape, generate


def parser():
    cli = argparse.ArgumentParser(prog="driftlock", description=__doc__)
    cli.add_argument("--version", action="version", version=__version__)
    sub = cli.add_subparsers(dest="cmd", required=True)
    path = sub.add_parser("generate", help="write an editable device trajectory and order book")
    path.add_argument("file", type=Path)
    path.add_argument("--regime", choices=REGIMES, default="gradual")
    path.add_argument("--seed", type=int, default=17)
    path.add_argument("--scale", type=float, default=1.0)
    path.add_argument(
        "--extra-ns", type=int, default=180, help="extra wait per diagnostic or check shot"
    )
    path.add_argument("--batches", type=int, default=16)
    play = sub.add_parser("replay", help="run several policies on the same trajectory")
    play.add_argument("file", type=Path)
    play.add_argument("--policies", nargs="+", choices=POLICIES, default=["information", "value"])
    play.add_argument("--edits", type=Path, help="JSON mapping policy to zero-based branch edits")
    play.add_argument("--out", type=Path, required=True)
    check = sub.add_parser(
        "verify", help="rerun the controllers, audit the clock and recount all gates"
    )
    check.add_argument("file", type=Path)
    bench = sub.add_parser(
        "study", help="compare paired held-out paths or sweep drift and probe cost"
    )
    bench.add_argument("kind", choices=["main", "map"])
    bench.add_argument("--out", type=Path, required=True)
    bench.add_argument("--count", type=int, help="limit the number of seeds for a quick smoke test")
    bench.add_argument("--jobs", type=int, default=1)
    bench.add_argument("--cache", type=Path, help="optional checked, resumable path cache")
    demo = sub.add_parser(
        "demo", help="branch an ambiguous diagnosis into holding and a bounded change"
    )
    demo.add_argument("--out", required=True, type=Path)
    view = sub.add_parser("serve", help="open a loopback experiment and branch editor")
    view.add_argument("--port", type=int, default=8765)
    timeline = sub.add_parser("timeline", help="export a self-contained HTML branch editor")
    timeline.add_argument("file", type=Path)
    timeline.add_argument("--tape", type=Path)
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        if args.cmd == "generate":
            path = generate(args.regime, args.seed, args.scale, args.extra_ns, args.batches)
            path.save(args.file)
            print(path.identity, args.file)
        elif args.cmd == "replay":
            if args.file.resolve() == args.out.resolve() or (
                args.edits and args.edits.resolve() == args.out.resolve()
            ):
                raise ValueError("Write the replay to a distinct path")
            tape = Tape.load(args.file)
            edits = {} if not args.edits else json.loads(args.edits.read_text())
            if set(edits) - set(args.policies):
                raise ValueError("A branch edit names a policy absent from the replay")
            result = replay(tape, args.policies, edits)
            write_json(args.out, result)
            print("Shared input", tape.identity)
            print(
                f"{'Policy':14} {'Qualified':>10} {'Missed':>10} {'Rejected':>10} {'Useful gates/s':>17}"
            )
            for r in result["runs"]:
                t = r["totals"]
                print(
                    f"{r['policy']:14} {t['qualified']:10,d} {t['missed']:10,d} {t['rejected']:10,d} {t['throughput']:17,.2f}"
                )
        elif args.cmd == "study":
            from .study import study

            study(args.out, args.kind, args.count, args.jobs, args.cache)
        elif args.cmd == "demo":
            from .diagnosis import demonstrate

            data = demonstrate()
            write_json(args.out, data)
            print(json.dumps(data["diagnosis"], indent=2))
        elif args.cmd == "timeline":
            from .portable import export

            if args.tape and args.tape.resolve() == args.file.resolve():
                raise ValueError("Write HTML to a separate file")
            export(args.file, Tape.load(args.tape) if args.tape else None)
            print(args.file.resolve())
        elif args.cmd == "serve":
            from .workbench import serve

            serve(args.port)
        elif args.cmd == "verify":
            from .workbench import recount as verify

            print(json.dumps(verify(json.loads(args.file.read_text())), sort_keys=True))
    except (ValueError, TypeError, OSError, KeyError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
