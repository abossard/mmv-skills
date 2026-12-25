"""The gates that need Magic: 1 to 8."""
import json
import shutil
import subprocess
import threading
import time

import numpy as np
from scipy.signal import resample_poly

import build
import director

from . import HERE, PYTHON
from .devices import Playback, Receiver, watch
from .iris import flashes
from .magic import (NO_SAFETY, SHOW, SIZE, dialogs, dismiss, looks, sheet, test_look, test_project)
from .measures import (CUT_LATE, JUMP, LEVEL_R, LIGHT_LATE, MIN_FPS, REACT_MARGIN, REACT_R, far_pairs, follow_score,
                       hold, jump_limit, jumps, light_delay, locate_waveform, picture_ok, smoothstep, soft_pairs,
                       verdict)
from .songs import duration, excerpt, kick_drop, samples, songs

CUT_PAIRS = 3           # gate 5: pairs that must show a forced cut
MOST_PAIRS = 8          # gate 5: pairs tried at most


def gate1(rig, ctx):
    """Magic hears the music."""
    def measure(seconds, label):
        take = rig.watch(seconds)
        grid, sound = rig.sound(take, 20)
        t, level = rig.rx.series("/vj/level", take.start)
        level = hold(t, level, grid) if len(t) else np.zeros(len(grid))
        np.savetxt(rig.folder / f"gate01_level_{label}.csv", np.c_[grid - grid[0], sound["level"], level],
                   delimiter=",", header="seconds,blackhole_rms,vj_level")
        return {"r": round(follow_score(sound["level"], level, 20), 3), "max_level": round(float(level.max()), 4),
                "blackhole_rms": round(float(sound["level"].mean()), 4), "messages": len(t)}

    shutil.copy(SHOW, rig.folder / "NoRestart.magic")
    rig.open(rig.folder / "NoRestart.magic", restart=False)
    control = measure(10, "without_restart")
    ctx["deaf_without_restart"] = control["max_level"] <= build.MIN_LEVEL
    rig.open()
    rig.show(3)
    real = measure(20, "with_restart")
    if real["blackhole_rms"] < 0.001:
        return "NOT PROVEN", {"reason": "BlackHole is silent: play music", **real}
    return verdict(real["r"] >= LEVEL_R and real["max_level"] > build.MIN_LEVEL, control["r"] < LEVEL_R,
                   with_restart=real, without_restart=control)


def look_means(rig, ctx):
    """One still look after the other -> per look: mean frame. ctx gets the picture verdict and motion of each."""
    if "means" not in ctx:
        means, ctx["pictures"], ctx["motion"] = [], [], []
        for n, name in enumerate(ctx["looks"]):
            rig.show(1.5, deckA=n, deckB=n, xfade=0)
            take = rig.watch(2, keep=True)
            ok, lit, spread = picture_ok(take.big)
            means.append(take.small.mean(0))
            ctx["motion"].append(float(np.percentile(jumps(take.small), 99)))
            ctx["pictures"].append({"look": name, "ok": ok, "lit": lit, "spread": spread, "dialogs": dialogs()})
        ctx["means"] = means
        sheet(rig.folder / "gate02_looks.png", means)
    return ctx["means"]


def open_negative(rig, name, look_name):
    """Open a project whose look 1 is broken in a known way. -> error text of the open, or None."""
    try:
        rig.open(test_project(rig.folder, name, [looks()[0], test_look(rig.folder, look_name)]))
    except RuntimeError as e:
        dismiss()
        return str(e)
    return None


def gate2(rig, ctx):
    """Every look renders."""
    means = look_means(rig, ctx)
    bad = [p for p in ctx["pictures"] if not p["ok"] or p["dialogs"]]
    same = [(ctx["looks"][i], ctx["looks"][j]) for i in range(len(means)) for j in range(i + 1, len(means))
            if np.abs(means[i] - means[j]).mean() < 0.001]
    error = open_negative(rig, "Broken", "G_broken")
    if error is None:
        rig.show(2, deckA=1, deckB=1)
        take = rig.watch(2, keep=True)
        error = "" if picture_ok(take.big)[0] and not dialogs() else "broken look is black or raised a dialog"
        dismiss()
    return verdict(not bad and not same, bool(error), looks=len(means), failed=bad, identical_pictures=same,
                   control=error, reopen_error=rig.restore())


