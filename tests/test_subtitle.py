import av
import numpy as np
import pytest

from shotlist_generator import draft, scenario
from shotlist_generator import subtitle as sb
from shotlist_generator.cutindex import Segment
from shotlist_generator.shots import ShotRow

FPS = 24
BOX = (71, 71, 71)
W, H = 640, 360


def frame(pattern=None, box=(300, 340, 200, 440), color=BOX, bg=248):
    """pattern: 흰 블록 x 위치들(글자 대신). None이면 박스 없음."""
    img = np.full((H, W, 3), bg, dtype=np.uint8)
    if pattern is not None:
        y0, y1, x0, x1 = box
        img[y0:y1, x0:x1] = color
        for x in pattern:
            img[y0 + 10:y1 - 10, x:x + 8] = 255
    return img


A = [215, 235, 255, 300, 330, 380]
B = [215, 250, 290, 310, 370, 400, 420]


def test_find_box_locates_rectangle():
    box = sb.find_box(frame(A), BOX)
    assert box is not None
    assert abs(box.y0 - 300) <= 4 and abs(box.y1 - 340) <= 4 and abs(box.x0 - 200) <= 4 and abs(box.x1 - 440) <= 4


def test_find_box_none_without_box_or_text_or_color():
    assert sb.find_box(frame(None), BOX) is None
    assert sb.find_box(frame([]), BOX) is None  # 글자 없는 회색 사각형
    assert sb.find_box(frame(A, color=(150, 150, 150)), BOX) is None


def test_find_box_ignores_scattered_gray_pixels():
    img = frame(A)
    img[100:104, 10:600:7] = 71  # 화면 곳곳의 비슷한 회색 선
    box = sb.find_box(img, BOX)
    assert box is not None and 190 <= box.x0 <= 210


def test_find_box_works_anywhere_on_screen():
    box = sb.find_box(frame(A, box=(20, 60, 200, 440)), BOX)
    assert box is not None and box.y0 < 30


def test_detect_box_color_and_not_found():
    frames = [frame(A), frame(B), frame(None), frame(A)]
    c = sb.detect_box_color(frames)
    assert max(abs(c[0] - 71), abs(c[1] - 71), abs(c[2] - 71)) <= 4
    with pytest.raises(sb.SubtitleNotFound):
        sb.detect_box_color([frame(None), frame(None)])


def test_consensus_majority_and_tiebreak():
    assert sb.consensus(["은하 : 가자", "하: 가자", "은하: 가자"]) == "은하 : 가자"
    assert sb.consensus(["", "  "]) == ""
    assert sb.consensus(["하 가자", "은하 가자 좋아"]) == "은하 가자 좋아"  # 동률: 한글 많은 쪽


def test_tidy_strips_stray_marks_only_at_end():
    assert sb.tidy("은하 : (피식)] |") == "은하 : (피식)"
    assert sb.tidy("1:1 경험  했잖아") == "1:1 경험 했잖아"


def ev(s, e, t):
    return sb.Event(s, e, t)


def segs(*bounds):
    return [Segment(a, b, f"{i:04d}", []) for i, (a, b) in enumerate(bounds)]


def test_texts_for_cuts_spans_cuts_and_dedups_similar():
    cuts = segs((0, 10), (10, 20), (20, 30))
    events = [ev(4, 14, "은하 : 가자"), ev(5, 9, "은하 . 가자"), ev(22, 30, "슬기 : 안녕하세요")]
    out = sb.texts_for_cuts(events, cuts)
    assert out[0].texts == ["은하 : 가자"] and out[1].texts == ["은하 : 가자"]
    assert out[2].texts == ["슬기 : 안녕하세요"]


def test_texts_for_cuts_min_overlap_and_short_cut():
    cuts = segs((0, 10), (10, 13))
    out = sb.texts_for_cuts([ev(9, 11, "은하 : 가자")], cuts)
    assert out[0].texts == [] and out[1].texts == []  # 겹침 1프레임은 무시
    out = sb.texts_for_cuts([ev(9, 13, "은하 : 가자")], cuts)
    assert out[1].texts == ["은하 : 가자"]


def test_unreadable_is_flagged_not_filled_and_cleared_by_readable():
    cuts = segs((0, 10), (10, 20))
    out = sb.texts_for_cuts([ev(0, 10, "O 入"), ev(10, 20, "O 入"), ev(12, 18, "은하 : 가자")], cuts)
    assert out[0].texts == [] and out[0].unread is True
    assert out[1].texts == ["은하 : 가자"] and out[1].unread is False


