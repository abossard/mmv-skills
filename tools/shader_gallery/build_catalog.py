#!/usr/bin/env python3
"""Collect the shaders of swift-vj, the Magic app, synesthesia-visuals (Magic folders), mmv-skills
and the ISF online library into one catalog: out/shaders.json (one record per line).

    python3 build_catalog.py [--projects DIR]

Swift VJ shaders are kept only when their id is in keep-swiftvj.json.
The ISF library comes from out/isf-library.json (see fetch_isf_library.py).
"""
import argparse, collections, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

MAGIC_APP = "/Applications/Magic.app/Contents/MacOS"
KEEP_FILE = os.path.join(HERE, "keep-swiftvj.json")
LIBRARY_FILE = os.path.join(OUT, "isf-library.json")

# (collection id, source, group label, folder, extensions, recurse)
# A relative folder starts at the projects dir. Earlier entries win when two files have the same code;
# the later origin is kept in "also". With recurse, the first sub folder joins the group label.
SOURCES = [
    ("swiftvj-glsl", "Swift VJ", "Swift VJ / GLSL", "swift-vj/Shaders/glsl", (".txt",), False),
    ("swiftvj-masks", "Swift VJ", "Swift VJ / Masks", "swift-vj/Shaders/masks", (".txt",), False),
    ("swiftvj-glsl", "Swift VJ", "Swift VJ / GLSL", "synesthesia-visuals/swift-vj/Shaders/glsl", (".txt",), False),
    ("swiftvj-masks", "Swift VJ", "Swift VJ / Masks", "synesthesia-visuals/swift-vj/Shaders/masks", (".txt",), False),
    ("app-modules", "Magic app", "Magic app", MAGIC_APP + "/Modules", (".fs",), True),
    ("app-modules2", "Magic app", "Magic app", MAGIC_APP + "/Modules2", (".fs",), True),
    ("magic-layers", "Magic folder", "Magic folder / Layers", "synesthesia-visuals/magic/Layers", (".fs",), False),
    ("magic-effects", "Magic folder", "Magic folder / Effects", "synesthesia-visuals/magic/Effects", (".fs",), False),
    ("magic-idfgen", "Magic folder", "Magic folder / IDFGEN", "synesthesia-visuals/magic/IDFGEN", (".fs",), False),
    ("magic-isf", "Magic folder", "Magic folder / ISF-bareimage", "synesthesia-visuals/magic/ISF-bareimage", (".fs",), True),
    ("magic-aislop", "Magic folder", "Magic folder / AI-SLOP", "synesthesia-visuals/magic/AI-SLOP", (".fs",), False),
    ("magic-meters", "Magic folder", "Magic folder / Meters", "synesthesia-visuals/magic", (".fs",), False),
    ("vjuniverse", "VJUniverse", "VJUniverse archive", "synesthesia-visuals/archive/VJUniverse_ISF_shaders", (".fs",), True),
    ("mmv-recipes", "mmv-skills", "mmv-skills recipes", "mmv-skills/mmv-scene-recipes/assets/isf", (".fs",), False),
    ("mmv-recipes", "mmv-skills", "mmv-skills recipes", "mmv-skills/music-xray/magic/isf", (".fs",), False),
    ("mmv-recipes", "mmv-skills", "mmv-skills recipes", "mmv-skills/music-xray/liquid/isf", (".fs",), False),
    ("mmv-recipes", "mmv-skills", "mmv-skills recipes", "mmv-skills/mmv-shaders-isf-glsl/assets/templates", (".fs",), False),
]
METAL_DIR = "synesthesia-visuals/swift-vj/Build/Shaders"

