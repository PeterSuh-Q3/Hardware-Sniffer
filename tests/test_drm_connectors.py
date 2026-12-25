import unittest
from Scripts.platforms.linux import LinuxHardwareInfo


class DrmConnectorTests(unittest.TestCase):
    def test_connector_names(self):
        for raw, expected in (("card0-HDMI-A-1", "HDMI"), ("card1-DVI-D-2", "DVI"),
                              ("card0-DP-1", "DP"), ("card0-eDP-1", "eDP"),
                              ("card0-Unknown-1", "Uninitialized")):
            with self.subTest(raw=raw):
                self.assertEqual(LinuxHardwareInfo.connector_type(raw), expected)
