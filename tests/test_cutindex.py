import pytest

from shotlist_generator.cutindex import Observation, build_segments


def spans(segments):
    return [(s.start, s.end, s.label.raw) for s in segments]


def test_segments_cover_all_frames_half_open():
    segs = build_segments([(0, "0110"), (290, "0120"), (750, "0130")], 800)
    assert spans(segs) == [(0, 290, "0110"), (290, 750, "0120"), (750, 800, "0130")]
    assert sum(s.length for s in segs) == 800


def test_same_text_is_merged():
    assert len(build_segments([(0, "0110"), (50, "0110"), (90, "0120")], 100)) == 2


def test_missing_start_becomes_unlabeled_segment_not_merged():
    segs = build_segments([(30, "0110")], 100)
    assert spans(segs) == [(0, 30, ""), (30, 100, "0110")]


def test_repeated_number_is_kept_as_separate_segment():
    segs = build_segments([(0, "0110"), (10, "0120"), (20, "0110")], 30)
    assert [s.label.raw for s in segs] == ["0110", "0120", "0110"]


def test_one_frame_cut_is_kept():
    segs = build_segments([(0, "0110"), (5, "0120"), (6, "0130")], 10)
    assert [s.length for s in segs] == [5, 1, 4]


def test_unlabeled_stretch_is_kept():
    segs = build_segments([(0, "0110"), (10, ""), (20, "0120")], 30)
    assert spans(segs) == [(0, 10, "0110"), (10, 20, ""), (20, 30, "0120")]


def test_out_of_range_and_empty():
    with pytest.raises(ValueError):
        build_segments([(100, "x")], 100)
    assert build_segments([], 0) == []


def test_flags_and_review_note():
    segs = build_segments([Observation(0, "0110", 200), Observation(10, "0120", 20), Observation(20, "0110", 200),
                           Observation(30, "bank", 200), Observation(40, "", 200), Observation(42, "0130", 200)], 60)
    notes = [s.review_note for s in segs]
    assert notes[0] == ""
    assert notes[1] == "검수 필요: 페이드 경계"
    assert notes[2] == "검수 필요: 번호 반복"
    assert "번호 형식 확인" in notes[3]
    assert "번호 미인식" in notes[4] and "짧은 구간" in notes[4]


def test_clean_segment_has_no_note():
    assert build_segments([(0, "0110")], 10)[0].review_note == ""
