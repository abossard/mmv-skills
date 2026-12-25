#!/usr/bin/env python3
"""Acceptance test of the VJ show. The specification is docs/verification.md, the manual docs/verify-harness.md.

    python3 vj-show/verify.py                run the gates in the RUNNING Magic (it replaces the open project)
    python3 vj-show/verify.py --gates 2,5    gate 1 and these gates only
    python3 vj-show/verify.py --offline      prove the instruments and run what needs no Magic
    python3 vj-show/verify.py --build-iris   build EA IRIS (flash analysis) into .work/verify/

A run tests a frozen copy of the show (verification/snapshot.py). Evidence and report.md go to
vj-show/out/verify/<time>/.
"""
import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("VJ_REPO", HERE.parent))
PYTHON = REPO / ".venv" / "bin" / "python"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--build-iris", action="store_true")
    ap.add_argument("--gates", help="numbers, comma separated; gate 1 always runs")
    ap.add_argument("--music", help="folder of songs with .vdjstems next to them (read only): gates 6, 9 and 14 use "
                                    "them; gates 6 and 9 play them, holding .work/playback.lock")
    args = ap.parse_args()
    if Path(sys.prefix) != REPO / ".venv":
        os.execv(PYTHON, [str(PYTHON), *sys.argv])
    if args.build_iris:
        from verification import iris
        return iris.build_iris()
    if "VJ_RUN" not in os.environ:                  # freeze the show, then run the harness of the copy
        from verification import snapshot
        folder = HERE / "out" / "verify" / time.strftime("%Y%m%d-%H%M%S")
        tree = snapshot.freeze(REPO, folder / "frozen")
        os.environ.update(VJ_REPO=str(REPO), VJ_RUN=str(folder))
        os.execv(PYTHON, [str(PYTHON), str(tree / "verify.py"), *sys.argv[1:]])
    from verification import run
    return run.main(args, Path(os.environ["VJ_RUN"]))


if __name__ == "__main__":
    sys.exit(main())
