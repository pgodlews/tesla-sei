# tesla-sei

Read the telemetry that Tesla dashcams embed in their video.

From firmware 2025.44.25, on HW3 and later, Tesla writes one small protobuf
message into the H.264 stream (as an SEI message) for every video frame while
the car is in gear. Each message holds GPS position, speed, heading, gear,
pedal and steering positions, blinkers, brake and Autopilot state. No message
is written while the car is parked.

This package decodes those messages without any dependencies, and times each
one by the frame it belongs to: the MP4's `creation_time` (UTC clip start)
plus the frame's presentation timestamp. That makes it a time base for
datasets built from dashcam frames. Its first use is labelling road
ironwork (drain grates, covers, road studs) for a detector.

The message layout follows `dashcam.proto` in
[teslamotors/dashcam](https://github.com/teslamotors/dashcam). This is an
independent decoder written from that layout, not Tesla's code.

## Install

```bash
uv pip install -e .            # decoder and CLI, standard library only
uv pip install -e '.[video]'   # also decode_frames (PyAV)
```

`ffprobe` (from FFmpeg) must be on the path: it gives each packet's file
offset and presentation time.

## Use

```bash
tesla-sei clip.mp4 --summary   # message count, GPS fixes, top speed, gears
tesla-sei clip.mp4             # one JSON line per message
```

```python
from pathlib import Path
from tesla_sei import read_tesla_telemetry, read_frames

result = read_tesla_telemetry(Path("clip.mp4"))  # GPS samples with UTC times
rows = read_frames(Path("clip.mp4"))  # every message, every field
```

- `read_tesla_telemetry` keeps messages with a GPS fix, as `TelemetrySample`s
  (UTC time, latitude, longitude, speed, seconds into the clip). It reports
  how many it rejected. Speed is made positive, because reversing reports
  negative speed.
- `read_frames` keeps every message and every field, with gear and Autopilot
  state as names.
- `decode_frames(path, start, end)` yields `(seconds, frame)` on the same
  source timestamps, so a frame and its telemetry line up exactly. It falls
  back to decoding from the start for camera files that reject seeks.

## Privacy

Dashcam telemetry records where the car was, including at home. Treat clips
and anything decoded from them as personal data: keep them local, and before
publishing frames or positions, remove the start and end of every drive and
anything near where people live. The CLI's `--summary` prints counts only.
Rear-camera frames show the car's registration plate.

## Development

```bash
uv run --with pytest --with av --with numpy --with-editable . python -m pytest -q -W error
uvx ruff check .
```

Tests build synthetic SEI messages and MP4 files; no footage is needed or
committed.

## Licence

MIT. See `LICENSE`.
