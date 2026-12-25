"""Run with Blender --background --factory-startup --disable-autoexec --python THIS -- ..."""
import argparse
import ast
import hashlib
import json
import pathlib
import sys

import bpy

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture


def inspect_scene():
    """Read saved properties and literal runtime declarations without executing scene scripts."""
    scene = bpy.context.scene
    defaults, ranges, triggers = {}, {}, set()
    for text in bpy.data.texts:
        if not text.use_module or text.name.startswith("qlc_"):
            continue
        try:
            tree = ast.parse(text.as_string())
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
                if name not in ("DEFAULTS", "RANGES", "TRIGGERS"):
                    continue
                try:
                    value = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    continue
                if name == "DEFAULTS" and isinstance(value, dict):
                    defaults.update(value)
                elif name == "RANGES" and isinstance(value, dict):
                    ranges.update(value)
                elif name == "TRIGGERS" and isinstance(value, (tuple, list)):
                    triggers.update(value)
    props = {}
    for key in sorted(set(scene.keys()) | set(defaults)):
        val = scene.get(key, defaults.get(key))
        if not key.startswith("vj_") or key == fixture.CONTROL_KEY or not isinstance(val, (int, float)):
            continue
        ui = scene.id_properties_ui(key).as_dict() if key in scene else {}
        lo, hi = ranges.get(key, (ui.get("min", 0), ui.get("max", 1)))[:2]
        props[key] = dict(min=lo, max=hi, default=defaults.get(key, ui.get("default", val)),
                          trigger=key in triggers or ui.get("description") == "trigger")
    return props, [o.name for o in scene.objects if o.type == "CAMERA"]


def export(args):
    source = pathlib.Path(args.blend).resolve()
    destination = pathlib.Path(args.output).resolve()
    if args.scene_copy and pathlib.Path(args.scene_copy).resolve() == source:
        raise ValueError("Refusing to overwrite the source .blend")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    props, cameras = inspect_scene()
    destination.mkdir(parents=True, exist_ok=True)
    manifest = destination / "fixture.json"
    previous = json.loads(manifest.read_text()) if manifest.exists() else None
    contract = fixture.build_contract(props, cameras, args.model, previous)
    contract["source"] = dict(blend=source.name, sha256=source_hash, scene=bpy.context.scene.name,
        scripts={t.name: hashlib.sha256(t.as_string().encode()).hexdigest() for t in bpy.data.texts if t.use_module})
    body = json.dumps(contract, indent=2) + "\n"
    manifest.write_text(body)
    (destination / "Blender-Planet.qxf").write_text(fixture.fixture_xml(contract))
    lines = ["# Generated fixture channel map", "", f"{args.model}, revision {contract['revision']}, {contract['hash']}", "",
             "Universe and start address are 1-based in QLC+ and receiver settings. OSC addresses below assume universe 1, address 1.", "",
             "| Channel | OSC | Control | Kind | Default DMX | Range |", "|---|---|---|---|---|---|",
             "| 1 | /0/dmx/0 | QLC Control | ownership | 0 | 0–127 release, 128–255 take |"]
    for c in contract["controls"]:
        lines.append(f"| {c['channel']} | /0/dmx/{c['channel']-1} | {c['key']} | {c['kind']} | {fixture.default_byte(c)} | {c['min']:g}–{c['max']:g} |")
    (destination / "channels.md").write_text("\n".join(lines) + "\n")
    if args.scene_copy:
        for name, content in (("qlc_fixture.json", body), ("qlc_fixture_core.py", (HERE / "fixture.py").read_text()),
                              ("qlc_receiver.py", (HERE / "receiver.py").read_text())):
            text = bpy.data.texts.get(name) or bpy.data.texts.new(name)
            text.clear()
            text.write(content)
            text.use_module = False
        bootstrap = bpy.data.texts.get("qlc_bootstrap.py") or bpy.data.texts.new("qlc_bootstrap.py")
        bootstrap.clear()
        bootstrap.write('import bpy\ndef _qlc_start():\n    bpy.data.texts["qlc_receiver.py"].as_module().start()\n    return None\nif not bpy.app.background:\n    bpy.app.timers.register(_qlc_start, first_interval=2.0)\n')
        bootstrap.use_module = True
        for c in contract["controls"]:
            if c["active"] and c["key"] not in bpy.context.scene:
                bpy.context.scene[c["key"]] = c["default"]
                bpy.context.scene.id_properties_ui(c["key"]).update(min=float(c["min"]), max=float(c["max"]),
                    default=float(c["default"]), description="trigger" if c["kind"] == "trigger" else "")
        # Keep the existing visual runtime's sibling files working from a copy in another directory.
        # This is a local demo copy, not a portable asset bundle.
        for text in bpy.data.texts:
            if text.name.startswith("qlc_"):
                continue
            original = text.as_string()
            transformed = original
            for filename in ("synthwave_web.py", "syphon_out.py", "star_system.py", "day_world.py"):
                transformed = transformed.replace('"//' + filename + '"', repr(str(source.parent / filename)))
            if transformed != original:
                text.clear()
                text.write(transformed)
                text.filepath = ""  # generated embedded copy; no independent external edit target
        target = pathlib.Path(args.scene_copy).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True)
    if hashlib.sha256(source.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError("Source file changed during export; inspect before using the output")
    print(json.dumps(dict(controls=len(contract["controls"]), channels=len(contract["controls"])+1,
                         revision=contract["revision"], hash=contract["hash"], output=str(destination))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blend")
    parser.add_argument("--output", required=True)
    parser.add_argument("--model", default="Synthwave Planet")
    parser.add_argument("--scene-copy", help="Optional new .blend with embedded QLC+ contract and receiver")
    export(parser.parse_args(sys.argv[sys.argv.index("--") + 1:]))
