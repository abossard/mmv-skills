"""Writes vj-show/looks.json from the author files, pool.json and our masks and modifiers. A modifier or mask that was removed is left out. Run from the repo root."""
import glob, json, os, re
P = 'vj-show/'
CH = {"void": ["Arrival", "Blueprint", "Afterglow"], "grid": ["Blueprint", "Descent"], "tunnel": ["Descent", "Overload"],
      "fractal": ["Overload"], "fluid": ["Organism", "Afterglow"], "particle": ["Arrival", "Organism", "Horizon"],
      "optic": ["Arrival", "Descent"], "ribbon": ["Organism", "Horizon", "Afterglow"], "signal": ["Blueprint", "Overload"]}
def look(id, family, generator, chapters, cost, author, licence, modifier=None, mask=None, **more):
    return dict(id=id, family=family, generator=generator, modifier=modifier, mask=mask, **more,
                chapters=chapters, cost=cost, author=author, licence=licence)
looks = [look("void_horizon", "void", "shaders/G_void_horizon.fs", CH["void"], 1.0, "vj-show", "own")]
done = {looks[0]["generator"]}
for f in sorted(glob.glob(P + 'shaders/looks-*.json')):
    for e in json.load(open(f)):
        if e.get("family") and e.get("file", "").startswith("shaders/G_"):
            more = dict(commercial=True, emotions=e["emotions"], grounds=e["grounds"]) if e["family"] == "field" else {}
            looks.append(look(e["id"], e["family"], e["file"], e["chapters"], e["cost_ms"], "vj-show", "own", **more)); done.add(e["file"])
for f in sorted(glob.glob(P + 'shaders/G_*.fs')):          # written, but not yet listed by their author
    rel = f[len(P):]
    if rel not in done:
        id = os.path.basename(f)[2:-3]; family = id.split('_')[0]
        looks.append(look(id, family, rel, CH[family], 3.0, "vj-show", "own"))
TOOL = {"BetterBitWheel": ("fold_wheel", "F_fold", None), "IM-PlatonicSolidsFinal": ("solids", None, "M_aperture"),
        "IM-Fold-V3-Final": ("fold_blocks", None, None), "IM-XOR-Circle-Advance": ("xor_rings", "F_zoom", None),
        "IM-RayLab": ("raylab", "F_pulse", None), "IM-RayTunnel-Metal": ("metal", None, None),
        "IM-TRUNCHAN-tran-Voroni-FINAL-RELEASE": ("voronoi", None, "M_shard"),
        "IM-LOPYFrac3D-Ortho": ("lopy", "F_mirror", None), "LiquidE": ("liquid_burst", None, "M_iris"),
        "LiquidC": ("liquid_c", "F_warp", None), "LiquidA": ("liquid_a", "F_slice", None),
        "Interstellar": ("interstellar", None, "M_portal"), "IM-AteraField-Candid1": ("atera", None, "M_matte"),
        "Noise Cluster": ("noise_cluster", "F_echo", None), "IM-3MetaBallProblem": ("metaballs", "F_tile", None),
        "HypnoWorm": ("hypnoworm", None, "M_slats"), "MetaSevenVortex": ("vortex", None, None),
        "InnerDimensionalMatrix": ("inner_matrix", None, None)}
TOOL_MS = {e["file"]: e["cost_ms"] for e in json.load(open(P + 'shaders/looks-tools.json'))}
left_out = []
for i in json.load(open(P + 'pool.json'))["items"]:
    if i["role"] != "generator" or i["tier"] != "keep":
        continue
    name, mod, mask = TOOL[i["name"]]
    path = i["path"] if i["path"].startswith("$VJ_SHADER_ROOT/") else "../" + i["path"]
    mapping = {k: "Variant: 6 to 12" if v == "Variant: 6, 8, 10, 12" else v for k, v in i.get("map", {}).items()}
    more = dict(map=mapping, commercial=i["commercial"])
    if i.get("settings"):
        more["settings"] = i["settings"]
    mod, mask = ("shaders/%s.fs" % n if n and os.path.exists(P + "shaders/%s.fs" % n) else None for n in (mod, mask))
    cost = round(i["gpu_ms"] + 0.34 + TOOL_MS.get(mod, 0) + TOOL_MS.get(mask, 0), 2)
    if cost > 5:
        left_out.append((i["name"], cost)); continue
    looks.append(look("%s_%s" % (i["family"], name), i["family"], path, CH[i["family"]], cost, i["author"], i["licence"],
                      mod, mask, **more))
# at the end, and the waveform looks after those: the looks that were there keep their numbers
later = {e["file"] for e in json.load(open(P + 'shaders/looks-wave.json'))}
looks.sort(key=lambda l: (l["generator"] in later, l["family"] == "field"))
with open(P + 'looks.json', 'w') as out:
    out.write('{\n  "looks": [\n' + ",\n".join("    " + json.dumps(l) for l in looks) + '\n  ]\n}\n')
print("over 5 ms, left out:", left_out); print(len(looks), "looks;", sorted({l["family"] for l in looks}))
