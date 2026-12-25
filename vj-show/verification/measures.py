"""The measures of the gates: calculations on recorded sound and pictures, and the verdict."""
from difflib import SequenceMatcher

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

import vocals

W, H = 96, 54           # picture size of the measures
LEVEL_R = 0.6           # gate 1: correlation of /vj/level with BlackHole
REACT_R = 0.3           # gate 3: picture follows sound
REACT_MARGIN = 0.15     # gate 3: ... by this much more than with no audio
JUMP = 0.04             # mean frame difference that can be a cut (same as tools/measure_video.py)
MIN_FPS = 57
CUT_LATE = 0.1          # gate 6: seconds from the downbeat
LIGHT_LATE = 0.045      # gate 12: seconds from a hit in the sound to its light
LIT, FLAT = 0.002, 0.02
MIN_WORDS = 20          # gate 14: fewer shown words prove nothing about 98 %


def verdict(ok, caught, **numbers):
    status = "FAIL" if not ok else "PASS" if caught else "NOT PROVEN"
    return status, dict(numbers, negative_control_caught=bool(caught))


# ---- sound and picture -------------------------------------------------------------------------------------------

def hold(times, values, grid):
    """Irregular samples -> grid, each value held until the next."""
    i = np.searchsorted(times, grid, "right") - 1
    return np.asarray(values)[np.clip(i, 0, None)]