# Style rules: (style, regex over name, regex over description/categories, regex over code)
GEN_STYLES = [
    ("Audio Visualizer", r"spectrum|fft|audio|meter|waveform|equali[sz]er|visuali[sz]er|xray|envelope", r"audio visuali|spectrum|waveform", r""),
    ("Tunnel & Warp", r"tunnel|vortex|warp|wormhole|hyper|zoom|swirl|twist|droste|portal|polar", r"tunnel|vortex|wormhole", r""),
    ("Fractal", r"fractal|mandel|julia|kali|menger|sierpinski|apollon|sponge|kleinian|fractilian|escher", r"fractal|mandel|julia", r"mandel|julia|kali"),
    ("Raymarched 3D", r"3d|cube|sphere|terrain|mountain|city|castle|room|stone|tomb|raymarch|march|sdf|temple|tower|cathedral|planet|globe|polyhed|lens|canyon|crystal|hall|corridor", r"raymarch|3d|sdf", r"raymarch|calcNormal|softshadow|\bmap\s*\(\s*(in\s+)?vec3|\bro\b[^;]*\brd\b|sdBox|sdSphere"),
    ("Fire, Water & Fluid", r"fire|flame|smoke|water|liquid|fluid|ocean|lava|blood|ink|rain|storm|haze|fog|melt|ooze|goo|burn|acid(?!pastel)", r"fire|flame|fluid|liquid|smoke|water", r""),
    ("Space & Nebula", r"star|galaxy|nebula|space|cosmic|cosmos|universe|aurora|comet|black ?hole|astral|alien|gift", r"nebula|galaxy|space", r""),
    ("Kaleidoscope & Symmetry", r"kaleido|mirror|mandala|symmetr|flower|rosette|snowflake|spiral|lotus|bloom|emo", r"kaleido|mandala|symmetr", r""),
    ("Grid & Tiles", r"grid|tile|checker|hex|square|brick|truchet|lattice|mosaic|maze|cross|block|chess|cage|panel|pixel|wall|\bled\b|matrix|domino", r"grid|tile|pattern", r""),
    ("Dots, Circles & Particles", r"dot|circle|bubble|particle|ball|orb|ring|blob|metaball|bokeh|confetti|snow|firefl|spark|eyes|hoop|disc|coin|sprite|globule", r"particle|bokeh", r""),
    ("Waves & Lines", r"wave|line|ripple|sine|oscill|stripe|string|ribbon|flow|worm|lissajous|spirograph|curtain|blinds|isoline|contour|horizon|beam|laser|rail|thread|wire", r"wave|line", r""),
    ("Retro & Neon", r"retro|synth|neon|crt|scanline|vhs|80s|sunset|outrun|vector|arcade|invader|\btv|tv\b|cartoon|lcd|gold|24k", r"retro|neon|crt", r""),
    ("Glitch & Digital", r"glitch|ascii|digital|binary|bit(?:stream|wheel|s\b)|\bbit\b|code|circuit|data|chain|stream|signal|static|video|dither", r"glitch|digital", r""),
    ("Cells & Organic", r"voronoi|cell|organic|bio|creature|flesh|coral|vein|leaf|tree|fur|skull|face|worm|moria|gear|cosplay|mold|slime|life|egg|heart", r"voronoi|cell|organic", r"voronoi|cellular"),
    ("Plasma & Color Fields", r"plasma|gradient|rainbow|color|colour|psy|trippy|lsd|candy|pastel|hue|swirly|happies|shape|tint|spectrum|pink|blue|red|green|purple|yellow|solid|bars", r"plasma|gradient", r""),
    ("Noise & Texture", r"noise|perlin|fbm|texture|marble|wood|turbulence|grain|cloud|simplex|random|stuff|paper", r"noise|texture", r"snoise|fbm|perlin|noise\s*\("),
]
FX_STYLES = [
    ("Blur & Glow", r"blur|glow|bloom|bokeh|soft|tilt|shift|focus|sharpen|halo|haze|diffus|dream|vignette"),
    ("Color & Tone", r"color|colour|contrast|bright|dark|gamma|hue|saturat|tint|black ?& ?white|bw|sepia|invert|lut|gradient|exposure|duotone|posteri[sz]e|threshold|levels|curve|tone|palette|grade"),
    ("Mirror & Kaleidoscope", r"mirror|kaleido|symmetr|flip|tile|repeat|mandala|fold|infinity|droste|rotate"),
    ("Distortion", r"warp|bulge|pinch|swirl|twirl|wave|ripple|displace|distort|lens|stretch|squeez|fisheye|liquid|shake|glass|refract|wobble|zoom|spin|perspective|crop|scale|offset|slide"),
    ("Stylize", r"pixel|halftone|ascii|edge|sketch|cartoon|toon|emboss|glitch|vhs|crt|scan|mosaic|dot|stipple|oil|paint|crosshatch|boxinator|rgb|chroma ?shift|aberration|noise|grain|film"),
    ("Keying & Mask", r"key|mask|alpha|matte|luma|chroma ?key|cut|stencil|blend|mix|composite|transition|wipe|fade|crossfade"),
]
AUDIO_ROLE = re.compile(r"bass|kick|beat|treble|high|mids?\b|\bmid|lows?\b|level|volume|audio|energy|rms|amplitude|spectrum|fft|bpm|snare|hat|loud|sound|music|pulse", re.I)
GLSL_AUDIO_UNIFORMS = re.compile(r"^(bass|lowMid|mid|highs|level|kickEnv|kickPulse|energyFast|energySlow|beat|bin\d+|iAudio\w*|iKick|iBass|iLowMid|iMid|iHighs|iLevel|iBeat|iKickEnv)$")


