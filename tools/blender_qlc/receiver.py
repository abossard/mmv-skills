"""Blender receiver for an exported fixture. QLC OSC defaults to localhost:9212.

Installed as generated text by export_blend.py. Does not start merely on import.
"""
import json
import pathlib
import socket
import sys
import time

import bpy

if bpy.data.texts.get("qlc_fixture_core.py"):
    core = bpy.data.texts["qlc_fixture_core.py"].as_module()
else:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import fixture as core

KEY = "blender_qlc_interface"


class Receiver:
    def __init__(self, contract, host="127.0.0.1", port=9212, universe=1, start_address=1):
        core.validate_contract(contract)
        if universe < 1 or start_address < 1 or start_address + len(contract["controls"]) > 512:
            raise ValueError("Fixture must fit at its 1-based universe/address within 512 channels")
        self.scene = bpy.context.scene
        self.contract = contract
        self.controls = contract["controls"]
        self.owned = {c["key"] for c in self.controls if c["active"]}
        for c in self.controls:
            if c["active"] and c["key"] not in self.scene:
                raise ValueError(f"Scene is missing {c['key']}; load the matching exported scene")
            for camera in c.get("choices", []):
                if self.scene.objects.get(camera["object"]) is None:
                    raise ValueError(f"Scene is missing camera {camera['object']}")
        self.universe, self.start_address = universe, start_address
        self.raw = [0] + [core.default_byte(c) for c in self.controls]
        self.seen, self.armed, self.pulses = set(), set(), {}
        self.enabled, self.closed = False, False
        self.received = self.errors = 0
        self.last_packet = None
        self.bridge = bpy.app.driver_namespace.get("vj_osc_bridge")
        self.original_apply = self.bridge.apply if self.bridge is not None else None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.bind((host, port))
        except Exception:
            self.sock.close()
            raise
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]
        self.scene[core.CONTROL_KEY] = 0.0
        self.scene.id_properties_ui(core.CONTROL_KEY).update(min=0.0, max=1.0, step=100.0,
            default=0.0, description="0 releases QLC+, 1 grants exclusive control of exported scene properties")
        self.scene["qlc_fixture_hash"] = contract["hash"]
        self.baseline, self.old_holds = {}, set()
        if self.bridge is not None:
            self.bridge.apply = self.guard
        self.publish()

    def guard(self, values, source="osc"):
        """One gate for existing Magic/web/simulator writers, restored on close."""
        values = dict(values)
        gate = values.pop(core.address(core.CONTROL_KEY), None)
        if gate:
            self.set_enabled(float(gate[0]) >= 0.5)
        if self.enabled and source != "qlc":
            values = {a: v for a, v in values.items() if a not in {core.address(k) for k in self.owned}}
        if values:
            self.original_apply(values, source)

    def write(self, c, value):
        if value is None:
            return
        number = value["value"] if c["kind"] == "enum" else value
        if self.original_apply:
            self.original_apply({c["osc"]: [float(number)]}, "qlc")
        else:
            self.scene[c["key"]] = float(number)
            self.scene.update_tag()
        if c["kind"] == "enum":
            self.scene.camera = self.scene.objects[value["object"]]

    def set_enabled(self, enabled):
        enabled = bool(enabled)
        if enabled == self.enabled:
            return
        if enabled:
            self.baseline = {k: self.scene[k] for k in self.owned}
            self.baseline_camera = self.scene.camera
            self.old_holds = (set(self.bridge.hold) & self.owned) if self.bridge is not None else set()
            if self.bridge is not None:
                self.bridge.hold |= self.owned
            self.enabled = True
            self.armed = {i for i in self.seen if i > 0 and self.raw[i] < 128}
            for c in self.controls:
                if c["kind"] != "trigger":
                    self.write(c, core.decode(c, self.raw[c["channel"] - 1]))
        else:
            self.enabled = False
            for c in self.controls:
                if c["active"] and c["kind"] == "trigger":
                    self.write(c, 0.0)
            self.pulses.clear()
            self.armed.clear()
            if self.bridge is not None:
                self.bridge.hold = (self.bridge.hold - self.owned) | self.old_holds
                restore = {}
                for c in self.controls:
                    if not c["active"] or c["kind"] == "trigger":
                        continue
                    stat = self.bridge.stats.get(c["osc"])
                    restore[c["osc"]] = stat["v"] if stat and c["key"] not in self.old_holds else [self.baseline[c["key"]]]
                self.original_apply(restore, "osc")
                camera_stat = self.bridge.stats.get("/vj/cam")
                if not camera_stat or "vj_cam" in self.old_holds:
                    self.scene.camera = self.baseline_camera
            else:
                for k, v in self.baseline.items():
                    self.scene[k] = 0.0 if any(c["key"] == k and c["kind"] == "trigger" for c in self.controls) else v
                self.scene.camera = self.baseline_camera
        self.scene[core.CONTROL_KEY] = float(enabled)
        self.scene.update_tag()
        self.publish()

    def ingest(self, path, raw, now=None):
        index = core.channel_index(path, self.universe, self.start_address, len(self.raw))
        if index is None:
            return
        previous = self.raw[index]
        self.raw[index] = raw
        self.seen.add(index)
        if index == 0:
            if (raw >= 128) != (previous >= 128):
                self.set_enabled(raw >= 128)
            return
        c = self.controls[index - 1]
        if not self.enabled or not c["active"]:
            return
        if c["kind"] == "trigger":
            if raw < 128:
                self.armed.add(index)
            elif previous < 128 and index in self.armed and index not in self.pulses:
                self.armed.discard(index)
                self.write(c, core.decode(c, raw))
                self.pulses[index] = (time.monotonic() if now is None else now, self.scene.frame_current)
        else:
            self.write(c, core.decode(c, raw))

    def tick(self):
        if self.closed:
            return None
        if bpy.context.scene != self.scene or bpy.app.driver_namespace.get("vj_osc_bridge") is not self.bridge:
            self.close()  # a replaced runtime must explicitly attach a fresh receiver
            return None
        for _ in range(256):
            try:
                data, _peer = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except OSError:
                self.errors += 1
                break
            try:
                for path, raw in core.parse_osc(data):
                    self.ingest(path, raw)
                self.received += 1
                self.last_packet = time.monotonic()
            except (ValueError, UnicodeError, IndexError):
                self.errors += 1
        now = time.monotonic()
        for index, (raised, frame) in list(self.pulses.items()):
            if now - raised >= 0.15 and (frame != self.scene.frame_current or now - raised >= 0.5):
                self.write(self.controls[index - 1], 0.0)
                del self.pulses[index]
        if bool(self.scene.get(core.CONTROL_KEY, 0) >= 0.5) != self.enabled:
            self.set_enabled(self.scene[core.CONTROL_KEY] >= 0.5)
        self.publish()
        return 0.01

    def publish(self):
        self.scene["qlc_status"] = json.dumps(dict(enabled=self.enabled, port=self.port,
            universe=self.universe, start_address=self.start_address, received=self.received,
            errors=self.errors, fixture_hash=self.contract["hash"]))

    def close(self):
        if self.closed:
            return
        self.set_enabled(False)
        self.closed = True
        if self.bridge is not None and self.bridge.apply == self.guard:
            self.bridge.apply = self.original_apply
        if bpy.app.timers.is_registered(self.tick):
            bpy.app.timers.unregister(self.tick)
        self.sock.close()


def stop():
    old = bpy.app.driver_namespace.pop(KEY, None)
    if old:
        old.close()


def start(contract=None, **options):
    stop()
    if contract is None:
        text = bpy.data.texts.get("qlc_fixture.json")
        if text is None:
            raise ValueError("No embedded qlc_fixture.json; use the exported scene or pass a contract")
        contract = json.loads(text.as_string())
    result = Receiver(contract, **options)
    bpy.app.driver_namespace[KEY] = result
    bpy.app.timers.register(result.tick)
    print(f"QLC+ fixture {contract['model']} r{contract['revision']}: localhost:{result.port}; control released")
    return result


@bpy.app.handlers.persistent
def _on_load(_):
    stop()


for handler in list(bpy.app.handlers.load_pre):
    if getattr(handler, "__module__", "") == __name__ and getattr(handler, "__name__", "") == "_on_load":
        bpy.app.handlers.load_pre.remove(handler)
bpy.app.handlers.load_pre.append(_on_load)