def gate3(rig, ctx):
    """Every look reacts to the sound."""
    if not ctx.get("deaf_without_restart"):
        return "NOT PROVEN", {"reason": "no zero-audio state: Magic had a level without the restart (gate 1)"}

    def scores(label):
        out = []
        for n in range(len(ctx["looks"])):
            rig.show(1.5, deckA=n, deckB=n, xfade=0)
            out.append(rig.reaction(rig.watch(12)))
        (rig.folder / f"gate03_{label}.json").write_text(json.dumps(dict(zip(ctx["looks"], out))))
        return out

    live = scores("live")
    rig.open(rig.folder / "NoRestart.magic", restart=False)
    zero = scores("no_audio")
    rows = [{"look": name, "r": round(r, 3), "chance": round(c, 3), "r_no_audio": round(z[0], 3),
             "ok": r >= REACT_R and r - z[0] >= REACT_MARGIN} for name, (r, c), z in zip(ctx["looks"], live, zero)]
    return verdict(all(x["ok"] for x in rows), float(np.median([z[0] for z in zero])) < REACT_R, looks=rows,
                   reopen_error=rig.restore())


def fps_stats(rig, take):
    """(lowest 1 s median of /vj/fps during the take, frames per second seen on Syphon)."""
    t, fps = rig.rx.series("/vj/fps")             # sent only when it changes: hold the last value
    if not len(t):
        return None, take.fps
    held = hold(t, fps, np.arange(take.t0, take.t1, 0.05))
    return round(min(float(np.median(held[i:i + 20])) for i in range(0, max(1, len(held) - 19), 20)), 1), take.fps


def gate4(rig, ctx):
    """Frame rate at 1920x1080."""
    a, b = far_pairs(look_means(rig, ctx), 1)[0]
    rows = []
    rig.driver.freeze, rig.driver.values["bpm"] = False, 124
    for n, name in enumerate(ctx["looks"]):
        rig.show(2, deckA=n, deckB=n, xfade=0)
        rows.append((name, *fps_stats(rig, rig.watch(4))))
    for mode, style in enumerate(("dissolve", "wipe", "cut")):
        rig.show(2, deckA=a, deckB=a, xfade=0, mode=mode)
        ramp = lambda t: rig.driver.values.update(deckB=b, xfade=smoothstep(t / 4))
        rows.append((style, *fps_stats(rig, rig.watch(5, ramp))))
    size = rig.syphon.size
    error = open_negative(rig, "Heavy", "G_heavy")
    rig.show(5, deckA=1, deckB=1)
    heavy, seen = fps_stats(rig, rig.watch(4))
    reopen = rig.restore()
    table = [{"what": w, "fps": f, "syphon_fps": round(s, 1)} for w, f, s in rows]
    if any(f is None for _, f, _ in rows):
        return "NOT PROVEN", {"reason": "no /vj/fps from Magic", "rows": table}
    missed = [f"{w}: {f} frames per second, target {MIN_FPS}" for w, f, _ in rows if f < MIN_FPS]
    missed += [f"size {size}, target {SIZE}"] if size != SIZE else []
    return verdict(not missed, heavy is not None and heavy < MIN_FPS, missed=missed, size=size, rows=table, heavy_look_fps=heavy, heavy_look_syphon_fps=round(seen, 1), heavy_error=error,
                   reopen_error=reopen)


def transition(rig, a, b, mode, seconds):
    """What the director does: the hidden deck gets its look as the ramp starts."""
    rig.show(2.5, deckA=a, deckB=b if mode == 2 else a, xfade=0, mode=mode)

    def ramp(t):
        if t >= 1:
            rig.driver.values.update(deckB=b, xfade=1.0 if mode == 2 else smoothstep((t - 1) / seconds))
    return rig.watch(seconds + 2.5, ramp)


def baseline(rig, n):
    rig.show(1.5, deckA=n, deckB=n, xfade=0, mode=0)
    return rig.watch(3).small


def gate5(rig, ctx):
    """Soft changes: no jump at any transition."""
    rows, control = [], []
    for a, b in soft_pairs(look_means(rig, ctx), ctx["motion"])[:MOST_PAIRS]:
        pair = {"from": ctx["looks"][a], "to": ctx["looks"][b]}
        limit = jump_limit(baseline(rig, a), baseline(rig, b))
        cut = float(jumps(transition(rig, a, b, 2, 1.0).small).max())
        control.append(dict(pair, forced_cut_jump=round(cut, 4), limit=round(limit, 4), detected=cut > limit))
        for mode, seconds, style in ((0, 2.0, "dissolve"), (1, 4.0, "wipe")):
            take = transition(rig, a, b, mode, seconds)
            worst = float(jumps(take.small).max())
            rows.append(dict(pair, style=style, max_jump=round(worst, 4), limit=round(limit, 4),
                             longest_frame_gap_s=round(float(np.diff(take.t).max()), 3), ok=worst <= limit))
        if sum(c["detected"] for c in control) == CUT_PAIRS:
            break
    blind = [f"{c['from']} -> {c['to']}" for c in control if not c["detected"]]
    return verdict(all(r["ok"] for r in rows), sum(c["detected"] for c in control) == CUT_PAIRS, transitions=rows,
                   control=control, pairs_that_cannot_detect_a_cut=blind)


