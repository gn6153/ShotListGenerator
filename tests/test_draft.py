from shotlist_generator import draft, scenario
from shotlist_generator.cutindex import Segment
from shotlist_generator.shots import ShotRow
from shotlist_generator.speech import Utterance

DOC = [
    "등장 캐릭터", "가나, 다라", "",
    "S#1. 언덕 (꿈) (실외/새벽)",
    "가나", "바람이 불어오는 언덕에서 우리 만나자고 했잖아",
    "다라(V.O)", "그때 그 약속을 아직도 기억하고 있어",
    "꼬마 가나(V.O)", "엄마 아빠 어디에 계세요 무서워요",
    "S#2. 마당 (실내/밤)",
    "다라", "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다",
    "S#3. 길 (실외/낮)",
    "가나", "저기 높은 산봉우리까지 단숨에 올라가 보자",
]
SC = scenario.parse(DOC)


def U(sec, text, p=0.9):
    return Utterance(sec, sec + 1, text, p)


def setup(n, flags0=None, length=48):
    segs = [Segment(i * length, (i + 1) * length, f"{110 + i * 10:04d}", list(flags0) if (flags0 and i == 0) else [])
            for i in range(n)]
    rows = [ShotRow(i + 1, s.label, 101, length) for i, s in enumerate(segs)]
    return segs, rows


def test_scene_values_and_speaker_candidates():
    segs, rows = setup(5)
    utts = [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아"), U(9.0, "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다")]
    draft.fill(rows, segs, SC, utts, 24)
    assert (rows[0].time, rows[0].bg, rows[0].chr) == ("새벽", "언덕", ["가나"])
    assert rows[0].dialogue.startswith("바람이")
    assert "씬 주석: 꿈" in rows[0].note and "어셋 미확인" in rows[0].note
    assert (rows[1].time, rows[1].bg) == ("", "")  # 씬 경계: 비움
    assert (rows[4].time, rows[4].bg, rows[4].chr) == ("밤", "마당", ["다라"])


def test_offscreen_and_unlisted_speakers_not_in_chr():
    segs, rows = setup(1, length=96)
    utts = [U(1.0, "그때 그 약속을 아직도 기억하고 있어"), U(2.0, "엄마 아빠 어디에 계세요 무서워요"),
            U(3.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아")]
    draft.fill(rows, segs, SC, utts, 24)
    assert rows[0].chr == ["가나"]
    assert "화면 밖 화자 후보: 다라(V.O)" in rows[0].note
    assert "로스터 외 화자: 꼬마 가나(V.O)" in rows[0].note


def test_uncertain_cut_leaves_values_blank_and_lists_candidates():
    segs, rows = setup(6)
    utts = [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아"), U(9.0, "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다")]
    draft.fill(rows, segs, SC, utts, 24)
    # 컷5는 마지막 앵커 뒤, 후보 S#2/S#3 → 시간이 다르므로 비움
    assert rows[5].time == "" and rows[5].bg == ""
    assert "씬 후보 S#2/S#3" in rows[5].note


def test_uncertain_candidates_with_same_values_are_filled():
    doc = ["S#1. 숲 (실외/낮)", "가나", "바람이 불어오는 언덕에서 우리 만나자고 했잖아",
           "S#2. 숲 (실외/낮)", "다라", "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다"]
    sc = scenario.parse(doc)
    segs, rows = setup(3)
    draft.fill(rows, segs, sc, [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아")], 24)
    assert (rows[2].time, rows[2].bg) == ("낮", "숲")
    assert "씬 후보" in rows[2].note  # 씬 자체는 불확실하므로 표시는 유지


def test_doubtful_speech_goes_to_note_not_dialogue():
    segs, rows = setup(1)
    draft.fill(rows, segs, SC, [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아", p=0.2)], 24)
    assert rows[0].dialogue == ""
    assert "음성 인식 애매(O열 비움)" in rows[0].note


def test_existing_cut_flags_are_kept_and_deduped():
    segs, rows = setup(1, flags0=["번호 미인식"])
    draft.fill(rows, segs, SC, [], 24)
    assert rows[0].note.startswith("검수 필요: 번호 미인식")
    assert rows[0].chr == [] and rows[0].prp == []


def test_no_evidence_no_invention():
    segs, rows = setup(2)
    draft.fill(rows, segs, SC, [], 24)
    assert all(r.time == "" and r.bg == "" and r.chr == [] and r.dialogue == "" for r in rows)


def test_matching_lines_merged_utterance_gives_both_lines():
    scene = SC.scene(1)
    t = "바람이 불어오는 언덕에서 우리 만나자고 했잖아 그때 그 약속을 아직도 기억하고 있어"
    assert [l.speaker for l in draft.matching_lines(scene, t)] == ["가나", "다라"]


def test_annotated_cut_number_leaves_time_bg_blank():
    from shotlist_generator.labels import classify

    segs, rows = setup(1)
    segs[0] = Segment(0, 48, classify("0110(회상)"), [])
    draft.fill(rows, segs, SC, [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아")], 24)
    assert rows[0].time == "" and rows[0].bg == ""
    assert "컷 번호 주석 '회상'" in rows[0].note
