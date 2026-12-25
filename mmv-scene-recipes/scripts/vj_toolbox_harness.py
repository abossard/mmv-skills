#!/usr/bin/env python3
"""Dev harness for the VJ toolbox: build + static gate. Live tests are not automated yet.

    python3 vj_toolbox_harness.py static [--stage N] [--out PATH] [--with liquid,xray]
                                         build, project checks, expression lint, shader lint + glslang link, sim
    python3 vj_toolbox_harness.py live TEST --yes     refuses: the plan's live tests (section 8) are not automated yet
    python3 vj_toolbox_harness.py report              refuses: nothing to report before a live run

The static gate never talks to Magic. Output: $VJ_WORK (default ./vj-work)/vj_toolbox.magic unless --out is given,
plus <name>.frag per shader (the GLSL that glslangValidator links).
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("VJ_WORK", os.path.join(os.getcwd(), "vj-work"))
SKILLS = os.environ.get("MMV_SKILLS", os.path.abspath(os.path.join(HERE, "..", "..")))
sys.path.insert(0, os.path.join(SKILLS, "mmv-core", "scripts"))
sys.path.insert(0, HERE)
import magicproj as m  # noqa: E402
import vj_toolbox_example as vj  # noqa: E402
from liquid_harness import glsl_wrap  # noqa: E402

PROBE_PORT = 9320
# Every Global name of the plan's section 2 (2.1 read from X-Ray, 2.2 controls, 2.3 derived).
PLAN_GLOBALS = """Kick Snare Hat KickPulse SnarePulse HatPulse Bpm Phase Lock BeatInBar BeatPulse BarPulse DownSlot State
StateBars BarsSinceDrop Tension DropPulse DropFlash LiftPulse LiftFlash SubFast SubBar Bass Energy EnergySlow Volume Dt
Time VisualLead Latency Gain
Master FlashCap StrobeRate StrobeKill StrobeWhite StrobePair StrobeRoll StrobeSlice FlashHit BlackT PreDropArm Safe
AutoLook DeckAReq DeckBReq Xfade XfadeBeats XfadeGo QuantBar BarOffset WallReq FxDroste FxShock FxEdge FxTone FxBloom
FxLed FxAutoDroste FxAutoShock FxAutoEdge FxAutoTone FxAutoBloom FxAutoLed FxAutoFlash FxMute1 FxMute2 FxMute3 FxMute4
FxMute5 FxMute6 KaleidoHit InvertHit FreezeHold StutterRate Density FlySpeed HueA HueB Genre WallParam VideoSpeed
TextSize DrosteArms EdgeThresh ToneBias BloomBlur LedPitch
PhaseLag BarPulseT BarEnv BeatCount HistHead StrobeLead FlashDiv FlashPh FlashPhLag BeatEdge FlashWant FlashHitLag
FlashHitEdge FlashReq LastFlashT FlashLen FlashEnv FlashLevel LastFlashTLag FlashSide SideMix PairLevel RollOn RollRate
RollArea SliceIdx BlackFade PreDropBlack DeckAQ DeckBQ WallQ AutoSlot LiveDeck DeckA DeckB XfadeAuto XfadeRun XfadeEff
DeckAPower DeckBPower WallAge FxDrosteDrive FxShockDrive FxEdgeDrive FxToneDrive FxBloomDrive FxLedDrive ToneMode
PalAR PalAG PalAB PalBR PalBG PalBB FlyPos ConveyorPos Burst Drain DrostePos StutterStep Fps""".split()
MASTER_PINS = ["Solid Color", "Solid Color", "ColorRGB", "ColorRGB", "Iterator", "StrobeBands|Solid Color", "ColorHSB"]
PERSISTENT = {"TimeWall": {"hist"}, "FFTCanyon": {"spec"}}


class Gate:
    def __init__(self):
        self.ok = True

    def line(self, good, msg):
        print("  %s %s" % ("ok  " if good else "FAIL", msg))
        self.ok &= bool(good)


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def last_line(r):
    lines = (r.stdout.strip() or r.stderr.strip()).splitlines()
    return lines[-1] if lines else "(no output)"


# ---- checks -----------------------------------------------------------------------------------------------------

def project_checks(gate, root, proj):
    problems = m.check(root, os.path.dirname(proj))
    errors = [msg for lvl, msg in problems if lvl == "error"]
    warns = [msg for lvl, msg in problems if lvl == "warn"]
    for msg in errors + warns:
        print("    %s" % msg)
    gate.line(not errors, "magicproj.check: %d errors, %d warnings" % (len(errors), len(warns)))
    files = [w for w in warns if "file not found" in w or "isfFilename not found" in w]
    gate.line(not files, "every File/Folder/isfFilename path exists")
    stray = [w for w in warns if "are not in" in w]
    gate.line(not stray, "every module param name is declared by its module or ISF header")
    r = sh([sys.executable, os.path.join(SKILLS, "mmv-core", "scripts", "magicproj.py"), "check", proj])
    gate.line(r.returncode == 0, "magicproj.py check: %s" % last_line(r))
    r = sh([sys.executable, os.path.join(SKILLS, "mmv-core", "scripts", "mmv_verify.py"), proj])
    gate.line(r.returncode == 0, "mmv_verify.py (static): %s" % last_line(r))
    s = m.summary(root)
    names = [x["name"] for x in s["scenes"]]
    playlist = [next(x["name"] for x in s["scenes"] if x["id"] == e["id"]) for e in s["playlist"]]
    gate.line(names[0] == "Master", "scene 0 is Master (tabs: %s)" % ", ".join(names))
    gate.line(playlist == ["Master"], "playlist = %s" % playlist)
    if "Probe" in names:
        gate.line(names[-1] == "Probe", "Probe is the last scene")


def expression_lint(gate, root):
    """Balanced parentheses, known names (exact case), no Global defined twice."""
    gnames = [iv.get("name") for iv in m.global_ivs(root)]
    known = set(gnames) | m.EXPRTK_WORDS
    bad = []
    for iv in root.iter("InputValue"):
        for op in iv.iter("ValueOperator"):
            if op.get("type") != str(m.EXPRESSION):
                continue
            e = op.get("paramString") or ""
            depth, ok = 0, True
            for ch in e:
                depth += (ch == "(") - (ch == ")")
                ok &= depth >= 0
            if depth or not ok:
                bad.append("%s: unbalanced parentheses: %s" % (iv.get("name"), e))
            unknown = sorted(w for w in m.expression_identifiers(e) if w not in known)
            if unknown:
                bad.append("%s: unknown names %s" % (iv.get("name"), unknown))
    for b in bad[:20]:
        print("    " + b)
    dup = sorted({n for n in gnames if gnames.count(n) > 1})
    gate.line(not bad, "expression lint: %d expressions checked, %d problems" % (
        sum(1 for op in root.iter("ValueOperator") if op.get("type") == str(m.EXPRESSION)), len(bad)))
    gate.line(not dup, "no Global defined twice%s" % (": " + ", ".join(dup) if dup else ""))
    missing = [n for n in PLAN_GLOBALS if n not in gnames]
    gate.line(not missing, "all %d Globals of plan section 2 exist%s" % (len(PLAN_GLOBALS), ": missing " + ", ".join(missing) if missing else ""))


def stage_checks(gate, root, stage):
    if stage >= 2:
        master = m.find_scene(root, "Master")
        nodes = {n.get("id"): n for n in m.scene_nodes(master)}
        pins = [nodes[c.get("id")] for c in m.scene_nodes(master)[0].iter("Child")]
        got = [n.get("pluginName") for n in pins[:len(MASTER_PINS)]]
        good = len(got) == len(MASTER_PINS) and all(re.fullmatch(p, g) for p, g in zip(MASTER_PINS, got))
        gate.line(good, "Master root pins front to back: %s" % ", ".join(n.get("pluginName") for n in pins))
    if stage >= 5:
        post = m.find_scene(root, "Post")
        loose = [n.get("pluginName") for n in m.scene_nodes(post)[1:]
                 if n.get("pluginName") != "SceneInput" and n.get("bypassParamUsed") != "1"]
        gate.line(not loose, "every Post effect has a linked Bypass%s" % (": missing " + ", ".join(loose) if loose else ""))
    if stage >= 11:
        rows = [r for r in m.global_table(root) if re.match(r"^(Fx|Deck|Strobe|Black)", r["name"])]
        controls = dict(vj.CONTROLS)
        manual = [r["name"] for r in rows if r["name"] in controls and r["source"] == "manual"]
        for r in rows:
            if r["name"] in controls:
                print("    %-14s %-28s %s" % (r["name"], r["source"], m.format_mods(r["modifiers"])))
        gate.line(not manual, "every Fx/Deck/Strobe/Black control has a MIDI/OSC source%s"
                  % (": manual " + ", ".join(manual) if manual else ""))


def shader_checks(gate, root):
    """Every ISF node in the project: lint, param names, samplers <= 16, TARGET once, PERSISTENT flags, glslang link."""
    paths = {}
    for n in root.iter("Node"):
        if n.get("isfFilename"):
            paths.setdefault(os.path.splitext(os.path.basename(n.get("isfFilename")))[0], (n.get("isfFilename"), []))[1].append(n)
    lint = os.path.join(SKILLS, "mmv-shaders-isf-glsl", "scripts", "isf_lint.py")
    os.makedirs(OUT, exist_ok=True)
    for name, (fs, nodes) in sorted(paths.items()):
        with open(fs, encoding="utf-8") as fh:
            text = fh.read()
        r = sh([sys.executable, lint, "--params", fs])
        gate.line(r.returncode == 0, "%s isf_lint: %s" % (name, last_line(r)))
        declared = m.isf_params(text, module=True)
        used = sorted({iv.get("name") for nd in nodes for iv in m.params(nd)} - set(declared) - {"Speed", "Speed (M)"})
        gate.line(not used, "%s builder keys are declared params%s" % (name, ": unknown " + ", ".join(used) if used else ""))
        header = m.isf_header(text)[0]
        targets = [p.get("TARGET") for p in header.get("PASSES", []) if p.get("TARGET")]
        images = {i["NAME"] for i in header.get("INPUTS", []) if i["TYPE"] in ("image", "audio", "audioFFT")} | set(targets)
        sampled = images & set(re.findall(r"IMG_(?:NORM_PIXEL|PIXEL|SIZE|THIS_PIXEL|THIS_NORM_PIXEL)\s*\(\s*(\w+)", text))
        gate.line(len(sampled) <= 16, "%s samples %d buffers (max 16): %s" % (name, len(sampled), ", ".join(sorted(sampled)) or "-"))
        gate.line(len(targets) == len(set(targets)), "%s each pass TARGET once (%s)" % (name, ", ".join(targets) or "single pass"))
        need = PERSISTENT.get(name, set())
        have = {p.get("TARGET") for p in header.get("PASSES", []) if p.get("PERSISTENT")}
        if need:
            gate.line(need <= have, "%s PERSISTENT on %s" % (name, ", ".join(sorted(need))))
        src, pre, hdr = glsl_wrap(fs)
        frag = os.path.join(OUT, name + ".frag")
        with open(frag, "w") as fh:
            fh.write(src)
        r = sh(["glslangValidator", "-l", frag])
        errs = [l for l in r.stdout.splitlines() if "ERROR" in l]
        for l in errs[:8]:
            mt = re.search(r":(\d+):", l)
            print("    %s%s" % (l, " (fs line %d)" % (int(mt.group(1)) - pre + hdr) if mt else ""))
        gate.line(r.returncode == 0, "%s glslangValidator -l: %s" % (name, "ok" if r.returncode == 0 else "%d errors" % len(errs)))
    return sorted(paths)


def static(stage, out, with_):
    gate = Gate()
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    print("static gate, stage %d -> %s" % (stage, out))
    mm, root, log = vj.build(stage, probe=PROBE_PORT, with_=with_)
    for line in log:
        print("  note %s" % line)
    mm.write(out, root)
    project_checks(gate, root, out)
    expression_lint(gate, root)
    stage_checks(gate, root, stage)
    shaders = shader_checks(gate, root)
    if not shaders:
        print("  (no ISF shaders at this stage)")
    r = sh([sys.executable, os.path.join(HERE, "vj_toolbox_sim.py")])
    for l in r.stdout.splitlines():
        if l.startswith("FAIL"):
            print("    " + l)
    gate.line(r.returncode == 0, "vj_toolbox_sim.py: %s" % last_line(r))
    print("static gate: %s" % ("PASS" if gate.ok else "FAIL"))
    return gate.ok


# ---- live / report (not automated yet) ------------------------------------------------------------------------

LIVE_TESTS = ["6", "N1", "4", "1", "2", "3", "11", "N3", "N4", "N7", "10", "N5", "N8", "N2"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["static", "live", "report"])
    ap.add_argument("test", nargs="?", help="live test id from the plan's section 8: " + " ".join(LIVE_TESTS))
    ap.add_argument("--stage", type=int, default=vj.LAST_STAGE, choices=range(1, vj.LAST_STAGE + 1))
    ap.add_argument("--out", default=os.path.join(OUT, "vj_toolbox.magic"))
    ap.add_argument("--with", dest="with_", default="", help="optional slots for stage 12: liquid,xray")
    ap.add_argument("--yes", action="store_true", help="the person using Magic agreed that its project gets replaced")
    a = ap.parse_args()
    if a.cmd == "static":
        return 0 if static(a.stage, a.out, [k for k in a.with_.split(",") if k]) else 1
    if not a.yes:
        print("%s would replace the project open in Magic; ask first, then pass --yes" % a.cmd)
        return 2
    print("%s is not automated yet: nothing was loaded. Build the test project with the static gate and run "
          "mmv_verify.py --live --yes --restore by hand (plan section 8)." % a.cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
