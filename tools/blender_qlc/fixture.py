"""Portable QLC+ fixture contract, XML exporter and OSC channel decoder (stdlib only)."""
import hashlib
import json
import math
import re
import struct
import xml.etree.ElementTree as ET

NAMESPACE = "http://www.qlcplus.org/FixtureDefinition"
CONTROL_KEY = "vj_qlc_control"
FORMAT_VERSION = 1


def address(key):
    return "/" + key.replace("_", "/", 1)


def digest(contract):
    data = {k: v for k, v in contract.items() if k not in ("hash", "source", "revision")}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def build_contract(properties, cameras, model, previous=None):
    """Preserve existing channel slots; append additions; retain removed slots as inactive."""
    controls = []
    for key, data in sorted(properties.items()):
        if not key.startswith("vj_") or key == CONTROL_KEY:
            continue
        lo, hi = float(data["min"]), float(data["max"])
        default = float(data.get("default", 0))
        if not all(math.isfinite(v) for v in (lo, hi, default)) or not lo < hi:
            raise ValueError(f"{key}: a finite increasing range is required")
        if max(abs(lo), abs(hi)) > 1e12:
            raise ValueError(f"{key}: unbounded Blender range; annotate min/max first")
        item = dict(key=key, label=key[3:].replace("_", " ").title(), min=lo, max=hi,
                    default=min(hi, max(lo, default)), kind="trigger" if data.get("trigger") else "continuous",
                    active=True, osc=address(key))
        if key == "vj_cam":
            choices = [{"value": int(name[4:]), "label": name, "object": name}
                       for name in cameras if re.fullmatch(r"CAM_\d+", name)]
            choices.sort(key=lambda c: c["value"])
            if not choices or any(c["value"] > 255 for c in choices):
                raise ValueError("vj_cam needs numbered cameras within 0..255")
            item.update(kind="enum", choices=choices, min=0, max=max(c["value"] for c in choices))
            if default not in {c["value"] for c in choices}:
                item["default"] = choices[0]["value"]
        controls.append(item)
    if not controls:
        raise ValueError("No exposed vj_* controls found")
    incoming = {c["key"]: c for c in controls}
    ordered = []
    if previous:
        validate_contract(previous)
        if previous["model"] != model:
            raise ValueError("Existing contract belongs to a different model")
        for old in previous["controls"]:
            new = incoming.pop(old["key"], None)
            if new:
                for field in ("kind", "min", "max"):
                    # Adding numbered cameras preserves each existing DMX value.
                    if field == "max" and new["kind"] == "enum":
                        continue
                    if old[field] != new[field]:
                        raise ValueError(f"Breaking change to {old['key']} {field}; export to a new profile directory")
                if old["kind"] == "enum":
                    existing = {c["value"]: c["object"] for c in new["choices"]}
                    if any(existing.get(c["value"]) != c["object"] for c in old["choices"]):
                        raise ValueError(f"Breaking camera remap for {old['key']}")
                ordered.append(new)
            else:
                ordered.append({**old, "active": False})
    # Human-friendly first layout, with subsequent additions always appended.
    priority = ["vj_intensity", "vj_cam", "vj_cam_speed", "vj_night", "vj_fog", "vj_shock", "vj_meteor"]
    ordered += sorted(incoming.values(), key=lambda c: (priority.index(c["key"]) if c["key"] in priority else 999, c["key"]))
    for index, c in enumerate(ordered, 2):  # slot 1 is explicit ownership, never a scene parameter
        c["channel"] = index
    contract = dict(format=FORMAT_VERSION, model=model, manufacturer="Blender", controls=ordered,
                    revision=previous["revision"] if previous else 1)
    if len(ordered) > 511:
        raise ValueError("Fixture exceeds one 512-channel universe")
    contract["hash"] = digest(contract)
    if previous and contract["hash"] != previous["hash"]:
        contract["revision"] += 1
    validate_contract(contract)
    return contract


def validate_contract(c):
    if c.get("format") != FORMAT_VERSION or c.get("hash") != digest(c):
        raise ValueError("Unsupported or modified fixture contract; regenerate it")
    keys = [x["key"] for x in c["controls"]]
    if len(keys) != len(set(keys)) or not 1 <= len(keys) <= 511:
        raise ValueError("Duplicate controls or invalid fixture size")
    for n, item in enumerate(c["controls"], 2):
        if item["channel"] != n or item["kind"] not in ("continuous", "trigger", "enum"):
            raise ValueError("Invalid channel layout")


