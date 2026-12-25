"""Isolated actual Blender/UDP integration check; no scene scripts auto-run or files saved."""
import json
import pathlib
import socket
import struct
import sys
import time

import bpy

target = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=str(pathlib.Path(target).resolve()), load_ui=False, use_scripts=False)
scene = bpy.context.scene
bridge_module = bpy.data.texts["blender_osc_bridge.py"].as_module()
bridge = bridge_module.start(port=0, register_timer=False)
module = bpy.data.texts["qlc_receiver.py"].as_module()
rx = module.start(port=0, universe=4, start_address=12)
sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
items = {c["key"]: c for c in rx.controls}


def send(channel, raw):
    path = f"/3/dmx/{11 + channel - 1}".encode() + b"\0"
    path += bytes(-len(path) % 4)
    before, deadline = rx.received, time.monotonic() + 1
    sender.sendto(path + b",f\0\0" + struct.pack(">f", raw/255), ("127.0.0.1", rx.port))
    while rx.received == before and time.monotonic() < deadline:
        rx.tick()
        time.sleep(0.001)
    assert rx.received == before + 1, (channel, raw, rx.errors, rx.closed)


checks = []
try:
    original_fog = scene["vj_fog"]
    send(items["vj_fog"]["channel"], 204)
    assert scene["vj_fog"] == original_fog and not rx.enabled
    checks.append("does not take control before gate")
    bridge.hold.add("vj_unrelated")
    send(1, 255)
    bridge.hold.discard("vj_unrelated")
    assert rx.enabled and abs(scene["vj_fog"] - 0.8) < 0.0001
    bridge.apply({"/vj/fog": [0.1]}, "osc")
    bridge.apply({"/vj/fog": [0.2]}, "web")
    assert abs(scene["vj_fog"] - 0.8) < 0.0001
    checks.append("exclusive QLC ownership blocks competing Magic/browser writes")
    send(items["vj_cam"]["channel"], 10)
    assert scene.camera.name == "CAM_10", (scene.camera.name, scene['vj_cam'], rx.enabled, rx.errors, rx.raw)
    send(items["vj_cam"]["channel"], 250)
    assert scene.camera.name == "CAM_10"
    checks.append("camera 10 and reserved camera values")
    trigger = items["vj_meteor"]["channel"]
    send(trigger, 255)
    assert scene["vj_meteor"] == 0
    send(trigger, 0)
    send(trigger, 255)
    assert scene["vj_meteor"] == 1
    index = trigger - 1
    raised, frame = rx.pulses[index]
    rx.pulses[index] = (time.monotonic() - 1, frame)
    rx.tick()
    assert scene["vj_meteor"] == 0
    send(trigger, 255)
    assert scene["vj_meteor"] == 0
    checks.append("triggers require rearm, release automatically and do not repeat")
    bridge.stats["/vj/fog"] = {"v": [0.23]}
    bridge.apply({"/vj/qlc_control": [0]}, "web")
    assert not rx.enabled and abs(scene["vj_fog"] - 0.23) < 0.0001
    assert "vj_unrelated" not in bridge.hold
    send(1, 255)
    assert not rx.enabled
    checks.append("browser release restores latest Magic output without repeated gate stealing")
    send(1, 0)
    send(1, 255)
    assert rx.enabled
    module.stop()
    bridge.apply({"/vj/fog": [0.4]}, "osc")
    assert abs(scene["vj_fog"] - 0.4) < 0.0001
    checks.append("stop restores original bridge and releases ownership")
    print("QLC_SMOKE_PASS " + json.dumps(checks))
finally:
    module.stop()
    bridge.close()
    sender.close()