def director_drop(rig, chosen, a, b, case):
    """Run director.step and director.outputs on a 120 BPM clock with one injected drop. Downbeat: beat 8."""
    show = director.Show(started=True, decks=(a, a), chapter=5,        # Overload: full energy, so dim stays put
                         palette=director.palette_of(director.CHAPTERS[5], 0), armed=case == "armed")
    event_beat = 8.0 if case == "cue" else 6.5
    state = {"show": show, "dropped": False, "alive": 0, "refresh": 0.0, "downbeat": None}

    def each(t):
        beat = 2 * t
        event = "drop" if beat >= event_beat and not state["dropped"] else None
        state["dropped"] = state["dropped"] or bool(event)
        heard = director.Heard(t, beat, 120.0, "groove", event, cued=bool(event) and case == "cue")
        state["show"] = director.step(state["show"], heard, (), chosen, 1 / 60)
        if state["downbeat"] is None and beat >= 8:
            state["downbeat"] = time.monotonic()
        if t >= state["refresh"]:
            rig.driver.sent, state["refresh"], state["alive"] = {}, t + 1, state["alive"] + 1
        values = director.outputs(state["show"], director.replace(heard, beat=beat + 0.03 * 2), director.DEFAULTS)
        rig.driver.send(dict(values, alive=state["alive"], words=0))

    rig.show(2, deckA=a, deckB=a, xfade=0)
    rig.driver.on = False
    take = watch(rig.syphon, 6, each)
    rig.driver.on = True
    return take, state["downbeat"]


def directed(rig, song_part, memory, seconds):
    """The real director.run between BlackHole and Magic while `song_part` plays -> (take, its tap, time at which
    the part started in BlackHole, waveform match)."""
    tap = Receiver(17901, forward=rig.driver.port)
    saved = {k: getattr(director, k) for k in ("OSC_OUT", "OSC_IN", "DATA")}
    director.OSC_OUT, director.DATA = ("127.0.0.1", tap.port), memory
    director.OSC_IN = ("127.0.0.1", tap.port + 1)
    rig.driver.on = False
    thread = threading.Thread(target=director.run, args=(seconds + 6, False), kwargs={"library": memory}, daemon=True)
    try:
        with Playback(rig.audio) as playback:
            thread.start()
            for _ in range(180):                                # until its library is loaded and it sends
                if tap.messages:
                    break
                time.sleep(0.5)
            watch(rig.syphon, 3)
            t0 = time.monotonic()
            playback.start(song_part)
            take = watch(rig.syphon, seconds)
    finally:
        if thread.is_alive():
            thread.join(120)
        tap.close()
        rig.driver.on = True
        for k, v in saved.items():
            setattr(director, k, v)
    heard = resample_poly(rig.audio.slice(t0 - 0.5, take.t1), director.SR, rig.audio.rate)
    part = resample_poly(samples(song_part, 44100)[:20 * 44100], director.SR, 44100)
    at, match = locate_waveform(heard, part, director.SR)
    return take, tap, t0 - 0.5 + at, match


