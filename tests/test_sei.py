import struct
from datetime import UTC, datetime, timedelta

import pytest

from tesla_sei import sei as tesla


def varint(value):
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def sei_message(lat, lon, speed, heading=90.0, gear=1, seq=7):
    """SeiMetadata protobuf bytes, encoded field by field as in dashcam.proto."""
    return b"".join(
        [
            varint(1 << 3) + varint(1),
            varint(2 << 3) + varint(gear),
            varint(3 << 3) + varint(seq),
            varint(4 << 3 | 5) + struct.pack("<f", speed),
            varint(11 << 3 | 1) + struct.pack("<d", lat),
            varint(12 << 3 | 1) + struct.pack("<d", lon),
            varint(13 << 3 | 1) + struct.pack("<d", heading),
            # An unknown length-delimited field must be skipped, not fatal.
            varint(99 << 3 | 2) + varint(3) + b"abc",
        ]
    )


def escape(data):
    """Insert H.264 emulation-prevention bytes."""
    out, zeros = bytearray(), 0
    for byte in data:
        if zeros >= 2 and byte <= 3:
            out.append(3)
            zeros = 0
        out.append(byte)
        zeros = zeros + 1 if byte == 0 else 0
    return bytes(out)


def sei_nal(message):
    body = b"\x42" * 3 + b"\x69" + message
    return bytes([0x06, 0x05, len(body)]) + escape(body) + b"\x80"


def test_decode_sei_metadata_reads_tesla_fields():
    decoded = tesla.decode_sei_metadata(sei_message(51.5, -0.12, 6.5))
    assert decoded["latitude_deg"] == 51.5
    assert decoded["longitude_deg"] == -0.12
    assert decoded["vehicle_speed_mps"] == pytest.approx(6.5)
    assert decoded["gear_state"] == 1
    assert decoded["frame_seq_no"] == 7
    with pytest.raises(ValueError, match="Truncated"):
        tesla.decode_sei_metadata(sei_message(51.5, -0.12, 6.5)[:-5])


@pytest.mark.parametrize("wire,value", [(0, varint(53)), (2, varint(1) + b"x")])
def test_decode_sei_metadata_rejects_wrong_latitude_wire_type(wire, value):
    with pytest.raises(ValueError, match="wire type"):
        tesla.decode_sei_metadata(varint(11 << 3 | wire) + value)


