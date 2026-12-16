import csv
from fractions import Fraction

import av
import numpy as np
import pytest
from PIL import Image

from shotlist_generator.cutindex import build_segments
from shotlist_generator.thumbs import Cancelled, FrameMismatch, export_thumbnails, frame_at, safe_name

FPS = 24
TOTAL = 60


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    """프레임 번호마다 밝기가 다른(구분 가능한) 합성 영상. 키프레임 간격 5."""
    path = tmp_path_factory.mktemp("v") / "t.mp4"
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=FPS)
        stream.width, stream.height, stream.pix_fmt = 160, 90, "yuv420p"
        stream.codec_context.gop_size = 5
        stream.codec_context.options = {"qscale": "2"}
        for i in range(TOTAL):
            gray = 20 + i * 3
            frame = av.VideoFrame.from_ndarray(np.full((90, 160, 3), gray, dtype=np.uint8), format="rgb24")
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return path


def brightness(image: Image.Image) -> float:
    return float(np.asarray(image.convert("L")).mean())


def test_frame_at_is_exact(video):
    with av.open(str(video)) as c:
        s = c.streams.video[0]
        for index in (0, 1, 4, 5, 6, 17, 59):
            got = brightness(frame_at(c, s, index, FPS).to_image())
            assert abs(got - (20 + index * 3)) < 4, index


def test_frame_beyond_end_raises(video):
    with av.open(str(video)) as c:
        with pytest.raises(FrameMismatch):
            frame_at(c, c.streams.video[0], TOTAL + 10, FPS)


def test_export_writes_images_and_manifest(video, tmp_path):
    segs = build_segments([(0, "0110"), (17, "0120"), (40, "")], TOTAL)
    out = tmp_path / "thumbs"
    records = export_thumbnails(video, segs, out, FPS, width=80)
    assert [r.start_frame for r in records] == [0, 17, 40]
    images = sorted(p.name for p in out.glob("*.jpg"))
    assert images == ["001_0110.jpg", "002_0120.jpg", "003_nolabel.jpg"]
    with Image.open(out / images[1]) as im:
        assert im.size == (80, 45)          # 16:9 비율 유지
        assert abs(brightness(im) - (20 + 17 * 3)) < 5
    rows = list(csv.DictReader(open(out / "manifest.csv", encoding="utf-8-sig")))
    assert rows[2]["review"].startswith("검수 필요") and rows[0]["label"] == "0110"
    assert not (tmp_path / "thumbs.partial").exists()


def test_existing_folder_is_not_overwritten(video, tmp_path):
    (tmp_path / "thumbs").mkdir()
    with pytest.raises(FileExistsError):
        export_thumbnails(video, build_segments([(0, "0110")], TOTAL), tmp_path / "thumbs", FPS)


def test_cancel_leaves_no_partial_output(video, tmp_path):
    segs = build_segments([(0, "0110"), (17, "0120")], TOTAL)
    calls = iter([False, True])
    with pytest.raises(Cancelled):
        export_thumbnails(video, segs, tmp_path / "t", FPS, should_cancel=lambda: next(calls))
    assert not (tmp_path / "t").exists() and not (tmp_path / "t.partial").exists()


def test_safe_name_removes_forbidden_characters_and_keeps_leading_zero():
    assert safe_name(7, "0110") == "007_0110.jpg"
    assert safe_name(9, "1270/1280") == "009_1270_1280.jpg"
    assert safe_name(3, "0110(회상)") == "003_0110(회상).jpg"
    assert safe_name(4, "") == "004_nolabel.jpg"
