import contextlib
import ctypes
import io
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

import telemetry as t


class CaptureTests(unittest.TestCase):
    def simulate(self, packets, ticks):
        self.now = 0.0

        def wait(seconds):
            self.now += seconds

        return list(t.capture(iter(packets).__next__, ticks / 8, 8, lambda: self.now, wait))

    def test_offsets_and_duplicate_packets(self):
        a = struct.pack("<ifffiiff", 10, .25, .75, 12, 4, 5400, -.5, 144)
        b = struct.pack("<ifffiiff", 11, 0, 1, 12, 3, 5100, -.6, 121)
        self.assertEqual(self.simulate([a, a, a, b, b], 3),
                         [(0, 144, .25, .75), (.25, 121, 0, 1)])

    def test_torn_read(self):
        a = t.PHYSICS.pack(1, .2, .5, 55)
        b = t.PHYSICS.pack(2, 0, 1, 50)
        self.assertEqual(self.simulate([a, b, b, b], 2), [(.125, 50, 0, 1)])

    def test_invalid_packet(self):
        for bad in (float("nan"), -1, 1.1, float("inf")):
            p = t.PHYSICS.pack(1, bad, 0, 70)
            self.assertEqual(self.simulate([p, p], 1), [])

    def test_read_only_handle_cleanup(self):
        api = Mock()
        buf = ctypes.create_string_buffer(t.PHYSICS.pack(5, 1, 0, 90))
        api.OpenFileMappingW.return_value = 81
        api.MapViewOfFile.return_value = ctypes.addressof(buf)
        with patch.object(t.sys, "platform", "win32"), \
                patch.object(ctypes, "WinDLL", create=True, return_value=api):
            with self.assertRaises(KeyboardInterrupt):
                with t.physics_page() as read:
                    self.assertEqual(t.PHYSICS.unpack(read()), (5, 1, 0, 90))
                    raise KeyboardInterrupt
        api.OpenFileMappingW.assert_called_once_with(4, False, r"Local\acpmf_physics")
        api.MapViewOfFile.assert_called_once_with(81, 4, 0, 0, 32)
        api.UnmapViewOfFile.assert_called_once_with(ctypes.addressof(buf))
        api.CloseHandle.assert_called_once_with(81)

    def test_platform_message(self):
        with patch.object(t.sys, "platform", "linux"):
            with self.assertRaisesRegex(RuntimeError, "Windows"):
                with t.physics_page():
                    self.fail("unexpected mapping")


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.csv = Path(tmp.name) / "trace.csv"
        self.svg = self.csv.with_suffix(".svg")

    def command(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return t.main(list(map(str, args)))

    def test_demo_and_chart(self):
        self.assertEqual(self.command("demo", "--out", self.csv), 0)
        data = list(t.load_csv(self.csv))
        self.assertEqual((len(data), data[-1].time_s), (601, 30))
        self.assertEqual(max(r.speed_kmh for r in data), 226)
        svg = ET.parse(self.svg)
        self.assertEqual(len(svg.findall(".//{*}polyline")), 3)
        self.assertIn("SYNTHETIC DEMO", "".join(svg.getroot().itertext()))

    def test_replot(self):
        self.command("demo", "--out", self.csv)
        other = self.svg.with_name("copy.svg")
        self.assertEqual(self.command("plot", self.csv, "--out", other, "--synthetic"), 0)
        self.assertEqual(other.read_bytes(), self.svg.read_bytes())

    def test_no_overwrite(self):
        self.svg.write_bytes(b"keep")
        self.assertEqual(self.command("demo", "--out", self.csv), 1)
        self.assertFalse(self.csv.exists())
        self.assertEqual(self.svg.read_bytes(), b"keep")

    def test_bad_rows(self):
        for row in ("1,nan,0,1", "1,20,1,-1", "2,20,0", "0,10,1,1", "1,10,1,2"):
            self.csv.write_text("time_s,speed_kmh,throttle,brake\n0,0,0,0\n" + row)
            with self.assertRaisesRegex(ValueError, "line 3"):
                list(t.load_csv(self.csv))

    def test_bad_header(self):
        self.csv.write_text("time,speed,throttle,brake\n")
        self.assertEqual(self.command("plot", self.csv), 1)
        self.assertFalse(self.svg.exists())

    def test_short_recording(self):
        self.csv.write_text("time_s,speed_kmh,throttle,brake\n0,0,0,0\n")
        self.assertEqual(self.command("plot", self.csv), 1)
        self.assertFalse(self.svg.exists())

    def test_brief_peak_survives_downsampling(self):
        rows = [t.Sample(i / 100, 25, 0, float(i == 117)) for i in range(6000)]
        brake = ET.fromstring(t.render(rows)).findall(".//{*}polyline")[2]
        self.assertIn(",426.00", brake.attrib["points"])


if __name__ == "__main__":
    unittest.main()
