import av
import numpy as np
import pytest

from shotlist_generator import pipeline as pl
from shotlist_generator import speech
from shotlist_generator.cancel import Cancelled
from shotlist_generator.pipeline import AnalysisError, Options

FPS = 24
W, H = 640, 360
LABEL = (5, 41, 24)
BOX = (71, 71, 71)
A = [215, 235, 255, 300, 330, 380]
B = [215, 250, 290, 310, 370, 400, 420]
# 컷 3개(각 30프레임): 라벨 블록 폭이 다르다. 자막은 10~25, 40~55 프레임.
CUTS = [(0, 30, 60), (30, 60, 100), (60, 90, 30)]


def make_frame(i):
    img = np.full((H, W, 3), 248, dtype=np.uint8)
    for a, b, w in CUTS:
        if a <= i < b:
            img[5:30, 10:10 + w] = LABEL
    pattern = A if 10 <= i < 26 else B if 40 <= i < 56 else None
    if pattern is not None:
        img[300:340, 200:440] = BOX
        for x in pattern:
            img[310:330, x:x + 8] = 255
    return img


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = tmp_path_factory.mktemp("p") / "reel.mp4"
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=FPS)
        stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
        stream.codec_context.gop_size = 5
        stream.codec_context.options = {"qscale": "2"}
        for i in range(90):
            for packet in stream.encode(av.VideoFrame.from_ndarray(make_frame(i), format="rgb24")):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return path


class FakeReader:
    """이미지 가로세로비로 무엇을 읽는지 구분하는 가짜 OCR(실제 OCR 없이 파이프라인을 시험)."""

    def text(self, gray):
        h, w = gray.shape
        if h in (140, 270, 120):  # 컷 번호 변환(80/150/60 + 여백*2)
            margin = {140: 30, 270: 60, 120: 30}[h]
            aspect = (w - 2 * margin) / (h - 2 * margin)
            return min({2.4: "0110", 4.0: "0120", 1.2: "0130"}.items(), key=lambda kv: abs(kv[0] - aspect))[1]
        margin = {80: 20, 110: 25, 150: 30}.get(h)
        if margin is None:
            return ""
        aspect = (w - 2 * margin) / (h - 2 * margin)
        return "첫째 줄 자막" if aspect < 9.6 else "둘째 줄 자막"


def quiet_transcribe(video, progress, should_cancel):
    progress(1.0)
    return [speech.Utterance(0.2, 0.8, "음성으로 들린 말이 있습니다", 0.9)]


def opts(video, tmp_path, **kw):
    return Options(video=video, out_root=tmp_path, episode="EP1", label_color=LABEL, subtitle_color=BOX, **kw)


def test_analyze_one_pass_finds_cuts_subtitles_and_speech(video, tmp_path):
    seen = []
    a = pl.analyze(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe,
                   progress=lambda s, f: seen.append(s))
    assert [s.label.raw for s in a.segments] == ["0110", "0120", "0130"]
    assert [s.start for s in a.segments] == [0, 30, 60] and a.total_frames == 90 and a.fps == 24
    assert [c.texts for c in a.subtitles][0] == ["첫째 줄 자막"]
    assert a.subtitles[1].texts == ["둘째 줄 자막"] and a.subtitles[2].texts == []
    assert a.utterances and a.warnings == []
    assert {"setup", "video", "speech"} <= set(seen)