def smooth(x, n):
    pad = np.pad(x, (n // 2, n - 1 - n // 2), "edge")
    return np.convolve(pad, np.ones(n) / n, "valid")


def corr(a, b):
    """Pearson; 0 for a flat signal."""
    if len(a) < 10 or a.std() < 1e-4 or b.std() < 1e-4:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def best_corr(cause, effect, hz, lags, sign=False):
    """Highest correlation with the effect `lag` seconds after the cause."""
    out = []
    for k in range(int(lags[0] * hz), int(lags[1] * hz) + 1):
        a, b = (cause[:len(cause) - k], effect[k:]) if k >= 0 else (cause[-k:], effect[:k])
        r = corr(a, b)
        out.append(r if sign else abs(r))
    return max(out)


def follow_score(audio_level, magic_level, hz):
    return best_corr(smooth(audio_level, hz // 5), smooth(magic_level, hz // 5), hz, (-0.2, 0.6), sign=True)


def shrink(big):
    """(h, w, 3) uint8 -> (H, W, 3) float 0..1."""
    h, w = big.shape[0] // H, big.shape[1] // W
    return big[:H * h, :W * w].reshape(H, h, W, w, 3).mean((1, 3), np.float32) / 255


def picture_features(small):
    """(n, H, W, 3) in 0..1 -> per frame brightness, motion, lit share."""
    motion = np.r_[0, np.abs(np.diff(small, axis=0)).mean((1, 2, 3))]
    return {"brightness": small.mean((1, 2, 3)), "motion": motion, "lit": (small.max(3) > 0.1).mean((1, 2))}


def audio_features(x, rate, start, grid):
    """Samples that start at time `start` -> level, low band and onsets on the grid."""
    edges = ((np.r_[grid, 2 * grid[-1] - grid[-2]] - start) * rate).astype(int).clip(0, len(x))
    rms = lambda y: np.array([np.sqrt(np.mean(y[a:b] ** 2)) if b > a else 0.0 for a, b in zip(edges, edges[1:])])
    level = rms(x)
    return {"level": level, "low": rms(sosfilt(butter(4, 150, fs=rate, output="sos"), x)),
            "onset": np.maximum(0, np.diff(level, prepend=level[0]))}


def reaction(picture, sound, hz):
    """(score, chance): the best correlation of any picture feature with any sound feature, both without their
    1 s trend; chance = the 95th percentile of the same with the sound shifted by a random time."""
    fast = lambda f: {k: v - smooth(v, hz) for k, v in f.items()}
    p, a = fast(picture), fast(sound)
    score = lambda shift: max(best_corr(np.roll(x, shift), y, hz, (-0.1, 0.4)) for x in a.values() for y in p.values())
    n = len(next(iter(a.values())))
    shifts = np.random.default_rng(1).integers(hz, n - hz, 40)
    return score(0), float(np.percentile([score(int(s)) for s in shifts], 95))


def test_hits(rate, count, seed=1):
    """(samples, start of each hit in seconds): bursts of 150 Hz, which Magic hears as a kick, at irregular times."""
    starts = 0.5 + np.cumsum(np.random.default_rng(seed).uniform(0.6, 1.0, count))
    t = np.arange(int(0.06 * rate)) / rate
    burst = 0.8 * np.sin(2 * np.pi * 150 * t) * np.minimum(1, (t[-1] - t) / 0.02)
    x = np.zeros(int((starts[-1] + 1) * rate), np.float32)
    for start in (starts * rate).astype(int):
        x[start:start + len(burst)] += burst
    return x, (starts * rate).astype(int) / rate


def light_delay(times, light, hits):
    """(lowest, middle, highest) seconds from a hit to half of the rise of its light, or None without a rise. The mean
    over the hits: they come at irregular times, so the light of the music averages out. Lowest and highest: 90 % of
    the results for random selections of the hits."""
    after = np.arange(0, 0.5, 0.001)
    seen = np.array([hold(times, light, hit + after) for hit in hits])

    def delay(rows):
        mean = rows.mean(0)
        return float(after[np.argmax(mean >= (mean[0] + mean.max()) / 2)])
    if np.ptp(seen.mean(0)) <= JUMP:
        return None
    pick = np.random.default_rng(1).integers(0, len(seen), (300, len(seen)))
    lowest, highest = np.percentile([delay(seen[i]) for i in pick], [5, 95])
    return tuple(round(float(x), 3) for x in (lowest, delay(seen), highest))


def locate_waveform(learned, part, rate):
    """Where `part` sits in `learned` (both at `rate`) -> (seconds, correlation at that place).
    The same digital song captured twice matches to the sample, so this is the ground truth for the position."""
    full = fftconvolve(learned, part[::-1], "valid")
    i = int(np.argmax(full))
    a = learned[i:i + len(part)]
    return i / rate, float(np.dot(a, part) / (np.linalg.norm(a) * np.linalg.norm(part) + 1e-12))


def drop_in(x, rate):
    """Seconds of the first drop in a kick stem: the first kick after 12 s or more without it, when the kick then
    stays for 8 s. None if there is none."""
    half = x[:len(x) // (rate // 2) * (rate // 2)].reshape(-1, rate // 2)
    level = np.sqrt((half ** 2).mean(1))
    on = level > 0.25 * np.percentile(level, 90)
    for i in range(24, len(on) - 16):
        if on[i:i + 16].mean() > 0.9 and on[i - 24:i].mean() < 0.1:
            fine = x[(i - 1) * rate // 2:(i + 4) * rate // 2]         # the first kick can be later than window i
            fine = np.sqrt((fine[:len(fine) // 80 * 80].reshape(-1, 80) ** 2).mean(1))
            hits = np.flatnonzero(fine > 0.3 * np.percentile(level, 90))
            return (i - 1) / 2 + float(hits[0]) * 80 / rate if len(hits) else None
    return None


# ---- looks and transitions ---------------------------------------------------------------------------------------

def smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def jumps(small):
    return np.abs(np.diff(small, axis=0)).mean((1, 2, 3))


def jump_limit(*baselines):
    return max(JUMP, 2 * max(float(np.percentile(jumps(b), 99)) for b in baselines))


def picture_ok(frames):
    """uint8 frames -> (not black and not one flat colour, lit share, spread). Not on the small copies: thin lines
    fade out in them."""
    lit = float(np.median([(f.max(2) > 25).mean() for f in frames]))
    spread = float(np.median([f.mean(2).std() / 255 for f in frames]))
    return lit > LIT and spread > FLAT, round(lit, 4), round(spread, 4)


def far_pairs(means, count=3, score=None, used=()):
    """The pairs of looks with the highest score (default: that differ most), no look twice."""
    score = score or (lambda i, j: float(np.abs(means[i] - means[j]).mean()))
    ranked = sorted(((score(i, j), i, j) for i in range(len(means)) for j in range(i + 1, len(means))), reverse=True)
    used, out = set(used), []
    for _, i, j in ranked:
        if not {i, j} & used:
            out.append((i, j))
            used |= {i, j}
    return out[:count]


def soft_pairs(means, motion):
    """Pairs for gate 5: the 3 most different ones, then those whose cut stands out most from the motion of the two
    looks (motion = 99th percentile of the jumps of each still look)."""
    first = far_pairs(means)
    clear = lambda i, j: float(np.abs(means[i] - means[j]).mean()) / max(JUMP, 2 * motion[i], 2 * motion[j])
    return first + far_pairs(means, len(means), clear, used={n for pair in first for n in pair})


# ---- words -------------------------------------------------------------------------------------------------------

def word_score(shown, reference, offset):
    """shown [(seconds in the recording, text)] against timed lyrics [(seconds in the song, words)]; offset =
    position in the song where the recording starts. A word is right if it stands, in order, in the lyric lines
    from 15 s before to 4 s after the moment it shows. -> (words shown, share right, wrong words)."""
    total, wrong = 0, []
    for at, text in shown:
        words = vocals.plain(text)
        near = [w for t, line in reference if at + offset - 15 <= t <= at + offset + 4 for w in line]
        blocks = SequenceMatcher(None, words, near, autojunk=False).get_matching_blocks()
        right = {i for b in blocks for i in range(b.a, b.a + b.size)}
        total += len(words)
        wrong += [f"{at:.1f}s {w}" for i, w in enumerate(words) if i not in right]
    return total, round(1 - len(wrong) / total, 4) if total else None, wrong


def retime(reference, chunks):
    """Lyric lines at the times their words are sung in this file: another edit of a song shifts, cuts and repeats
    them. chunks = [[(second in the song, word)]] heard in the vocal stem -> (lines, share of the heard words that
    stand in the lyrics in a row of three or more)."""
    flat = [(n, w) for n, (_, words) in enumerate(reference) for w in words]
    lines, confirmed, total = set(), 0, 0
    for chunk in chunks:                                   # one by one, so that a repeated chorus finds its lines
        total += len(chunk)
        matcher = SequenceMatcher(None, [w for _, w in flat], [w for _, w in chunk], autojunk=False)
        for block in matcher.get_matching_blocks():
            if block.size >= 3:
                n = flat[block.a][0]
                shift = chunk[block.b][0] - reference[n][0]
                confirmed += block.size
                lines |= {(round(reference[k][0] + shift, 1), k)
                          for k in range(max(0, n - 3), min(len(reference), n + 4))}
    return [(t, reference[k][1]) for t, k in sorted(lines)], confirmed / max(1, total)