def drop_from_files(rig, folder):
    """Cue drop on a real song with the real director; the true drop comes from the kick stem."""
    for song in songs(rig.audio.music, stems=True)[:40]:
        drop = kick_drop(song)
        if drop is None or drop < 50 or drop + 20 > duration(song):
            continue
        memory = folder / "gate06_memory"
        shutil.rmtree(memory, ignore_errors=True)
        _, entry = director.learn_song(director.decode(song), folder=memory)
        cue = entry["cue"]
        cued = [cue["first"] + beat * 60 / cue["bpm"] for beat in director.cue_drops(cue)]
        near = min(cued, key=lambda t: abs(t - drop), default=None)
        numbers = {"song": song.name, "drop_by_kick_stem_s": round(drop, 2),
                   "drop_in_cue_s": None if near is None else round(near, 2)}
        if near is not None and abs(near - drop) < 2:
            break
    else:
        return "NOT PROVEN", {"reason": "no song in the first 40 has a kick drop that the director's cue also marks"}
    empty = folder / "gate06_empty"
    shutil.rmtree(empty, ignore_errors=True)
    empty.mkdir()
    part = excerpt(folder, song, int(drop) - 40, 52)
    for case, library in (("cue", memory), ("not armed", empty)):
        take, tap, started, match = directed(rig, part, library, 54)
        truth = started + drop - (int(drop) - 40)
        step, times = jumps(take.small), take.t[1:]
        away = (np.abs(times - truth) > 3) & (times > truth - 20) & (times < truth + 8)
        limit = max(JUMP, 2 * float(np.percentile(step[away], 99)))
        cuts = [t for t in tap.cuts() if abs(t - truth) < 2]
        seen = [float(t - truth) for t, d in zip(times, step) if cuts and abs(t - cuts[0]) < 0.2 and d > limit]
        numbers[case] = {"director_cut_at_s": None if not cuts else round(cuts[0] - truth, 3),
                         "picture_changed_at_s": None if not seen else round(seen[0], 3),
                         "limit": round(limit, 4), "waveform_match": round(match, 3)}
    delay = numbers["cue"]["picture_changed_at_s"]
    missed = late("cue", delay, -CUT_LATE)
    return verdict(not missed, numbers["not armed"]["director_cut_at_s"] is None, missed=missed, **numbers)


def late(case, delay, earliest):
    """-> the missed target of a cut `delay` seconds after the downbeat, or []."""
    if delay is None:
        return [f"{case}: no cut in the picture"]
    return [] if earliest <= delay <= CUT_LATE else [f"{case}: cut at {delay} s, target {earliest} to {CUT_LATE} s"]


def gate6(rig, ctx):
    """A cue or armed drop cuts on the downbeat."""
    if rig.audio.music:
        return drop_from_files(rig, rig.folder)
    a, b = far_pairs(look_means(rig, ctx), 1)[0]
    chosen = {i: looks()[i] for i in (a, b)}
    limit = jump_limit(baseline(rig, a), baseline(rig, b))
    rows = {}
    for case in ("cue", "armed", "not armed"):
        take, downbeat = director_drop(rig, chosen, a, b, case)
        near = (take.t[1:] > downbeat - 0.4) & (take.t[1:] < downbeat + 0.6)
        step = jumps(take.small)
        hits = take.t[1:][near & (step > limit)]
        rows[case] = {"delay_s": round(float(hits[0] - downbeat), 3) if len(hits) else None,
                      "max_jump": round(float(step[near].max()), 4), "limit": round(limit, 4)}
        sheet(rig.folder / f"gate06_{case.replace(' ', '_')}.png",
              take.small[(take.t > downbeat - 0.1) & (take.t < downbeat + 0.2)])
    missed = [m for c in ("cue", "armed") for m in late(c, rows[c]["delay_s"], -0.03)]
    return verdict(not missed, rows["not armed"]["delay_s"] is None, missed=missed, looks=[ctx["looks"][a], ctx["looks"][b]], **rows,
                   note="drop events injected into the director logic; live drop detection is not covered")


def abuse(rig, a, b):
    """All operator controls at maximum, then the fastest switching they allow."""
    def each(t):
        v = rig.driver.values
        v.update(dim=1, paramA=1, paramB=1, words=1, tension=1, drop=1)
        if t < 5:                                            # look a held
            v.update(deckA=a, deckB=a, xfade=0, black=0)
        elif t < 10:                                         # hard cuts, 8 per second
            v.update(deckA=a, deckB=b, mode=2, xfade=int(t * 8) % 2, black=0)
        else:                                                # blackout, 12 per second
            v.update(deckA=a, deckB=a, xfade=0, black=int(t * 12) % 2)
    rig.show(2, deckA=a, deckB=a, xfade=0, black=0)
    return rig.watch(15, each, keep=True)


