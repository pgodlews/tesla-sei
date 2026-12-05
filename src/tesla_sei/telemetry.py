"""Timed GPS samples read from a dashcam clip."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TelemetrySample:
    recorded_utc: datetime
    latitude: float
    longitude: float
    speed_mps: float | None
    playback_seconds: float | None


@dataclass(frozen=True)
class TelemetryResult:
    samples: tuple[TelemetrySample, ...]
    rejected_samples: int
    source: str = "tesla_sei"

    @property
    def location_source(self) -> str:
        """Label for positions from this result: the car's GPS, not an object's."""
        return {"tesla_sei": "tesla_camera_gps"}.get(self.source, "camera_gps")
