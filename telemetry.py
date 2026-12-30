"""Read selected Assetto Corsa channels, create CSV files and draw SVG charts."""
import argparse
import csv
import ctypes
import math
import struct
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from chart import render

# Read only the packet id, gas, brake and speed from the physics page.
PHYSICS = struct.Struct("<iff16xf")
PAGE_NAME = r"Local\acpmf_physics"


class Sample(NamedTuple):
    time_s: float
    speed_kmh: float
    throttle: float
    brake: float

    def valid(self):
        return (all(map(math.isfinite, self)) and self.time_s >= 0
                and 0 <= self.speed_kmh <= 2000
                and 0 <= self.throttle <= 1 and 0 <= self.brake <= 1)


@contextmanager
def physics_page():
    """Open an existing page read-only. Never create a mapping if AC is absent."""
    if sys.platform != "win32":
        raise RuntimeError("Recording requires Windows. Try the demo command instead.")
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_mapping = kernel.OpenFileMappingW
    open_mapping.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    open_mapping.restype = w.HANDLE
    map_view = kernel.MapViewOfFile
    map_view.argtypes = [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, ctypes.c_size_t]
    map_view.restype = ctypes.c_void_p
    kernel.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    kernel.UnmapViewOfFile.restype = w.BOOL
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.CloseHandle.restype = w.BOOL
    read_access = 0x0004  # FILE_MAP_READ
    handle = open_mapping(read_access, False, PAGE_NAME)
    if not handle:
        code = ctypes.get_last_error()
        if code == 2:
            raise RuntimeError("Start a driving session in Assetto Corsa, then retry.")
        raise ctypes.WinError(code)
    try:
        address = map_view(handle, read_access, 0, 0, PHYSICS.size)
        if not address:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield lambda: ctypes.string_at(address, PHYSICS.size)
        finally:
            kernel.UnmapViewOfFile(address)
    finally:
        kernel.CloseHandle(handle)


def capture(read, seconds, hz, clock=time.perf_counter, sleep=time.sleep):
    """Poll on a wall clock, dropping duplicate and unstable snapshots."""
    start = due = clock()
    previous = None
    while True:
        now = clock()
        if now - start >= seconds:
            return
        if now < due:
            sleep(min(due, start + seconds) - now)
            continue
        due += (1 + int((now - due) * hz)) / hz
        raw = read()
        packet, throttle, brake, speed = PHYSICS.unpack(raw)
        if packet == previous or raw != read():
            continue
        sample = Sample(now - start, speed, throttle, brake)
        if sample.valid():
            previous = packet
            yield sample


def demo():
    """An invented 30-second trace with three braking zones."""
    # Time, speed in km/h, fraction of throttle, fraction of brake.
    keys = [
        (0, 106, .64, 0), (1, 126, 1, 0), (4.8, 201, 1, 0),
        (5.1, 204, 0, 0), (5.4, 195, 0, .95), (6.6, 125, 0, .78),
        (7.4, 96, 0, .12), (7.8, 93, .12, 0), (8.5, 99, .56, 0),
        (10, 124, 1, 0), (13.8, 191, 1, 0), (14.2, 194, 0, 0),
        (14.5, 186, 0, .72), (15.2, 148, 0, .52), (16, 133, 0, 0),
        (16.6, 134, .57, 0), (17.2, 142, .46, 0), (18.2, 156, 1, 0),
        (22.5, 224, 1, 0), (22.8, 226, 0, 0), (23.2, 214, 0, 1),
        (24.5, 137, 0, .88), (25.5, 91, 0, .46), (26.1, 79, 0, 0),
        (26.8, 81, .33, 0), (27.5, 90, .64, 0), (28.8, 115, 1, 0),
        (30, 144, 1, 0),
    ]
    for a, b in zip(keys, keys[1:]):
        for i in range(round(20 * a[0]), round(20 * b[0])):
            t = i / 20
            u = (t - a[0]) / (b[0] - a[0])
            smooth = u * u * (3 - 2 * u)
            yield Sample(t, *(x + (y - x) * w
                              for x, y, w in zip(a[1:], b[1:], (u, smooth, smooth))))
    yield Sample(*keys[-1])


def load_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, []) != list(Sample._fields):
            raise ValueError("Expected header: " + ",".join(Sample._fields))
        previous = -1
        for line, row in enumerate(rows, 2):
            try:
                sample = Sample(*map(float, row))
            except (TypeError, ValueError):
                raise ValueError(f"Expected four numbers on line {line}.") from None
            if not sample.valid() or sample.time_s <= previous:
                raise ValueError(f"Invalid value or non-increasing time on line {line}.")
            previous = sample.time_s
            yield sample


def save_csv(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(Sample._fields)
        try:
            for i, row in enumerate(samples):
                writer.writerow([f"{value:.6f}" for value in row])
                if i % 100 == 0:
                    stream.flush()
        except KeyboardInterrupt:
            print("Recording stopped. Keeping the samples already written.")
    print(f"CSV  {path}")


def plot(source, target, synthetic=False):
    data = list(load_csv(source))
    if len(data) < 2:
        raise ValueError("Need two distinct samples. Check that the session is running.")
    svg = render(data, synthetic)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(svg)
    print(f"SVG  {target}  ({len(data)} samples)")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    for name in ("demo", "record"):
        sub = modes.add_parser(name, help="Create synthetic data" if name == "demo"
                               else "Capture an active Windows session")
        sub.add_argument("--out", type=Path, help="Destination CSV (also creates an SVG)")
        if name == "record":
            sub.add_argument("--seconds", type=float, default=30)
            sub.add_argument("--hz", type=int, default=50)
    sub = modes.add_parser("plot", help="Draw a chart from an existing CSV")
    sub.add_argument("csv", type=Path)
    sub.add_argument("--out", type=Path, help="Destination SVG")
    sub.add_argument("--synthetic", action="store_true", help="Mark chart as synthetic")
    args = cli.parse_args(argv)
    try:
        if args.mode == "plot":
            target = args.out or args.csv.with_suffix(".svg")
            if target.suffix.lower() != ".svg":
                cli.error("Use an .svg output file for plot.")
            plot(args.csv, target, args.synthetic)
            return 0
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        csv_path = args.out or Path("recordings", f"{args.mode}-{stamp}.csv")
        if csv_path.suffix.lower() != ".csv":
            cli.error("Use a .csv output file.")
        svg_path = csv_path.with_suffix(".svg")
        if csv_path.exists() or svg_path.exists():
            raise FileExistsError("Output already exists. Choose another --out filename.")
        if args.mode == "demo":
            save_csv(csv_path, demo())
        else:
            if not (0 < args.seconds <= 3600 and 1 <= args.hz <= 100):
                cli.error("Choose 0 < seconds <= 3600 and 1 <= hz <= 100.")
            with physics_page() as read:
                print(f"Recording for {args.seconds:g} s. Press Ctrl+C to finish early.")
                save_csv(csv_path, capture(read, args.seconds, args.hz))
        plot(csv_path, svg_path, args.mode == "demo")
        return 0
    except (OSError, RuntimeError, ValueError, csv.Error) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
