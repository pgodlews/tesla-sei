"""Video probing and frame decoding on the clip's own presentation timestamps."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any


def probe_video(video_path: Path) -> dict[str, Any]:
    """Size, duration, frame rate and creation time of the first video stream."""
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate:format=duration:format_tags=creation_time",
            "-of",
            "json",
            str(video_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(completed.stdout)
    stream = data["streams"][0]
    numerator, denominator = stream["r_frame_rate"].split("/")
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "duration": float(data["format"]["duration"]),
        "fps": float(numerator) / float(denominator),
        "creation_time": data["format"].get("tags", {}).get("creation_time"),
    }


def decode_frames(source: Path, start: float, end: float) -> Iterator:
    """(seconds, av.VideoFrame) for frames in [start, end), timed by source PTS.

    Times come from the file's presentation timestamps, never from a
    re-encoded copy, so they line up with the SEI samples. Needs PyAV
    (``pip install tesla-sei[video]``).
    """
    import av

    with av.open(str(source)) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        origin = stream.start_time or 0
        if start > 0:
            try:
                container.seek(int(start / stream.time_base) + origin, stream=stream)
            except av.error.FFmpegError:
                # Some Tesla camera files reject seeks; decoding from the
                # start is slower but finds the same frames.
                container.seek(origin, stream=stream, any_frame=True)
        previous = None
        for frame in container.decode(stream):
            if frame.pts is None:
                raise ValueError("Source frame has no presentation timestamp")
            seconds = float((frame.pts - origin) * stream.time_base)
            if seconds < start - 1e-6:
                continue
            if seconds >= end:
                break
            if previous is not None and seconds <= previous:
                raise ValueError("Source presentation timestamps are not increasing")
            previous = seconds
            yield seconds, frame
