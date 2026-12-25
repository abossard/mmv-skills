#!/usr/bin/env python3
"""Serve a pair of single-pass ISF generators for synchronized local WebGL inspection.

    python3 isf_studio.py manifest.json --port 0

All shader paths are resolved relative to the manifest. Each scene needs a name
and a current shader. A previous shader, a one-image finish and an attributed
reference image are optional. Only the files declared by the manifest are read.
Supported inputs are float, bool, long, point2D and color. The optional finish
accepts one image. IMPORTED local RGB8/RGBA8 PNG files retain their channel
values, with the bottom PNG row at texture v=0. Declare each sampler as
{"IMPORTED":{"atlas":{"PATH":"atlas.png"}}} in the shader's JSON header.
Multipass ISFs require a full host.

Minimal manifest:
    {"scenes":[{"name":"Noise","current":"new.fs","previous":"old.fs"}]}

Either side can specify {"shader":"scene.fs","finish":"grade.fs"}.
Set "controls" to an ordered list of primary input names. The other inputs
remain editable below. "signals" maps a uniform name to a deterministic role:
time, phase, beatPulse, kick, snare, hats, bass, energy, width, mass1, mass2,
velocity1 or velocity2. The two damped masses follow the kick. Each scene
can override controls/signals and "labels" (current, previous), and provide a "references" list with title,
credit, image, url and alt. The browser loads reference images from their
published URLs. The studio reads the local manifest, shaders and declared PNGs.
"""
import argparse
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import struct
from urllib.parse import urlsplit


HEADER = re.compile(r"^\s*/\*(.*?)\*/", re.DOTALL)
TYPES = {"float": "float", "bool": "bool", "long": "int", "point2D": "vec2", "color": "vec4", "image": "sampler2D"}
DEFAULTS = {"float": 0.0, "bool": False, "long": 0, "point2D": [0, 0], "color": [0, 0, 0, 1]}


def source_metadata(path):
    original = path.read_text(encoding="utf-8")
    head = HEADER.match(original)
    if not head:
        raise ValueError(f"{path.name} is missing an ISF JSON header")
    return original, head, json.loads(head[1])


def imported_images(path, metadata):
    declared = metadata.get("IMPORTED", {})
    if not isinstance(declared, dict):
        raise ValueError(f"{path.name}: IMPORTED must map sampler names to local PNG paths")
    result = {}
    for name, entry in declared.items():
        if not re.fullmatch(r"[A-Za-z_]\w*", name) or not isinstance(entry, dict):
            raise ValueError(f"{path.name}: invalid imported sampler {name!r}")
        relative = Path(entry["PATH"])
        image = (path.parent / relative).resolve(strict=True)
        if relative.is_absolute() or not image.is_relative_to(path.parent.resolve()) or image.suffix.lower() != ".png":
            raise ValueError(f"{path.name}: imports must be PNG files inside the shader directory")
        result[name] = image
    return result