def default_byte(c):
    if c["kind"] == "trigger" or not c["active"]:
        return 0
    if c["kind"] == "enum":
        return int(c["default"])
    return round(255 * (c["default"] - c["min"]) / (c["max"] - c["min"]))


def decode(c, raw):
    if not c["active"]:
        return None
    if c["kind"] == "enum":
        return next((x for x in c["choices"] if x["value"] == raw), None)
    if c["kind"] == "trigger":
        return min(1.0, c["max"]) if raw >= 128 else 0.0
    return c["min"] + raw / 255 * (c["max"] - c["min"])


def fixture_xml(contract):
    validate_contract(contract)
    ET.register_namespace("", NAMESPACE)
    def sub(parent, name, text=None, **attrs):
        el = ET.SubElement(parent, "{" + NAMESPACE + "}" + name, {k: str(v) for k, v in attrs.items()})
        el.text = text
        return el
    root = ET.Element("{" + NAMESPACE + "}FixtureDefinition")
    creator = sub(root, "Creator")
    sub(creator, "Name", "Blender fixture exporter")
    sub(creator, "Version", "1.0")
    sub(creator, "Author", "MMV Skills")
    sub(root, "Manufacturer", contract["manufacturer"])
    sub(root, "Model", f"{contract['model']} r{contract['revision']}")
    sub(root, "Type", "Other")
    gate = sub(root, "Channel", Name="QLC Control", Default=0)
    sub(gate, "Group", "Maintenance", Byte=0)
    sub(gate, "Capability", "Release QLC control", Min=0, Max=127)
    sub(gate, "Capability", "Take QLC control", Min=128, Max=255)
    for c in contract["controls"]:
        ch = sub(root, "Channel", Name=c["key"], Default=default_byte(c))
        sub(ch, "Group", "Intensity" if c["key"] == "vj_intensity" else "Effect", Byte=0)
        if not c["active"]:
            sub(ch, "Capability", "Reserved - removed control", Min=0, Max=255)
        elif c["kind"] == "enum":
            choices = {x["value"]: x["label"] for x in c["choices"]}
            # Compact reserved intervals; camera IDs remain exact bytes when new cameras are added.
            start = 0
            while start < 256:
                label = choices.get(start, "Reserved - no change")
                end = start
                while end < 255 and choices.get(end + 1, "Reserved - no change") == label:
                    end += 1
                sub(ch, "Capability", label, Min=start, Max=end)
                start = end + 1
        elif c["kind"] == "trigger":
            sub(ch, "Capability", "Idle / rearm", Min=0, Max=127)
            sub(ch, "Capability", "Fire once", Min=128, Max=255)
        else:
            sub(ch, "Capability", f"{c['label']}: {c['min']:g} to {c['max']:g}", Min=0, Max=255)
    mode = sub(root, "Mode", Name=f"Full {len(contract['controls']) + 1}ch")
    sub(mode, "Channel", "QLC Control", Number=0)
    for c in contract["controls"]:
        sub(mode, "Channel", c["key"], Number=c["channel"] - 1)
    ET.indent(root, space=" ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE FixtureDefinition>\n' + ET.tostring(root, encoding="unicode") + "\n"


def parse_osc(data, depth=0):
    """Only the standard QLC+ scalar OSC format and bounded nested bundles."""
    if depth > 8 or len(data) > 65535:
        raise ValueError("Invalid OSC packet")
    if data.startswith(b"#bundle\0"):
        if len(data) < 16:
            raise ValueError("Truncated OSC bundle")
        offset, result = 16, []
        while offset < len(data):
            if offset + 4 > len(data):
                raise ValueError("Truncated bundle length")
            length = struct.unpack_from(">I", data, offset)[0]
            offset += 4
            if not length or offset + length > len(data):
                raise ValueError("Invalid bundle element length")
            result.extend(parse_osc(data[offset:offset + length], depth + 1))
            offset += length
        return result
    def string(offset):
        end = data.index(b"\0", offset)
        return data[offset:end].decode("utf-8"), (end + 4) & ~3
    path, offset = string(0)
    tags, offset = string(offset)
    if tags != ",f" or offset + 4 != len(data):
        raise ValueError("Expected one normalized OSC float")
    value = struct.unpack_from(">f", data, offset)[0]
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Expected a finite value in 0..1")
    return [(path, round(value * 255))]


def channel_index(path, universe, start_address, count):
    match = re.fullmatch(r"/(\d+)/dmx/(\d+)", path)
    if not match or int(match[1]) != universe - 1:
        return None
    index = int(match[2]) - (start_address - 1)
    return index if 0 <= index < count else None
