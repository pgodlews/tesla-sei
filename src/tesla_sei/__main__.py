"""Print a Tesla clip's SEI telemetry as JSON Lines, or a one-line summary.

Usage: tesla-sei CLIP.mp4 [--summary]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tesla_sei.sei import read_frames


def summarise(rows: list[dict]) -> dict:
    """Counts a reader can check before trusting a clip's positions."""
    fixed = [r for r in rows if r.get("latitude_deg") or r.get("longitude_deg")]
    speeds = [abs(r["vehicle_speed_mps"]) for r in rows if "vehicle_speed_mps" in r]
    return {
        "messages": len(rows),
        "with_gps_fix": len(fixed),
        "max_speed_mps": round(max(speeds), 2) if speeds else None,
        "gears": sorted({str(r.get("gear_state", "park")) for r in rows}),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("clip", type=Path)
    parser.add_argument(
        "--summary", action="store_true", help="counts only, no positions"
    )
    args = parser.parse_args(argv)
    rows = read_frames(args.clip)
    if args.summary:
        print(json.dumps(summarise(rows)))
    else:
        for row in rows:
            print(json.dumps(row))


if __name__ == "__main__":
    main()
