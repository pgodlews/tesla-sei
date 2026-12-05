import pytest

from tesla_sei.video import decode_frames


def write_video(path, frames, fps=10):
    av = pytest.importorskip("av")
    np = pytest.importorskip("numpy")
    with av.open(str(path), "w") as container:
        stream = container.add_stream("libx264", rate=fps)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
        for i in range(frames):
            image = np.full((48, 64, 3), i * 10, np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            container.mux(stream.encode(frame))
        container.mux(stream.encode())


def test_decode_frames_uses_source_timestamps_and_the_window(tmp_path):
    clip = tmp_path / "clip.mp4"
    write_video(clip, 20)
    seconds = [s for s, _ in decode_frames(clip, 0.5, 1.0)]
    assert seconds == pytest.approx([0.5, 0.6, 0.7, 0.8, 0.9])
