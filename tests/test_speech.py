import pytest

from shotlist_generator import speech as sp
from shotlist_generator.cutindex import Segment


def U(s, e, t, p=0.9):
    return sp.Utterance(s, e, t, p)


def test_clean_drops_foreign_and_repeats():
    assert sp.clean("안녕 ありがとう 하세요") == "안녕 하세요"
    assert sp.clean("아아아아아아아아") == "아아아"


def test_utterances_split_on_pause_and_sentence_end():
    words = [(0.0, 0.3, "안녕", 0.9), (0.35, 0.6, "하세요.", 0.9), (0.65, 0.9, "네", 0.8), (3.0, 3.3, "저기", 0.7)]
    out = sp.utterances(words)
    assert [u.text for u in out] == ["안녕하세요.", "네", "저기"]
    assert out[0].start == 0.0 and out[0].end == 0.6


def test_utterances_skip_empty_after_clean():
    assert sp.utterances([(0, 1, "♪♪", 0.9)]) == []


def test_frame_of_boundary_is_exact():
    assert sp.frame_of(1.0, 24) == 24
    assert sp.frame_of(0.999999999, 24) == 24
    assert sp.frame_of(41 / 24, 24) == 41


@pytest.mark.parametrize("text,p,ok", [
    ("안녕하세요", 0.9, True), ("안녕하세요", 0.3, False), ("remembering 가세", 0.9, False),
    ("흐", 0.9, False), ("OK 좋아요", 0.9, True),
])
def test_is_reliable(text, p, ok):
    assert sp.is_reliable(U(0, 1, text, p)) is ok


def test_assign_to_cuts_half_open_and_doubtful():
    segs = [Segment(0, 24, "0110", []), Segment(24, 48, "0120", [])]
    utts = [U(0.5, 1, "첫 번째 말"), U(1.0, 1.5, "정확히 경계"), U(1.2, 1.5, "흐", 0.9),
            U(1.6, 2, "다른 말", 0.2), U(5.0, 6.0, "컷 밖 발화")]
    r = sp.assign_to_cuts(utts, segs, 24)
    assert r[0].text == "첫 번째 말"
    assert r[1].text == "정확히 경계"  # 24프레임은 두 번째 컷
    assert r[1].doubtful == ["흐", "다른 말"]
    assert r[1].review_note.startswith("음성 인식 애매(O열 비움)")
    assert r[0].review_note == ""


def test_assign_before_first_segment_ignored():
    segs = [Segment(24, 48, "0110", [])]
    assert sp.assign_to_cuts([U(0.1, 0.5, "앞부분 말")], segs, 24)[0] == sp.CutSpeech()


def test_model_missing_message(monkeypatch, tmp_path):
    monkeypatch.setattr(sp, "MODEL", "none-here")
    with pytest.raises(sp.ModelMissing):
        sp.model_folder()