def read(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def parse_isf_header(text):
    """Return (meta dict or None, body). Tolerates // and /* */ comments and trailing commas."""
    m = re.search(r"/\*\s*(\{\s*\"[\s\S]*?\})\s*\*/", text)
    if not m:
        return None, text
    raw = m.group(1)
    for attempt in (raw, re.sub(r",(\s*[}\]])", r"\1", re.sub(r"(?m)^\s*//.*$|(?<=[,\[{\s])//[^\n\"]*$", "", raw))):
        try:
            return json.loads(attempt, strict=False), text[:m.start()] + text[m.end():]
        except ValueError:
            pass
    return {"_broken": True}, text[:m.start()] + text[m.end():]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "x"


def classify_style(name, desc, cats, code, kind):
    hay_name = name.lower().replace("_", " ")
    hay_meta = (desc + " " + " ".join(cats)).lower()
    if kind == "effect":
        text = hay_name + " " + hay_meta
        for style, rx in FX_STYLES:
            if re.search(r"\b(?:" + rx + ")", text):
                return style
        return "Other Effect"
    score = collections.Counter()
    order = {s[0]: i for i, s in enumerate(GEN_STYLES)}
    for style, rn, rm, rc in GEN_STYLES:
        if re.search(rn, hay_name):
            score[style] += 3
        if rm and re.search(rm, hay_meta):
            score[style] += 2
        if rc and re.search(rc, code, re.I):
            score[style] += 1
    if not score:
        return "Abstract"
    best = max(score.items(), key=lambda kv: (kv[1], -order[kv[0]]))
    return best[0]


def analyse_isf(meta, body):
    inputs = meta.get("INPUTS") or []
    types = [i.get("TYPE") for i in inputs]
    # An image input that the code never reads does not make the shader an effect.
    images = [i for i in inputs if i.get("TYPE") == "image" and re.search(r"\b" + re.escape(i.get("NAME", "")) + r"\b", body)]
    audio = [i["NAME"] for i in inputs if i.get("TYPE") in ("audio", "audioFFT")]
    soft = [i["NAME"] for i in inputs if i.get("TYPE") == "float" and AUDIO_ROLE.search(i.get("NAME", "") + " " + str(i.get("LABEL", "")))]
    if any(i["NAME"] in ("startImage", "endImage") for i in images) or "progress" in [i.get("NAME") for i in inputs] and len(images) >= 2:
        kind = "transition"
    elif images:
        kind = "effect"
    else:
        kind = "generator"
    passes = meta.get("PASSES") or []
    flags = []
    if len(passes) > 1:
        flags.append("multipass")
    if any(p.get("PERSISTENT") for p in passes) or meta.get("PERSISTENT_BUFFERS"):
        flags.append("feedback")
    if meta.get("IMPORTED"):
        flags.append("imported-image")
    return kind, audio, soft, flags


def analyse_glsl(code):
    uniforms = [(m.group(1), m.group(2)) for m in re.finditer(r"^\s*uniform\s+(?:(?:lowp|mediump|highp)\s+)?(\w+)\s+(\w+)\s*(?:\[[^\]]*\])?\s*;", code, re.M)]
    audio = [n for _, n in uniforms if GLSL_AUDIO_UNIFORMS.match(n)] + sorted(set(re.findall(r"\b(iAudio\w*|iKick\w*|iBass|iLowMid|iMid|iHighs|iLevel|iBeat)\b", code)))
    flags = []
    if any(n in ("backbuffer", "bb") for _, n in uniforms):
        flags.append("feedback")
    if any(t == "sampler2D" and n not in ("backbuffer", "bb") for t, n in uniforms):
        flags.append("imported-image")
    if re.search(r"\bmainImage\s*\(", code):
        flags.append("shadertoy")
    return uniforms, sorted(set(audio)), flags


def custom_vertex(vs):
    """The library gives every shader a vertex shader. Only one that sets custom varyings matters."""
    return vs if re.search(r"\bvarying\b", vs or "") else ""


def build_record(coll, source, group, stem, text, vs, origin, lib=None):
    vs = custom_vertex(vs)
    meta, body = parse_isf_header(text)
    is_isf = meta is not None
    meta = meta or {}
    rec = {
        "id": None, "name": stem.replace("_", " ").strip(), "coll": coll, "source": source, "group": group,
        "origin": origin, "also": [], "fmt": "isf" if is_isf else "glsl", "vs": vs,
        "desc": str(meta.get("DESCRIPTION", "")).strip() or (lib or {}).get("description", ""),
        "credit": str(meta.get("CREDIT", "")).strip(),
        "cats": [str(c) for c in (meta.get("CATEGORIES") or [])] + [c for c in (lib or {}).get("categories", []) if c not in (meta.get("CATEGORIES") or [])],
    }
    if lib:
        rec.update(libId=lib["id"], libStars=lib["stars"], featured=lib["featured"], created=lib["created"])
    if is_isf:
        kind, audio, soft, flags = analyse_isf(meta, body)
        pb = meta.get("PERSISTENT_BUFFERS") or []
        rec.update(inputs=meta.get("INPUTS") or [], passes=meta.get("PASSES") or [],
                   imported=meta.get("IMPORTED") or {}, persistentBuffers=list(pb))
        if meta.get("_broken"):
            flags.append("broken-header")
    else:
        kind = "mask" if coll == "swiftvj-masks" else "generator"
        uniforms, audio, flags = analyse_glsl(body)
        soft = []
        rec.update(uniforms=uniforms)
    if vs:
        flags.append("vertex-shader")
    rec.update(kind=kind, flags=flags, audio=audio, audioSoft=soft, lines=body.count("\n") + 1, src=body.strip("\n") + "\n")
    rec["style"] = classify_style(stem, rec["desc"], rec["cats"], body, kind)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--projects", default=os.path.expanduser("~/Desktop/projects"))
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    keep = set(json.load(open(KEEP_FILE))["ids"])

    seen = {}          # content hash -> record (or a stand-in for a dropped shader)
    records = []
    used_ids = set()
    names_seen = set()
    dropped = 0

    def finish(rec, key, stem):
        nonlocal dropped
        base = rec["coll"].split("-")[0] + "-" + slug(stem)
        rid, n = base, 2
        while rid in used_ids:
            rid, n = f"{base}-{n}", n + 1
        used_ids.add(rid)
        names_seen.add(slug(stem))
        if rec["source"] == "Swift VJ" and rid not in keep:
            seen[key] = {"also": []}
            dropped += 1
            return
        rec["id"] = rid
        seen[key] = rec
        records.append(rec)

    for coll, source, label, rel, exts, recurse in SOURCES:
        root = os.path.join(args.projects, rel)
        if not os.path.isdir(root):
            print("missing source", root, file=sys.stderr)
            continue
        walker = os.walk(root) if recurse else [(root, [], sorted(os.listdir(root)))]
        for dp, dn, fn in walker:
            dn.sort()
            for f in sorted(fn):
                p = os.path.join(dp, f)
                if not f.lower().endswith(exts) or not os.path.isfile(p):
                    continue
                text = read(p)
                vs_path = os.path.splitext(p)[0] + ".vs"
                vs = read(vs_path) if os.path.isfile(vs_path) else ""
                key = hashlib.sha1(re.sub(r"\s+", "", text).encode()).hexdigest()
                origin = ("Magic.app/Contents/MacOS" + p[len(MAGIC_APP):]) if p.startswith(MAGIC_APP) else os.path.relpath(p, args.projects)
                if key in seen:
                    seen[key]["also"].append(origin)
                    if vs and not seen[key].get("vs") and "id" in seen[key]:
                        seen[key]["vs"] = vs
                    continue
                stem = re.sub(r"(\.fs)?(\.fs|\.txt|\.glsl|\.frag)$", "", f)
                sub = os.path.relpath(dp, root)
                group = label
                if sub != "." and coll in ("app-modules", "app-modules2"):
                    group = f"{label} / {sub.split(os.sep)[0]}"
                elif sub != "." and coll == "magic-isf":
                    group = f"{label} / {sub}"
                finish(build_record(coll, source, group, stem, text, vs, origin), key, stem)

    if os.path.isfile(LIBRARY_FILE):
        with open(LIBRARY_FILE) as f:
            library = json.load(f)
        for lib in library:
            text = lib["fragment"].replace("\r\n", "\n")
            key = hashlib.sha1(re.sub(r"\s+", "", text).encode()).hexdigest()
            origin = "editor.isf.video/shaders/" + lib["id"]
            if key in seen:
                seen[key]["also"].append(origin)
                if "id" in seen[key]:
                    seen[key].update(libId=lib["id"], libStars=lib["stars"], featured=lib["featured"], created=lib["created"])
                    if custom_vertex(lib["vertex"]) and not seen[key].get("vs"):
                        seen[key]["vs"] = custom_vertex(lib["vertex"])
                continue
            stem = re.sub(r"(\.fs)+$", "", lib["title"])
            group = "ISF library / featured" if lib["featured"] else "ISF library / most starred"
            finish(build_record("lib-isf", "ISF library", group, stem, text, lib["vertex"], origin, lib), key, stem)
    else:
        print("no ISF library file: run fetch_isf_library.py", file=sys.stderr)

    # A copy without its .vs file borrows the .vs of a shader with the same name.
    vs_by_name = {slug(r["name"]): r["vs"] for r in records if r["vs"]}
    for r in records:
        if not r["vs"] and re.search(r"^[ \t]*varying\b", r["src"], re.M) and slug(r["name"]) in vs_by_name:
            r["vs"] = vs_by_name[slug(r["name"])]
            r["flags"].append("vertex-shader")

    with open(os.path.join(OUT, "shaders.json"), "w") as f:
        f.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) for r in records) + "\n]\n")

    # Metal shaders that have no GLSL source cannot run in a browser.
    have = names_seen | {slug(os.path.splitext(os.path.basename(r["origin"]))[0]) for r in records}
    metal = os.path.join(args.projects, METAL_DIR)
    skipped = sorted(f[:-6] for f in os.listdir(metal) if f.endswith(".metal") and slug(f[:-6]) not in have) if os.path.isdir(metal) else []
    with open(os.path.join(OUT, "skipped-metal.json"), "w") as f:
        json.dump(skipped, f, indent=1)

    print("shaders", len(records), "| swift-vj dropped", dropped, "| metal-only skipped", len(skipped))
    for title, key in (("source", "source"), ("collection", "group"), ("kind", "kind"), ("style", "style"), ("fmt", "fmt")):
        print(title, dict(collections.Counter(r[key] for r in records).most_common()))
    print("music declared", sum(1 for r in records if r["audio"]), "soft", sum(1 for r in records if r["audioSoft"] and not r["audio"]))
    print("flags", dict(collections.Counter(fl for r in records for fl in r["flags"]).most_common()))
    print("with vertex shader", sum(1 for r in records if r["vs"]), "| library", sum(1 for r in records if r.get("libId")))


if __name__ == "__main__":
    main()
