# Notes for coding agents

This package decodes Tesla dashcam SEI telemetry. It is meant for public
release alongside a road-ironwork model, so keep it small, dependency-free in
its core, and free of anything personal.

## Hard rules

- **Never commit footage or telemetry:** no video, decoded JSON Lines or CSV,
  GPS tracks, or local storage paths. Tests use synthetic messages only.
- **No real positions anywhere:** not in tests, docs, examples or commit
  messages. Synthetic test positions must not point at anyone's home.
- **The core stays standard-library only.** PyAV is an optional extra for
  `decode_frames`.
- **Keep source timestamps (PTS) as the time base;** never derive times from
  re-encoded playback.

## Checks

```bash
uv run --with pytest --with av --with numpy --with-editable . python -m pytest -q -W error
uvx ruff check .
```

Run both before every commit. Warnings are errors in tests. Run `ruff format`
only on files you wrote.

## Origin

The decoder was first written inside RoadLens (private history) and moved
here on 12 November 2026 with a fresh history. The field layout follows
`dashcam.proto` in github.com/teslamotors/dashcam.