def test_missing_video_and_fps_mismatch(video, tmp_path):
    with pytest.raises(AnalysisError, match="찾을 수 없습니다"):
        pl.analyze(opts(tmp_path / "none.mp4", tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    with pytest.raises(AnalysisError, match="fps"):
        pl.analyze(opts(video, tmp_path, expected_fps=30.0), reader=FakeReader(), transcribe=quiet_transcribe)


def test_missing_or_bad_scenario_is_error(video, tmp_path):
    with pytest.raises(AnalysisError, match="시나리오"):
        pl.analyze(opts(video, tmp_path, scenario=tmp_path / "x.docx"), reader=FakeReader(), transcribe=quiet_transcribe)
    bad = tmp_path / "bad.docx"
    bad.write_text("not a docx")
    with pytest.raises(AnalysisError, match="읽을 수 없습니다"):
        pl.analyze(opts(video, tmp_path, scenario=bad), reader=FakeReader(), transcribe=quiet_transcribe)


def test_speech_model_missing_is_warning_not_failure(video, tmp_path):
    def no_model(video, progress, should_cancel):
        raise speech.ModelMissing("없음")

    a = pl.analyze(opts(video, tmp_path), reader=FakeReader(), transcribe=no_model)
    assert a.utterances is None and any("음성 인식 모델이 없어" in w for w in a.warnings)
    assert len(a.segments) == 3  # 나머지 분석은 계속


def test_speech_crash_is_warning_without_content(video, tmp_path):
    def boom(video, progress, should_cancel):
        raise RuntimeError("비밀 대사 원문")

    a = pl.analyze(opts(video, tmp_path), reader=FakeReader(), transcribe=boom)
    assert any("RuntimeError" in w for w in a.warnings)
    assert not any("비밀" in w for w in a.warnings)  # 오류 문구(원문)는 경고에 넣지 않는다


def test_no_subtitle_box_falls_back_with_warning(tmp_path_factory, tmp_path):
    path = tmp_path_factory.mktemp("q") / "plain.mp4"
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=FPS)
        stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
        for i in range(30):
            img = np.full((H, W, 3), 248, dtype=np.uint8)
            img[5:30, 10:70] = LABEL
            for packet in stream.encode(av.VideoFrame.from_ndarray(img, format="rgb24")):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    a = pl.analyze(Options(path, tmp_path, "EP1", label_color=LABEL), reader=FakeReader(), transcribe=quiet_transcribe)
    assert a.subtitles is None and any("자막 박스를 찾지 못해" in w for w in a.warnings)


def test_cancel_stops_and_joins_speech_thread(video, tmp_path):
    import threading

    started = threading.Event()

    def slow(video, progress, should_cancel):
        started.set()
        while not should_cancel():
            pass
        raise Cancelled()

    with pytest.raises(Cancelled):
        pl.analyze(opts(video, tmp_path), reader=FakeReader(), transcribe=slow, should_cancel=lambda: started.is_set())
    assert threading.active_count() >= 1


def test_run_creates_folder_xlsx_and_rows(video, tmp_path):
    r = pl.run(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    assert r.xlsx.is_file() and (r.folder / "thumbs" / "manifest.csv").is_file()
    assert [row.cut_label for row in r.rows] == ["0110", "0120", "0130"]
    assert r.rows[0].dialogue == "첫째 줄 자막"      # 자막 우선
    assert r.rows[2].dialogue == ""
    assert r.rows[0].video_name == "EP1_0110.mp4"


def test_run_refuses_existing_episode_folder_and_keeps_it(video, tmp_path):
    (tmp_path / "EP1").mkdir()
    (tmp_path / "EP1" / "keep.txt").write_text("x")
    with pytest.raises(AnalysisError, match="이미 있습니다"):
        pl.run(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    assert (tmp_path / "EP1" / "keep.txt").exists()


def test_run_invalid_episode_message(video, tmp_path):
    with pytest.raises(AnalysisError, match="쓸 수 없는 문자"):
        pl.run(Options(video, tmp_path, "EP 1/a", label_color=LABEL), reader=FakeReader(), transcribe=quiet_transcribe)


def test_run_cancel_during_thumbnails_removes_only_own_folder(video, tmp_path):
    state = {"cancel": False}

    def progress(stage, fraction):
        if stage == "thumbs":
            state["cancel"] = True  # 첫 썸네일을 쓴 뒤 취소

    with pytest.raises(Cancelled):
        pl.run(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe,
               progress=progress, should_cancel=lambda: state["cancel"])
    assert not (tmp_path / "EP1").exists()


def test_run_failure_in_export_cleans_up(video, tmp_path, monkeypatch):
    from shotlist_generator import xlsx_export

    def fail(*a, **k):
        raise xlsx_export.ExportError("실패")

    monkeypatch.setattr(xlsx_export, "export", fail)
    with pytest.raises(xlsx_export.ExportError):
        pl.run(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    assert not (tmp_path / "EP1").exists()


def test_run_with_scenario_fills_scene_values(video, tmp_path):
    import docx

    d = docx.Document()
    for t in ["등장 캐릭터", "가나", "", "S#1. 언덕 (실외/낮)", "가나", "음성으로 들린 말이 있습니다 정말로"]:
        d.add_paragraph(t)
    p = tmp_path / "s.docx"
    d.save(p)
    out_root = tmp_path / "out"
    out_root.mkdir()
    r = pl.run(opts(video, out_root, scenario=p), reader=FakeReader(), transcribe=quiet_transcribe)
    assert r.rows[0].time == "낮" and r.rows[0].bg == "언덕"


# ---- prepare / save / discard (검수 흐름) ----
def test_prepare_makes_folder_and_thumbs_but_no_xlsx(video, tmp_path):
    s = pl.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    assert s.folder.is_dir() and (s.folder / "thumbs" / "manifest.csv").is_file()
    assert not s.xlsx.exists() and not s.saved
    assert s.review.total_frames == 90 and s.review.check() == []
    assert [r.video_start for r in s.rows] == [0, 30, 60]


def test_save_after_edits_writes_xlsx_with_user_changes(video, tmp_path):
    import openpyxl

    s = pl.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    s.review.set_cell(0, "time", "밤")
    s.review.set_cell(0, "memo", "내 메모")
    out = pl.save(s)
    ws = openpyxl.load_workbook(out)["샷리스트"]
    assert ws.cell(6, 10).value == "밤" and "내 메모" in (ws.cell(6, 16).value or "")
    assert s.saved
    with pytest.raises(pl.SaveError, match="이미 저장"):
        pl.save(s)
    with pytest.raises(pl.SaveError, match="지우지 않습니다"):
        pl.discard(s)
    assert out.exists()


def test_save_moves_boundary_regenerates_only_changed_thumbnail(video, tmp_path):
    import csv

    s = pl.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    t = [pathlib_bytes(r.thumbnail) for r in s.rows]
    s.review.move_boundary(1, 25)  # 컷2 시작을 30 -> 25 (앞 컷 길이 30 -> 25)
    out = pl.save(s)
    after = [pathlib_bytes(r.thumbnail) for r in s.rows]
    assert after[0] == t[0] and after[2] == t[2] and after[1] != t[1]
    import openpyxl

    ws = openpyxl.load_workbook(out)["샷리스트"]
    assert [ws.cell(6 + i, 5).value for i in range(3)] == [25, 35, 30]
    manifest = list(csv.reader(open(s.folder / "thumbs" / "manifest.csv", encoding="utf-8-sig")))
    assert [m[4] for m in manifest[1:]] == ["25", "35", "30"] and manifest[2][3] == "25"


def pathlib_bytes(p):
    import pathlib

    return pathlib.Path(p).read_bytes()


def test_save_refuses_inconsistent_lengths_and_existing_file(video, tmp_path):
    s = pl.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    s.rows[0].length -= 1  # 불변식 위반
    with pytest.raises(pl.SaveError, match="합계"):
        pl.save(s)
    s.rows[0].length += 1
    s.xlsx.write_text("기존")
    with pytest.raises(pl.SaveError, match="이미 있습니다"):
        pl.save(s)
    assert s.xlsx.read_text() == "기존"  # 덮어쓰지 않음
    out = pl.save(s, filename="EP1_샷리스트_2.xlsx")
    assert out.name == "EP1_샷리스트_2.xlsx" and out.is_file()


def test_save_rejects_path_outside_folder_or_wrong_extension(video, tmp_path):
    s = pl.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    for bad in ("../x.xlsx", "a.txt"):
        with pytest.raises(pl.SaveError):
            pl.save(s, filename=bad)
    assert not s.saved


def test_discard_removes_unsaved_folder(video, tmp_path):
    s = pl.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    pl.discard(s)
    assert not s.folder.exists()
