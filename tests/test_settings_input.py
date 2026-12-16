import json

import pytest

from shotlist_generator import inputmodel as im
from shotlist_generator import settings as st

ENV = im.Environment(ocr=True, speech_model=True)
INFO = im.VideoInfo(24.0, 11414, 475.58, True)


def test_settings_roundtrip_and_defaults(tmp_path):
    p = tmp_path / "s" / "settings.json"
    assert st.load(p) == st.Settings()
    s = st.Settings(out_root="D:\\w", start_frame=1, fps=30.0, label_color="#05290f")
    assert st.save(s, p) and st.load(p) == s


def test_settings_corrupt_is_backed_up_and_defaults(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{깨진", encoding="utf-8")
    assert st.load(p) == st.Settings()
    assert (tmp_path / "settings.bak").exists() and not p.exists()


def test_settings_ignores_wrong_types_and_unknown_keys(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"start_frame": "백", "fps": 25, "zzz": 1, "out_root": 3}), encoding="utf-8")
    s = st.load(p)
    assert s.start_frame == 101 and s.fps == 25.0 and s.out_root == ""


def test_settings_save_failure_is_silent(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert st.save(st.Settings(), blocker / "sub" / "settings.json") is False


@pytest.mark.parametrize("text,expected", [("", None), ("자동 검출", None), ("#05290F", (5, 41, 15)),
                                           ("5, 41, 24", (5, 41, 24)), ("05290f", (5, 41, 15))])
def test_parse_color(text, expected):
    assert im.parse_color(text) == expected


@pytest.mark.parametrize("bad", ["빨강", "300,1,1", "#12345", "1,2"])
def test_parse_color_rejects(bad):
    with pytest.raises(ValueError):
        im.parse_color(bad)


def mkfiles(tmp_path):
    v = tmp_path / "reel.mp4"
    v.write_bytes(b"x")
    d = tmp_path / "s.docx"
    d.write_bytes(b"x")
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    return v, d, out


def ev(tmp_path, **kw):
    v, d, out = mkfiles(tmp_path)
    args = dict(video=str(v), scenario=str(d), out_root=str(out), episode="EP001", start_frame="101", fps="24",
                color="", env=ENV, info=INFO)
    args.update(kw)
    return im.evaluate(**args)


def test_all_good(tmp_path):
    s = ev(tmp_path)
    assert s.can_start and s.errors == [] and s.ok_line.startswith("입력 확인 완료: 24fps")
    assert "11,414프레임" in s.hint and "7:56" in s.hint


def test_missing_required_fields_disable_start_without_errors(tmp_path):
    s = im.evaluate("", "", "", "", "101", "24", "", ENV)
    assert not s.can_start and s.errors == [] and s.missing == ["편집 영상", "출력 폴더", "에피소드"]


def test_fps_mismatch_blocks_with_message(tmp_path):
    s = ev(tmp_path, info=im.VideoInfo(30.0, 100, 3.3, True))
    assert not s.can_start and "영상 fps(30)가 설정(24)과 달라" in s.errors[0]


def test_bad_episode_inline_message(tmp_path):
    s = ev(tmp_path, episode="EP 1/a")
    assert not s.can_start and "쓸 수 없는 문자" in s.episode_error


def test_scenario_optional_but_validated(tmp_path):
    assert ev(tmp_path, scenario="").can_start
    assert "찾을 수 없습니다" in ev(tmp_path, scenario=str(tmp_path / "x.docx")).errors[0]
    t = tmp_path / "t.txt"
    t.write_text("x")
    assert ".docx" in ev(tmp_path, scenario=str(t)).errors[0]


def test_numbers_validated(tmp_path):
    assert "시작 프레임" in ev(tmp_path, start_frame="-1").errors[0]
    assert "시작 프레임" in ev(tmp_path, start_frame="abc").errors[0]
    assert "fps는 숫자" in ev(tmp_path, fps="x").errors[0]
    assert "글자색" in ev(tmp_path, color="빨강").errors[0]


def test_environment_problems(tmp_path):
    s = ev(tmp_path, env=im.Environment(ocr=False, speech_model=False))
    assert not s.can_start and any("한국어 OCR" in e for e in s.errors)
    s = ev(tmp_path, env=im.Environment(ocr=True, speech_model=False))
    assert s.can_start and any("음성 인식 모델이 없어" in w for w in s.warnings) and s.ok_line == ""


def test_wrong_video_type_and_unopenable(tmp_path):
    v = tmp_path / "a.avi"
    v.write_bytes(b"x")
    assert "mp4, mov, mkv" in ev(tmp_path, video=str(v)).errors[0]
    s = im.evaluate(str(tmp_path / "reel.mp4"), "", str(tmp_path), "EP1", "101", "24", "", ENV)
    assert not s.can_start and s.errors  # 존재하지 않거나 열 수 없음


def test_no_audio_warning(tmp_path):
    s = ev(tmp_path, info=im.VideoInfo(24.0, 100, 4.0, False))
    assert any("음성 트랙이 없어" in w for w in s.warnings)


def test_probe_video_unreadable_returns_none(tmp_path):
    p = tmp_path / "bad.mp4"
    p.write_bytes(b"not a video")
    assert im.probe_video(p) is None
