import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import HardwareSniffer
from Scripts.platforms.linux import LinuxHardwareInfo

class LinuxIntegration(unittest.TestCase):
    def test_report_passes_real_opcore_validator(self):
        path = os.environ.get('OPCORE_DIR')
        if not path:
            self.skipTest('Set OPCORE_DIR to an OpCore-Simplify checkout')
        spec = importlib.util.spec_from_file_location('opcore_validator', Path(path) / 'Scripts/report_validator.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        collector = LinuxHardwareInfo(False)
        collector.result = {}
        data = {
            'pci_devices': None,
            'motherboard': {'Name': 'TEST PC', 'Chipset': 'Unknown', 'Platform': 'Unknown'},
            'bios': {'Firmware Type': 'UEFI', 'Secure Boot': 'Unknown'},
            'cpu': {'Manufacturer': 'Intel', 'Processor Name': 'Intel Core i5', 'Codename': 'Unknown', 'Core Count': '4', 'CPU Count': '1', 'SIMD Features': 'SSE4.2'},
            'gpu': {'Intel GPU': {'Manufacturer': 'Intel', 'Codename': 'Unknown', 'Device Type': 'Unknown', 'Device ID': '8086-1234'}},
            'network': {}, 'usb_controllers': {}, 'input': {}, 'storage_controllers': {},
            'monitor': {}, 'sound': {}, 'biometric': {}, 'bluetooth': {}, 'sd_controller': {}, 'system_devices': {},
        }
        with patch('Scripts.platforms.linux.shutil.which', return_value='/bin/tool'), patch('Scripts.platforms.linux.time.sleep'):
            for method, value in data.items():
                setattr(collector, method, lambda value=value: value)
            collector.hardware_collector()
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / 'Report.json'
            report.write_text(json.dumps(collector.result))
            valid, errors, warnings, cleaned = module.ReportValidator().validate_report(str(report))
            self.assertTrue(valid, errors)
            self.assertEqual(cleaned['BIOS']['Secure Boot'], 'Unknown')
            self.assertEqual(cleaned['Motherboard']['Platform'], 'Unknown')

    def test_dump_preserves_existing_on_missing_dsdt_and_copies_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            source = d / 'tables'; source.mkdir()
            output = d / 'out'; output.mkdir()
            previous = output / 'ACPI'; previous.mkdir()
            (previous / 'old.aml').write_bytes(b'old')
            original_isdir = os.path.isdir
            original_listdir = os.listdir
            original_open = open
            def redirect(path):
                path = os.fspath(path)
                return str(source) + path[len('/sys/firmware/acpi/tables'):] if path.startswith('/sys/firmware/acpi/tables') else path
            def fake_open(path, *args, **kwargs):
                return original_open(redirect(path), *args, **kwargs)
            def fake_isdir(path): return original_isdir(redirect(path))
            def fake_isfile(path): return os.path.isfile_original(redirect(path))
            def fake_listdir(path): return original_listdir(redirect(path))
            os.path.isfile_original = os.path.isfile
            try:
                with patch.object(HardwareSniffer, 'os_name', 'Linux'), patch('builtins.open', fake_open), patch('os.path.isdir', fake_isdir), patch('os.path.isfile', fake_isfile), patch('os.listdir', fake_listdir):
                    h = HardwareSniffer.HardwareSniffer(str(output), False)
                    (source / 'SSDT1').write_bytes(b'SSDTdata')
                    with self.assertRaises(RuntimeError): h.dump_acpi_tables()
                    self.assertEqual((previous / 'old.aml').read_bytes(), b'old')
                    (source / 'DSDT').write_bytes(b'DSDT' + (36).to_bytes(4, 'little') + bytes(28))
                    h.dump_acpi_tables()
                    self.assertEqual((previous / 'DSDT.aml').read_bytes(), b'DSDT' + (36).to_bytes(4, 'little') + bytes(28))
                    self.assertEqual((previous / 'SSDT1.aml').read_bytes(), b'SSDTdata')
            finally:
                del os.path.isfile_original

    def test_driverless_gpu_and_network(self):
        h = LinuxHardwareInfo(False)
        h.devices_by_class = {
            'VGA compatible controller': [{'Name': 'Intel display', 'Device ID': '8086-1234', 'Bus Type': 'PCI', 'Device Path': '0000:00:02.0'}],
            'Network controller': [{'Name': 'WiFi', 'Device ID': '8086-4321', 'Bus Type': 'PCI', 'Device Path': '0000:00:03.0'}],
        }
        with patch('Scripts.platforms.linux.os.path.exists', return_value=False):
            gpu = h.gpu()
            network = h.network()
            h.result = {'GPU': gpu}
            self.assertEqual(h.monitor(), {})
        self.assertEqual(gpu['Intel display']['Device ID'], '8086-1234')
        self.assertEqual(network['WiFi']['Device ID'], '8086-4321')

    def test_secure_boot_binary_and_unknown(self):
        import io
        h = LinuxHardwareInfo(False)
        h.devices_by_class = {}
        with patch('Scripts.platforms.linux.os.path.exists', return_value=True), patch.object(h.utils, 'read_file', return_value=None):
            with patch('builtins.open', return_value=io.BytesIO(bytes([7, 0, 0, 0, 1]))):
                self.assertEqual(h.bios()['Secure Boot'], 'Enabled')
            with patch('builtins.open', side_effect=PermissionError()):
                self.assertEqual(h.bios()['Secure Boot'], 'Unknown')

    def test_missing_tools_are_reported(self):
        h = LinuxHardwareInfo(False)
        with patch('Scripts.platforms.linux.shutil.which', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'pciutils usbutils'):
                h.hardware_collector()

if __name__ == '__main__': unittest.main()