def sei_header_value(value):
    return b"\xff" * (value // 255) + bytes([value % 255])


def test_sei_payload_finds_tesla_after_another_message(tmp_path):
    message = sei_message(51.5, -0.12, 6.5)
    body = b"\x42" * 3 + b"\x69" + message
    other = sei_header_value(260) + sei_header_value(300) + b"x" * 300
    nal = b"\x06" + escape(other + b"\x05" + sei_header_value(len(body)) + body)
    nal += b"\x80"
    assert tesla.sei_payload(nal) == message
    clip = tmp_path / "clip.mp4"
    data = struct.pack(">I", len(nal)) + nal
    clip.write_bytes(struct.pack(">I4s", 8 + len(data), b"mdat") + data)
    assert list(tesla.iter_sei(clip)) == [(8, tesla.decode_sei_metadata(message))]


def test_sei_payload_uses_declared_size_and_stops_at_trailing_bits():
    message = sei_message(51.5, -0.12, 6.5)
    body = b"\x42" * 260 + b"\x69" + message
    header = b"\x05" + sei_header_value(len(body))
    assert (
        tesla.sei_payload(b"\x06" + escape(header + body + b"\x01\x02xx\x80"))
        == message
    )
    assert tesla.sei_payload(b"\x06\x80") is None


@pytest.mark.parametrize("header", [b"\x05\xff", b"\xff", b"\x05\xff\x10"])
def test_sei_payload_rejects_truncated_or_overstated_size(header):
    assert tesla.sei_payload(b"\x06" + header + b"\x42\x69\x08\x01\x80") is None


def test_iter_sei_reads_each_tesla_message_before_trailing_bits(tmp_path):
    messages = [sei_message(51.5, -0.12, 6.5, seq=seq) for seq in (1, 2)]
    payloads = [b"\x42\x69" + message for message in messages]
    body = b"".join(b"\x05" + sei_header_value(len(p)) + p for p in payloads)
    nal = b"\x06" + escape(body + b"\x80\x00\x00")
    clip = tmp_path / "clip.mp4"
    data = struct.pack(">I", len(nal)) + nal
    clip.write_bytes(struct.pack(">I4s", 8 + len(data), b"mdat") + data)
    assert [meta["frame_seq_no"] for _, meta in tesla.iter_sei(clip)] == [1, 2]


@pytest.mark.parametrize(
    "data",
    [
        struct.pack(">I4s", 32, b"mdat") + b"\x00\x00\x00\x02\x06",
        struct.pack(">I4s", 1, b"mdat") + b"\x00\x00",
        struct.pack(">I4s", 12, b"mdat") + b"\x00\x00\x00\x02",
        struct.pack(">I4s", 10, b"mdat") + b"\x00\x00",
    ],
)
def test_iter_sei_rejects_truncated_mdat_as_value_error(tmp_path, data):
    clip = tmp_path / "truncated.mp4"
    clip.write_bytes(data)
    with pytest.raises(ValueError, match="MP4|NAL"):
        list(tesla.iter_sei(clip))


def test_sei_payload_removes_emulation_prevention_bytes():
    # Zero latitude bytes force 00 00 0x sequences that H.264 must escape.
    message = sei_message(0.0, -0.12, 0.0)
    nal = sei_nal(message)
    assert b"\x00\x00\x03" in nal
    assert tesla.sei_payload(nal) == message
    assert tesla.sei_payload(b"\x65\x88\x84\x00") is None  # a picture slice


def write_clip(path, messages):
    """Minimal MP4: ftyp plus an mdat of length-prefixed SEI and slice NALs."""
    units, offsets = [], []
    position = 8 + 16 + 8  # ftyp (16 bytes) then the mdat header
    for message in messages:
        for nal in (sei_nal(message), b"\x65\x88\x84\x21\x00"):
            if nal[0] == 0x06:
                offsets.append(position)
            units.append(struct.pack(">I", len(nal)) + nal)
            position += 4 + len(nal)
    mdat = b"".join(units)
    path.write_bytes(
        struct.pack(">I4s", 16, b"ftyp")
        + b"isom\x00\x00\x00\x00"
        + struct.pack(">I4s", 8, b"free")
        + struct.pack(">I4s", 8 + len(mdat), b"mdat")
        + mdat
    )
    return offsets


def test_read_tesla_telemetry_times_each_frame(tmp_path, monkeypatch):
    clip = tmp_path / "2026-01-01_12-00-00-front.mp4"
    offsets = write_clip(
        clip,
        [
            sei_message(51.5, -0.12, 6.0),
            sei_message(0.0, 0.0, 6.0),  # no GPS fix yet
            sei_message(51.5001, -0.1201, -0.04),  # reversing / standstill
        ],
    )
    monkeypatch.setattr(
        tesla,
        "probe_video",
        lambda path: {"creation_time": "2026-01-01T12:00:00.000000Z"},
    )
    monkeypatch.setattr(
        tesla, "packet_times", lambda path: (offsets, [0.0, 1 / 36, 2 / 36])
    )

    result = tesla.read_tesla_telemetry(clip)

    assert result.source == "tesla_sei"
    assert result.rejected_samples == 1
    assert [s.playback_seconds for s in result.samples] == [0.0, 2 / 36]
    start = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    assert result.samples[1].recorded_utc == start + timedelta(seconds=2 / 36)
    assert result.samples[0].speed_mps == pytest.approx(6.0)
    assert result.samples[1].speed_mps == pytest.approx(0.04)
    assert result.location_source == "tesla_camera_gps"


def test_read_frames_keeps_every_message_with_named_states(tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp4"
    offsets = write_clip(
        clip, [sei_message(51.5, -0.12, 6.0), sei_message(0.0, 0.0, 0.0, gear=2)]
    )
    monkeypatch.setattr(tesla, "packet_times", lambda path: (offsets, [0.0, 1 / 36]))
    rows = tesla.read_frames(clip)
    assert [r["playback_seconds"] for r in rows] == [0.0, 1 / 36]
    assert [r["gear_state"] for r in rows] == ["drive", "reverse"]
    assert rows[1]["latitude_deg"] == 0.0  # no fix, still reported


def test_cli_summary_reports_counts_not_positions(tmp_path, monkeypatch, capsys):
    import json

    from tesla_sei import __main__ as cli

    clip = tmp_path / "clip.mp4"
    offsets = write_clip(
        clip, [sei_message(51.5, -0.12, 6.0), sei_message(0.0, 0.0, 0.0)]
    )
    monkeypatch.setattr(tesla, "packet_times", lambda path: (offsets, [0.0, 1 / 36]))
    cli.main([str(clip), "--summary"])
    summary = json.loads(capsys.readouterr().out)
    assert summary == {
        "messages": 2,
        "with_gps_fix": 1,
        "max_speed_mps": 6.0,
        "gears": ["drive"],
    }