def png_info(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR" or len(data) < 33:
        raise ValueError("Invalid imported PNG header")
    width, height, depth, color = struct.unpack_from(">IIBB", data, 16)
    if depth != 8 or color not in (2, 6):
        raise ValueError("Imported data textures must be 8-bit RGB or RGBA PNGs")
    return width, height


def shader(path, asset_prefix, finish=False):
    original, head, metadata = source_metadata(path)
    if metadata.get("PASSES"):
        raise ValueError(f"{path.name} requires multiple passes; this studio supports single-pass ISFs")
    inputs = metadata.get("INPUTS", [])
    declarations, image_inputs = [], []
    for item in inputs:
        name, kind = item["NAME"], item["TYPE"]
        if not re.fullmatch(r"[A-Za-z_]\w*", name) or kind not in TYPES:
            raise ValueError(f"Unsupported input {name!r} ({kind}) in {path.name}")
        declarations.append(f"uniform {TYPES[kind]} {name};")
        if kind == "image":
            image_inputs.append(name)
        elif "DEFAULT" not in item:
            item["DEFAULT"] = DEFAULTS[kind]
    if len(image_inputs) != int(finish):
        raise ValueError(f"{path.name} must have {'one image input' if finish else 'no image inputs'}")
    body = re.sub(r"^\s*#version[^\n]*(?:\n|$)", "", original[head.end():], count=1)
    imports = []
    source_digest = hashlib.sha256(original.encode())
    image_sizes = dict.fromkeys(image_inputs, "RENDERSIZE")
    for name, image in imported_images(path, metadata).items():
        if any(item["NAME"] == name for item in inputs):
            raise ValueError(f"{path.name}: imported sampler {name!r} duplicates an input")
        data = image.read_bytes()
        size = png_info(data)
        digest = hashlib.sha256(data).hexdigest()
        source_digest.update(bytes.fromhex(digest))
        declarations.append(f"uniform sampler2D {name};")
        size_name = f"studioImageSize_{name}"
        declarations.append(f"uniform vec2 {size_name};")
        image_sizes[name] = size_name
        imports.append({"name": name, "size": size, "url": f"{asset_prefix}/{name}/{digest}.png"})
    # GLSL ES 1.00 has no textureSize() or sampler token-pasting. Expand the
    # identifiers declared by the metadata; nested UV expressions stay intact.
    for name, size_name in image_sizes.items():
        body = re.sub(rf"\bIMG_SIZE\s*\(\s*{name}\s*\)", size_name, body)
        pixel_fn = f"studioPixel_{name}"
        declarations.append(f"vec4 {pixel_fn}(vec2 pixel) {{ return texture2D({name}, pixel/{size_name}); }}")
        body = re.sub(rf"\bIMG_PIXEL\s*\(\s*{name}\s*,", pixel_fn + "(", body)
    prefix = """#extension GL_OES_standard_derivatives : enable
precision highp float;
precision highp int;
uniform vec2 RENDERSIZE;
uniform float TIME, TIMEDELTA;
uniform int FRAMEINDEX, PASSINDEX;
#define isf_FragNormCoord (gl_FragCoord.xy/RENDERSIZE)
#define IMG_NORM_PIXEL(img,uv) texture2D(img,uv)
#define IMG_THIS_NORM_PIXEL(img) texture2D(img,isf_FragNormCoord)
#define IMG_PIXEL(img,pixel) texture2D(img,(pixel)/RENDERSIZE)
"""
    return {"name": path.name, "hash": source_digest.hexdigest()[:12], "imports": imports,
            "inputs": inputs, "source": prefix + "\n".join(declarations) + "\n#line 1\n" + body}


class Studio:
    def __init__(self, manifest):
        self.folder = manifest.parent
        self.config = json.loads(manifest.read_text(encoding="utf-8"))
        self.scenes = self.config["scenes"]
        if not self.scenes or any("current" not in scene or "name" not in scene for scene in self.scenes):
            raise ValueError("Each manifest scene needs a name and a current shader")

    def menu(self):
        return {**{key: self.config[key] for key in ("title", "labels", "duration", "bpm", "signals", "controls")
                   if key in self.config}, "scenes": [s["name"] for s in self.scenes]}

    def scene_config(self, index):
        if index < 0 or index >= len(self.scenes):
            raise IndexError("Scene unavailable")
        return self.scenes[index]

    def part_path(self, index, side, part):
        config = self.scene_config(index).get(side, {})
        if isinstance(config, str):
            config = {"shader": config}
        key = "shader" if part == "generator" else "finish"
        return self.folder / config[key] if config.get(key) else None

    def scene(self, index):
        scene = self.scene_config(index)
        result = {key: scene[key] for key in ("name", "labels", "references", "controls", "signals") if key in scene}
        for side in ("current", "previous"):
            if side not in scene:
                continue
            result[side] = {}
            for part in ("generator", "finish"):
                path = self.part_path(index, side, part)
                if path:
                    prefix = f"/api/assets/{index}/{side}/{part}"
                    result[side][part] = shader(path, prefix, finish=part == "finish")
        return result

    def asset(self, index, side, part, name, digest):
        path = self.part_path(index, side, part)
        if not path:
            return None
        _, _, metadata = source_metadata(path)
        image = imported_images(path, metadata).get(name)
        if not image:
            return None
        data = image.read_bytes()
        png_info(data)
        return data if hashlib.sha256(data).hexdigest() == digest else None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return self.send_error(403, "Use the local studio address")
        path = urlsplit(self.path).path
        try:
            if path == "/":
                return self.send_bytes(self.server.html.read_bytes(), "text/html; charset=utf-8")
            if path == "/api/manifest":
                return self.send_json(Studio(self.server.manifest).menu())
            match = re.fullmatch(r"/api/scenes/(\d+)", path)
            if match:
                return self.send_json(Studio(self.server.manifest).scene(int(match[1])), etag=True)
            match = re.fullmatch(r"/api/assets/(\d+)/(current|previous)/(generator|finish)/([A-Za-z_]\w*)/([0-9a-f]{64})\.png", path)
            if match:
                index, side, part, name, digest = match.groups()
                data = Studio(self.server.manifest).asset(int(index), side, part, name, digest)
                if data is not None:
                    return self.send_bytes(data, "image/png")
            self.send_error(404)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            self.send_bytes(json.dumps({"error": str(exc)}).encode(), "application/json", 422)

    def send_json(self, value, etag=False):
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        tag = '"' + hashlib.sha256(data).hexdigest() + '"' if etag else None
        if tag and self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.end_headers()
            return
        self.send_bytes(data, "application/json; charset=utf-8", tag=tag)

    def send_bytes(self, data, kind, status=200, tag=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        if tag:
            self.send_header("ETag", tag)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt, *args):
        if len(args) < 2 or str(args[1]) not in ("200", "304"):
            super().log_message(fmt, *args)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--port", type=int, default=0, help="0 chooses an available local port")
    args = parser.parse_args()
    manifest = args.manifest.resolve()
    Studio(manifest)  # Validate the initial manifest before opening the local port.
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.manifest = manifest
        server.html = Path(__file__).with_name("isf_studio.html")
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
