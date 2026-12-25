#!/usr/bin/env python3
"""emotions.json -> S_Grade inputs, and one picture of every palette on real looks.

    .venv/bin/python vj-show/tools/emotions.py LOOK... [-o vj-show/docs/emotion-palettes.jpg] [--beat 97.1]

A LOOK is a render.py chain. One row for each emotion: the looks in each of its sets, in file order.
"""
import argparse
import json

import moderngl

import render

SIZE = (256, 144)


def grade_values(palette):
    """One palette of emotions.json -> {S_Grade input: value}."""
    values = dict(palette["grade"])
    for key in ("bg", "main", "main2", "accent", "accent2"):
        values.update({key + c: int(palette[key][i:i + 2], 16) / 255 for c, i in zip("RGB", (1, 3, 5))})
    return values


def draw(ctx, look, palette, beat):
    stages = render.full_chain(look, "G_void_horizon", False)
    for path, own in stages:
        if path.stem == "S_Grade":
            own.update(grade_values(palette))
    return render.measure(ctx, stages, SIZE, {}, {}, 30, [beat], 0, 0, 1)[0][0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("looks", nargs="+")
    ap.add_argument("-o", "--out", default=str(render.SHOW / "docs" / "emotion-palettes.jpg"))
    ap.add_argument("--beat", type=float, default=97.1)
    a = ap.parse_args()
    ctx = moderngl.create_standalone_context(require=410)
    emotions = json.loads((render.SHOW / "emotions.json").read_text())["emotions"]
    rows = [("%s   %s" % (e["id"], " | ".join(e["palettes"])),
             [draw(ctx, look, e["palettes"][name], a.beat) for name in e["palettes"] for look in a.looks])
            for e in emotions]
    render.sheet_png(a.out, rows, [a.beat] * len(rows[0][1]))
    print(a.out)


if __name__ == "__main__":
    main()
