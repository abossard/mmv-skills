#!/usr/bin/env python3
"""Measure the picture of a show video: change rate, black share, colour, link to loudness.

    measure_video.py [--sheet DIR] VIDEO...

Prints one JSON object per video. All levels are levels of the encoded
video, so a camera recording includes its exposure, the venue and the camera edits.
--sheet also writes contact sheets (one tile per 5 s) to DIR.
A silent video (a render) has null loudness numbers.
"""
import argparse
import json
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import find_peaks

W, H, SOUND_RATE = 96, 54, 22050
BLACK, LIT = 0.08, 0.2          # brightest channel below is black, above is lit (pure blue counts as light)
CUT, HARD = 0.04, 0.10          # mean frame difference: isolated spike, any large step


def frame_stats(rgb):
    """One frame (H,W,3 floats) -> scalar stats and a 12-bin hue histogram with colour sums."""
    luma = rgb @ (0.2126, 0.7152, 0.0722)
    high, low = rgb.max(-1), rgb.min(-1)
    chroma = high - low
    sat = chroma / np.maximum(high, 1e-6)
    lit = high > LIT
    colour = lit & (sat > 0.25)
    r, g, b = rgb[colour].T
    c, m = chroma[colour], high[colour]
    hue = np.where(m == r, (g - b) / c, np.where(m == g, 2 + (b - r) / c, 4 + (r - g) / c)) % 6
    bins = (hue * 2 + 0.5).astype(int) % 12
    count = np.bincount(bins, minlength=12)
    sums = np.stack([np.bincount(bins, rgb[colour][:, i], 12) for i in range(3)], -1)
    return (luma.mean(), (high < BLACK).mean(), lit.mean(),
            sat[lit].mean() if lit.any() else np.nan), count, sums


def hue_families(count):
    """Circular runs of hue bins that each hold 8 % or more of the coloured pixels, largest first."""
    total = count.sum()
    if total < 0.01 * W * H:
        return []
    used = count >= 0.08 * total
    if used.all():
        return [list(range(12))]
    start = int(np.argmin(used))
    runs, run = [], []
    for i in np.arange(start, start + 13) % 12:
        if used[i]:
            run.append(int(i))
        elif run:
            runs.append(run)
            run = []
    return sorted(runs, key=lambda run: -count[run].sum())


def palette(counts, sums):
    """Main and accent RGB (0..255, brightest channel = 255) of the clip's two largest hue families."""
    count, total = counts.sum(0), sums.sum(0)
    colours = [total[run].sum(0) / count[run].sum() for run in hue_families(count / len(counts))]
    return [[int(v) for v in np.round(c / c.max() * 255)] for c in colours[:2]]


def change_times(diff, fps):
    """Frame-difference series -> indices of cuts (isolated spikes) and of all large steps."""
    local = median_filter(diff, size=int(fps) | 1)
    cuts, _ = find_peaks(np.where((diff > CUT) & (diff > 5 * local), diff, 0), distance=max(1, int(fps * 0.2)))
    hard, _ = find_peaks(np.where(diff > HARD, diff, 0), distance=max(1, int(fps * 0.2)))
    return cuts, hard


def loudness_link(luma, loud, fps):
    """Correlation of brightness with loudness: slow (4 s means) and beat (1 s trend removed)."""
    def corr(a, b):
        return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0

    step = int(4 * fps)
    n = len(luma) // step * step
    slow = corr(luma[:n].reshape(-1, step).mean(1), loud[:n].reshape(-1, step).mean(1))
    fast_luma, fast_loud = (s - uniform_filter1d(s, int(fps)) for s in (luma, loud))
    lags = range(-int(0.2 * fps), int(0.4 * fps) + 1)          # positive lag: picture after sound
    beat = max(corr(np.roll(fast_luma, -lag), fast_loud) for lag in lags)
    return slow, beat


def summarize(stats, counts, sums, diff, loud, fps):
    luma, black, lit, sat = stats.T
    minutes = len(luma) / fps / 60
    cuts, hard = change_times(diff, fps)
    peaks, _ = find_peaks(uniform_filter1d(luma, 3), prominence=0.03, distance=max(1, int(fps * 0.2)))
    hues = np.array([len(hue_families(c)) for c in counts])
    slow, beat = (round(v, 2) for v in loudness_link(luma, loud, fps)) if loud.any() else (None, None)
    return {
        "seconds": round(len(luma) / fps),
        "cuts_per_min": round(len(cuts) / minutes, 1),
        "hard_per_min": round(len(hard) / minutes, 1),
        "black_share": round(float(black.mean()), 2),
        "mean_luma": round(float(luma.mean()), 3),
        "lit_p50_p90_p99": [round(float(v), 2) for v in np.percentile(lit, (50, 90, 99))],
        "saturation": round(float(np.nanmean(sat)), 2),
        "hues_median": int(np.median(hues)),
        "share_0_to_2_hues": round(float((hues <= 2).mean()), 2),
        "loud_corr_slow": slow,
        "loud_corr_beat": beat,
        "peak_gap_s": round(float(np.median(np.diff(peaks))) / fps, 2) if len(peaks) > 1 else None,
        "peaks_per_min": round(len(peaks) / minutes, 1),
        "main_accent_rgb": palette(counts, sums),
    }


def ffmpeg(*args, **kwargs):
    return subprocess.Popen(["ffmpeg", "-v", "error", *args], stdout=subprocess.PIPE, **kwargs)


def measure(path):
    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=avg_frame_rate", "-of", "csv=p=0", path],
                          capture_output=True, text=True, check=True).stdout.strip().strip(",")
    fps = float(Fraction(rate))
    video = ffmpeg("-i", path, "-an", "-vf", f"scale={W}:{H}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    stats, counts, sums, diff, previous = [], [], [], [], None
    while len(raw := video.stdout.read(W * H * 3)) == W * H * 3:
        rgb = np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(np.float32) / 255
        scalar, count, total = frame_stats(rgb)
        stats.append(scalar)
        counts.append(count)
        sums.append(total)
        diff.append(0.0 if previous is None else float(np.abs(rgb - previous).mean()))
        previous = rgb
    sound = ffmpeg("-i", path, "-vn", "-ac", "1", "-ar", str(SOUND_RATE), "-f", "f32le", "-",
                   stderr=subprocess.DEVNULL)                # a silent video has no sound stream
    samples = np.frombuffer(sound.stdout.read(), np.float32)
    edges = (np.arange(len(stats) + 1) * SOUND_RATE / fps).astype(int).clip(0, len(samples))
    loud = np.array([np.sqrt(np.mean(samples[a:b] ** 2)) if b > a else 0.0 for a, b in zip(edges, edges[1:])])
    return summarize(np.array(stats), np.array(counts), np.array(sums), np.array(diff), loud, fps)


def name_of(path):
    """File name without suffix; a downloaded clip.mp4 takes its folder name."""
    path = Path(path).resolve()
    return path.parent.name if path.stem == "clip" else path.stem


def sheet(path, folder):
    ffmpeg("-y", "-i", path, "-vf", "fps=1/5,scale=320:-2,tile=5x6", f"{folder}/{name_of(path)}-sheet%d.png").wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("videos", nargs="+")
    parser.add_argument("--sheet", metavar="DIR")
    args = parser.parse_args()
    for path in args.videos:
        if args.sheet:
            Path(args.sheet).mkdir(parents=True, exist_ok=True)
            sheet(path, args.sheet)
        print(json.dumps({"video": name_of(path), **measure(path)}), flush=True)
