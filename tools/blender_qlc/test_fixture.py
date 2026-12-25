import copy
import math
import struct
import unittest
import xml.etree.ElementTree as ET

import fixture as f


def osc(path, value):
    def string(value):
        b = value.encode() + b"\0"
        return b + b"\0" * (-len(b) % 4)
    return string(path) + string(",f") + struct.pack(">f", value)


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.props = {"vj_intensity": dict(min=0, max=2, default=1),
                      "vj_cam": dict(min=0, max=6, default=0),
                      "vj_shock": dict(min=0, max=1.5, default=0, trigger=True)}
        self.contract = f.build_contract(self.props, ["CAM_0", "CAM_10", "CAM_OUT", "CAM_PROOF_SPACE"], "Planet")

    def test_real_camera_inventory_overrides_stale_max_without_exporting_helpers(self):
        camera = next(c for c in self.contract["controls"] if c["key"] == "vj_cam")
        self.assertEqual([x["value"] for x in camera["choices"]], [0, 10])
        self.assertEqual(f.decode(camera, 10)["object"], "CAM_10")
        self.assertIsNone(f.decode(camera, 9))

    def test_append_remove_and_reexport_preserve_addresses(self):
        props = {**self.props, "vj_a_new": dict(min=0, max=1)}
        added = f.build_contract(props, ["CAM_0", "CAM_10"], "Planet", self.contract)
        self.assertEqual([(c["key"], c["channel"]) for c in added["controls"][:-1]],
                         [(c["key"], c["channel"]) for c in self.contract["controls"]])
        del props["vj_shock"]
        removed = f.build_contract(props, ["CAM_0", "CAM_10"], "Planet", added)
        tombstone = next(c for c in removed["controls"] if c["key"] == "vj_shock")
        self.assertFalse(tombstone["active"])
        self.assertIsNone(f.decode(tombstone, 255))
        same = f.build_contract(props, ["CAM_0", "CAM_10"], "Planet", removed)
        self.assertEqual(removed, same)

    def test_range_change_requires_a_new_profile(self):
        props = copy.deepcopy(self.props)
        props["vj_intensity"]["max"] = 4
        with self.assertRaisesRegex(ValueError, "Breaking change"):
            f.build_contract(props, ["CAM_0", "CAM_10"], "Planet", self.contract)

    def test_unbounded_metadata_is_not_silently_exported(self):
        with self.assertRaisesRegex(ValueError, "unbounded"):
            f.build_contract({"vj_unbounded": dict(min=-3e38, max=3e38)}, [], "Bad")

    def test_xml_defaults_and_ownership_channel(self):
        root = ET.fromstring(f.fixture_xml(self.contract))
        channels = root.findall(f"{{{f.NAMESPACE}}}Channel")
        self.assertEqual(channels[0].attrib, {"Name": "QLC Control", "Default": "0"})
        intensity = next(c for c in channels if c.get("Name") == "vj_intensity")
        self.assertEqual(intensity.find(f"{{{f.NAMESPACE}}}Group").text, "Intensity")
        camera = next(c for c in channels if c.get("Name") == "vj_cam")
        caps = camera.findall(f"{{{f.NAMESPACE}}}Capability")
        covered = [v for c in caps for v in range(int(c.get("Min")), int(c.get("Max"))+1)]
        self.assertEqual(covered, list(range(256)))

    def test_changed_contract_cannot_be_used_as_matching_version(self):
        self.contract["controls"][0]["max"] = 42
        with self.assertRaises(ValueError):
            f.fixture_xml(self.contract)

    def test_osc_normalized_float_and_nested_bundle(self):
        packet = osc("/3/dmx/11", 128/255)
        bundle = b"#bundle\0" + bytes(8) + struct.pack(">I", len(packet)) + packet
        self.assertEqual(f.parse_osc(bundle), [("/3/dmx/11", 128)])
        self.assertEqual(f.channel_index("/3/dmx/11", 4, 12, 5), 0)
        self.assertEqual(f.channel_index("/3/dmx/15", 4, 12, 5), 4)
        self.assertIsNone(f.channel_index("/3/dmx/16", 4, 12, 5))
        self.assertIsNone(f.channel_index("/2/dmx/11", 4, 12, 5))

    def test_invalid_network_values_are_rejected(self):
        for value in (math.nan, math.inf, -0.1, 1.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                f.parse_osc(osc("/0/dmx/0", value))
        for packet in (b"", b"#bundle\0", b"#bundle\0" + bytes(8) + struct.pack(">I", 300)):
            with self.subTest(packet=packet), self.assertRaises(ValueError):
                f.parse_osc(packet)


if __name__ == "__main__":
    unittest.main()
