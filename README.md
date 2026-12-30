# SimTelemetry-Toolkit

Record speed, throttle and brake from Assetto Corsa on Windows. Save the samples to CSV and open the matching SVG in a browser to see where you lifted, braked and accelerated.

![Synthetic 30-second example with three braking zones, speed in blue, throttle in green and brake in orange](examples/demo.svg)

[Example CSV](examples/demo.csv) · [Full-size chart](examples/demo.svg) · [MIT license](LICENSE)

## Try it without the game

Use Python 3.10 or newer. The toolkit only uses the Python standard library.
Download the repository, extract it and open a terminal in its root directory.
On Windows you can use `py -3` in place of `python`.

```sh
python telemetry.py demo
```

Open the SVG printed in the terminal. The demo generates 601 synthetic samples over 30 seconds. At about 23 seconds, look at how the last brake application lines up with the drop in speed.

## Record on Windows

Start a driving session in the original Assetto Corsa and run this command on the same PC.

```sh
python telemetry.py record --seconds 60 --hz 50 --out recordings/run-01.csv
```

The command creates a CSV and a matching SVG. Press Ctrl+C to finish early. Omit `--out` for timestamped files. Existing files are never overwritten. Choose a duration up to 3,600 seconds and a polling rate from 1 to 100 Hz.

To draw a new chart from a CSV:

```sh
python telemetry.py plot recordings/run-01.csv --out recordings/review.svg
```

## Data and limits

| Field | Meaning |
| --- | --- |
| `time_s` | Elapsed wall-clock seconds, strictly increasing |
| `speed_kmh` | Speed in km/h, accepted range 0 to 2,000 |
| `throttle` | Accelerator input, 0 to 1 |
| `brake` | Brake input, 0 to 1 |

The reader opens the existing `Local\acpmf_physics` mapping with read-only access. It writes only the four columns above to local files. It makes no network requests.

Polling is best effort. Duplicate packet IDs, unstable snapshots and invalid values are skipped. Pauses can leave gaps in the timestamps. The chart joins adjacent samples across gaps. The reader does not distinguish replays from live sessions. A chart requires at least two valid samples.

If the mapping is unavailable, enter a driving session and retry. The demo and CSV plotting work on other platforms. Live capture is experimental. The automated tests exercise simulated packets and a mocked Windows mapping. In-game verification on Windows is still pending.

## Run the tests

```sh
python -m unittest -v
```

This is an independent community utility for the original Assetto Corsa.
