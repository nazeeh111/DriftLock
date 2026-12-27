"""Command-line entry points. All simulation commands work offline."""

import argparse
import json
from pathlib import Path

from . import __version__
from .policy import POLICIES
from .replay import replay, verify, write_json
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
        elif args.cmd == "verify":
            print(json.dumps(verify(json.loads(args.file.read_text())), sort_keys=True))
    except (ValueError, TypeError, OSError, KeyError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