def gate7(rig, ctx):
    """Flash safety."""
    strobe = [test_look(rig.folder, "G_strobe"), test_look(rig.folder, "G_black")]
    plain = rig.folder / "nosafety"
    plain.mkdir(exist_ok=True)
    (plain / "S_Safety.fs").write_text(NO_SAFETY)
    for other in (HERE / "shaders").glob("[SW]_*.fs*"):     # the other shaders of the show chain
        if other.stem != "S_Safety":
            shutil.copy(other, plain)
    rows = {}
    words = subprocess.Popen([PYTHON, HERE / "words.py", "--play", "STROBE", "FLASH"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    try:
        for label, path, pair in (
                ("strobe_look", test_project(rig.folder, "Strobe", strobe), (0, 1)),
                ("show", SHOW, far_pairs(look_means(rig, ctx), 1)[0]),
                ("control_without_S_Safety", test_project(rig.folder, "Unsafe", strobe, SHADERS=str(plain)), (0, 1))):
            rig.open(path)
            take = abuse(rig, *pair)
            rows[label] = dict(flashes(rig.folder, f"gate07_{label}", take.t, take.big),
                               frames_per_s=round(take.fps, 1))
    finally:
        words.kill()
    reopen = rig.restore()
    if reopen:
        rows["reopen_error"] = reopen
    real = [rows["strobe_look"], rows["show"]]
    if any(r["frames_per_s"] < 50 for r in real):
        return "NOT PROVEN", {"reason": "Syphon frames were dropped, flashes can be missed", **rows}
    return verdict(all(r["flash_fail_frames"] == 0 for r in real),
                   rows["control_without_S_Safety"]["flash_fail_frames"] > 0, **rows)


def gate8(rig, ctx):
    """The director stops: the look holds, sound reaction goes on, nothing cuts."""
    a, b = far_pairs(look_means(rig, ctx), 1)[0]
    still = jump_limit(baseline(rig, a), baseline(rig, b))           # the two looks held, the music playing
    rig.show(2, deckA=a, deckB=a, xfade=0)
    rig.driver.on = False
    log_path = rig.folder / "gate08_director.log"
    with open(log_path, "w") as log:
        process = subprocess.Popen([PYTHON, "-u", HERE / "director.py", "run", "--no-network"], stdout=log, stderr=log)
        try:
            for _ in range(180):                                # until its library is loaded
                if "known songs" in log_path.read_text() or process.poll() is not None:
                    break
                time.sleep(0.5)
            running = watch(rig.syphon, 20)
        finally:
            alive = process.poll() is None
            process.kill()
            process.wait()
    after = watch(rig.syphon, 15, keep=True)
    limit = max(still, jump_limit(running.after(running.t0 + 8)))
    worst = float(jumps(after.small).max())
    r = rig.reaction(after)
    rig.driver.on = True

    rig.show(2, deckA=a, deckB=b, xfade=0.5)          # stopped in the middle of a transition
    rig.driver.on = False
    mid_worst = float(jumps(watch(rig.syphon, 8).small).max())
    rig.driver.on = True

    control = transition(rig, a, b, 2, 1.0)
    detected = float(jumps(control.small).max()) > jump_limit(control.after(control.t0, control.t0 + 0.9))
    if not alive:
        return "NOT PROVEN", {"reason": "director.py ended by itself, see gate08_director.log"}
    return verdict(worst <= limit and mid_worst <= still and picture_ok(after.big)[0] and r[0] >= REACT_R,
                   detected, max_jump_after_stop=round(worst, 4), limit=round(limit, 4), reaction_after_stop=round(r[0], 3),
                   max_jump_stopped_mid_transition=round(mid_worst, 4), mid_limit=round(still, 4))


def gate12(rig, ctx):
    """Light follows a hit in the sound."""
    look = [test_look(rig.folder, "G_hit"), test_look(rig.folder, "G_black")]
    delays, rows = {}, {}
    for label, rise, count in (("show", build.HIT_RISE, 120), ("control_slow_light", 0.3, 30)):
        rig.open(test_project(rig.folder, label, look, HIT_RISE=rise))
        rig.show(2, deckA=0, deckB=0, xfade=0)
        take, hits = rig.audio.hits(rig.watch, count)
        light = take.small.mean((1, 2, 3))
        np.savez(rig.folder / f"gate12_{label}.npz", times=take.t, light=light, hits=hits)
        delays[label] = light_delay(take.t, light, hits)
        rows[label] = {"delay_s": delays[label], "hits": count, "frames_per_s": round(take.fps, 1)}
    rows["reopen_error"] = rig.restore()
    slow = delays["control_slow_light"]
    return light_verdict(delays["show"], slow is not None and slow[0] > LIGHT_LATE, **rows)


def light_verdict(delay, caught, **rows):
    """No result while the target is inside the error of the measure."""
    if delay is not None and delay[0] <= LIGHT_LATE < delay[2]:
        return "NOT PROVEN", dict(rows, reason=f"the delay is {delay[0]} to {delay[2]} s: target {LIGHT_LATE} s is inside")
    missed = ["no light after the hits"] if delay is None else \
        [f"light {delay[1]} s after the hit, target {LIGHT_LATE} s"] if delay[1] > LIGHT_LATE else []
    return verdict(not missed, caught, missed=missed, **rows)


GATES = {1: gate1, 2: gate2, 3: gate3, 4: gate4, 5: gate5, 6: gate6, 7: gate7, 8: gate8, 12: gate12}
