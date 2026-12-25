"""One run: proofs, gates, report.md."""
import json
import os
import time
import traceback

import numpy as np

import magicproj as m

from . import HERE, controls, gates_files, gates_show
from .devices import Audio
from .magic import SHOW, Rig, crashes, magic_pid
from .proofs import PROOFS

MAGIC_GATES = gates_show.GATES
OTHER_GATES = dict(sorted({**gates_files.GATES, 11: controls.gate11}.items()))
PEOPLE = {12: "Delay sound to light: needs a phone slow motion video by the operator",
          13: "New operator runs a set, VJ judgement: needs people"}
TITLES = {n: f.__doc__.split(". ")[0].split(": injected")[0].rstrip(".")
          for n, f in {**MAGIC_GATES, **OTHER_GATES}.items()}


def attempt(function, *args):
    try:
        return function(*args)
    except Exception as e:          # noqa: BLE001  one gate that breaks must not hide the others
        traceback.print_exc()
        return "NOT PROVEN", {"error": "%s: %s" % (type(e).__name__, e)}


class Report:
    """report.md, written again after each result."""

    def __init__(self, folder, mode):
        self.folder, self.mode, self.started = folder, mode, time.time()
        self.proofs, self.gates = [], []

    def write(self):
        plain = lambda v: json.dumps(v, default=lambda x: x.item() if isinstance(x, np.generic) else str(x))
        crashed = crashes(self.started)
        missing = json.loads((HERE.parent / "missing.json").read_text())
        lines = [f"# Verification {self.folder.name}", "", f"Mode: {self.mode}", "",
                 "Tested: the frozen copy in `frozen/`", "",
                 f"Referenced files that do not exist: {', '.join(missing) or 'none'}", "",
                 f"Magic crashes during this run: {len(crashed)} {', '.join(crashed)}", "", "## Instruments", ""]
        lines += [f"- {status} `{name}`: {plain(numbers)}" for name, status, numbers in self.proofs]
        lines += ["", "## Gates", "", "| # | Gate | Result | Missed target |", "|---|---|---|---|"]
        lines += [f"| {n} | {title} | {status} | {'; '.join(numbers.get('missed', []))} |"
                  for n, title, status, numbers in self.gates]
        lines += [""] + [f"### Gate {n}: {status}\n\n```json\n{plain(numbers)}\n```\n"
                         for n, _, status, numbers in self.gates]
        (self.folder / "report.md").write_text("\n".join(lines))


def main(args, folder):
    wanted = {int(n) for n in args.gates.split(",")} if args.gates else set(range(1, 15))
    audio = Audio(args.music)
    report = Report(folder, "offline (Magic not touched)" if args.offline else "Magic")
    rig, heard, last = None, False, report.started

    def add(n, result):
        nonlocal last
        status, numbers = result
        numbers = dict(numbers)
        numbers.setdefault("load_average_1min", round(os.getloadavg()[0], 1))
        if not args.offline and (found := crashes(last)):
            numbers["magic_crashes"] = found
        if rig:
            numbers["magic_opens_so_far"] = rig.opens
        last = time.time()
        report.gates.append((n, TITLES.get(n, PEOPLE.get(n)), status, numbers))
        print(f"gate {n:2d}  {status:10s} {TITLES.get(n, PEOPLE.get(n))}", flush=True)
        report.write()

    for proof in PROOFS:
        status, numbers = attempt(proof, folder, audio)
        report.proofs.append((proof.__name__, status, numbers))
        print(f"{status:10s} {proof.__name__}  {numbers}", flush=True)
        report.write()

    if args.offline:
        for n in sorted(wanted & set(MAGIC_GATES)):
            add(n, ("NOT PROVEN", {"reason": "offline run, Magic was not used"}))
    else:
        rig = Rig(folder, audio)
        ctx = {"looks": [s.get("name") for s in m.scenes(m.read(str(SHOW)))][2:]}
        for n, gate in MAGIC_GATES.items():
            if n != 1 and n not in wanted:
                continue
            if n != 1 and not heard:
                add(n, ("NOT PROVEN", {"reason": "gate 1 did not pass"}))
                continue
            if n != 1 and (rig.syphon is None or rig.pid != magic_pid() or "error" in report.gates[-1][3]):
                attempt(lambda: (rig.open(), ("", {}))[1])     # start from the show again
            add(n, attempt(gate, rig, ctx))
            heard = heard or report.gates[-1][2] == "PASS"
    for n, gate in OTHER_GATES.items():
        if n not in wanted:
            continue
        status, numbers = attempt(gate, folder, audio)
        if n == 11 and heard:
            ok, magic = attempt(controls.gate11_magic, rig)
            numbers["magic_master_and_black"] = magic
            status = "FAIL" if ok is False else "NOT PROVEN" if ok is not True and status == "PASS" else status
        if not heard:                    # the rule of verification.md: without gate 1 nothing counts
            numbers = dict(numbers, without_magic=status)
            status = "NOT PROVEN"
        add(n, (status, numbers))
    for n, why in PEOPLE.items():
        if n in wanted:
            add(n, ("NOT PROVEN", {"reason": why}))
    if heard:
        rig.open()                                      # leave the show open and hearing
    print("report:", folder / "report.md")
    bad = [s for _, s, _ in report.proofs if s != "PASS"]
    bad += [n for n, _, status, numbers in report.gates if "FAIL" in (status, numbers.get("without_magic"))]
    return 1 if bad else 0