# ---- 영상 스캔 ----
class FakeReader:
    def __init__(self):
        self.n = 0

    def text(self, gray):
        self.n += 1
        return ["첫째 줄 자막", "둘째 줄 자막"][((self.n - 1) // 3) % 2]


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = tmp_path_factory.mktemp("s") / "s.mp4"
    plan = [None] * 20 + [A] * 20 + [B] * 20 + [None] * 20
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=FPS)
        stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
        stream.codec_context.gop_size = 5
        stream.codec_context.options = {"qscale": "2"}
        for p in plan:
            f = av.VideoFrame.from_ndarray(frame(p), format="rgb24")
            for packet in stream.encode(f):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return path


def test_scan_events_follow_text_changes(video):
    reader = FakeReader()
    events, color, calls = sb.scan_subtitles(video, reader, color=BOX)
    assert [e.text for e in events] == ["첫째 줄 자막", "둘째 줄 자막"]
    assert calls == 2
    assert abs(events[0].start - 20) <= 2 and abs(events[0].end - 40) <= 2
    assert abs(events[1].start - 40) <= 2 and abs(events[1].end - 60) <= 2


def test_scan_auto_color(video):
    events, color, _ = sb.scan_subtitles(video, FakeReader())
    assert len(events) == 2 and abs(color[0] - 71) <= 6


def test_scan_cancel(video):
    with pytest.raises(sb.Cancelled):
        sb.scan_subtitles(video, FakeReader(), color=BOX, should_cancel=lambda: True)


# ---- 샷 행 연결 ----
DOC = ["등장 캐릭터", "가나", "", "S#1. 언덕 (실외/낮)", "가나", "바람이 불어오는 언덕에서 우리 만나자고 했잖아"]


def test_fill_prefers_subtitle_over_speech_and_flags_unread():
    from shotlist_generator.speech import Utterance

    sc = scenario.parse(DOC)
    segs_ = [Segment(0, 48, "0110", []), Segment(48, 96, "0120", []), Segment(96, 144, "0130", [])]
    rows = [ShotRow(i + 1, s.label, 101, 48) for i, s in enumerate(segs_)]
    utts = [Utterance(1.0, 2.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아", 0.9),
            Utterance(2.5, 3.5, "음성으로 들린 다른 말입니다", 0.9)]
    subs = [sb.CutSubtitle(["가나 : 바람이 불어오는 언덕에서 우리 만나자고 했잖아"]), sb.CutSubtitle([], unread=True),
            sb.CutSubtitle([])]
    draft.fill(rows, segs_, sc, utts, 24, subtitles=subs)
    assert rows[0].dialogue.startswith("가나 : 바람이")  # 자막이 음성보다 우선
    assert rows[0].chr == ["가나"]  # 자막 이름표를 떼고 대사로 매칭
    assert "자막 있음(읽지 못함)" in rows[1].note
    assert rows[2].dialogue == ""


def test_fill_without_subtitles_keeps_speech_behavior():
    from shotlist_generator.speech import Utterance

    sc = scenario.parse(DOC)
    segs_ = [Segment(0, 48, "0110", [])]
    rows = [ShotRow(1, "0110", 101, 48)]
    draft.fill(rows, segs_, sc, [Utterance(1.0, 2.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아", 0.9)], 24)
    assert rows[0].dialogue.startswith("바람이")


ROSTER = ["은하", "카시르", "슬기"]


@pytest.mark.parametrize("text,expected", [
    ("슬기 : 안녕", ("슬기", "")),
    ("슬기 . 안녕", ("슬기", "")),          # 콜론을 점으로 읽음
    ("슬기 자. 잠깐!", ("슬기", "")),        # 콜론이 빠짐
    ("슬기 off : 팩트", ("슬기", "off")),
    ("슬기 (V.O) : 그래", ("슬기", "V.O")),
    ("슬기 (Ⅵ0) : 그래", ("슬기", "V.O")),   # (V.O)를 OCR이 이렇게 읽음
    ("은하수가 보인다", None),               # 더 긴 낱말의 일부
    ("어린 은하 : 으아", None),              # 로스터 밖 이름은 라벨로 확정하지 않는다
])
def test_speaker_label(text, expected):
    assert draft.speaker_label(text, ROSTER) == expected


def test_subtitle_label_gives_speaker_even_without_scenario_match():
    sc = scenario.parse(["등장 캐릭터", "가나, 다라", "", "S#1. 언덕 (실외/낮)", "가나", "바람이 불어오는 언덕에서 우리 만나자고 했잖아"])
    segs_ = [Segment(0, 48, "0110", [])]
    rows = [ShotRow(1, "0110", 101, 48)]
    subs = [sb.CutSubtitle(["다라 . 전혀 다른 말을 하고 있다", "가나 (V.O) : 바람이 불어오는 언덕에서 우리 만나자고 했잖아"])]
    draft.fill(rows, segs_, sc, [], 24, subtitles=subs)
    assert rows[0].chr == ["다라"]  # 가나는 자막에서 (V.O)이므로 화면 인물 후보가 아니다
    assert "화면 밖 화자 후보: 가나(V.O)" in rows[0].note
