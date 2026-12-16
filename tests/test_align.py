from shotlist_generator import align, scenario
from shotlist_generator.cutindex import Segment
from shotlist_generator.speech import Utterance

DOC = [
    "S#1. 가 (실외/낮)",
    "가나", "바람이 불어오는 언덕에서 우리 만나자고 했잖아",
    "S#2. 나 (실내/밤)",
    "다라", "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다",
    "마바", "창문 너머로 보이는 하얀 달빛이 정말 곱구나",
    "S#3. 다 (실외/낮)",
    "가나", "저기 높은 산봉우리까지 단숨에 올라가 보자",
    "이동하며 <(가나)(V.O) 숨겨진 보물창고 열쇠를 찾았어요> 라고 말한다.",
]
SC = scenario.parse(DOC)
FPS = 24


def U(sec, text, p=0.9):
    return Utterance(sec, sec + 1, text, p)


def segs(n, length=48):
    return [Segment(i * length, (i + 1) * length, f"{110 + i * 10:04d}", []) for i in range(n)]


def test_scene_scores_pick_unique_scene():
    idx = align.SceneIndex(SC)
    sc = idx.scores("따뜻한 국수를 끓여서 먹어야겠다")
    assert max(sc, key=sc.get) == 2


def test_inline_vo_in_action_counts_for_scene_3():
    idx = align.SceneIndex(SC)
    sc = idx.scores("숨겨진 보물창고 열쇠를 찾았어요")
    assert max(sc, key=sc.get) == 3


def test_short_utterance_not_an_anchor():
    assert align.find_anchors(align.SceneIndex(SC), [U(0, "응 그래")]) == []


def test_unrelated_text_not_an_anchor():
    assert align.find_anchors(align.SceneIndex(SC), [U(0, "전혀 다른 이야기를 하고 있습니다")]) == []


def test_monotonic_drops_out_of_order():
    A = lambda t, s, sc=1.0: align.Anchor(t, s, sc, "")
    chain = align.monotonic([A(0, 1), A(1, 3, 0.4), A(2, 2), A(3, 3)])  # 약한 이탈 앵커가 빠진다
    assert [a.scene for a in chain] == [1, 2, 3]
    assert [a.time for a in chain] == [0, 2, 3]


def test_monotonic_empty():
    assert align.monotonic([]) == []


def test_align_anchored_inferred_and_gap():
    utts = [
        U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아"),      # 컷0 → S1
        U(5.0, "바람이 불어오는 언덕에서 우리 만나자고"),             # 컷2 → S1
        U(13.0, "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다"),     # 컷6 → S2
    ]
    res, chain = align.align(SC, utts, segs(8), FPS)
    assert [r.basis for r in res[:3]] == ["anchored", "inferred", "anchored"]
    assert res[1].scene == 1
    assert res[3].scene is None and res[3].flags == ["씬 경계 불확실"] and res[3].candidates == (1, 2)
    assert res[6].scene == 2 and res[6].basis == "anchored"
    assert len(chain) == 3


def test_align_after_last_anchor_multiple_scenes_is_uncertain():
    utts = [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아")]
    res, _ = align.align(SC, utts, segs(3), FPS)
    assert res[1].scene is None and res[1].candidates == (1, 2, 3)
    assert "앵커 뒤" in res[1].flags[0]


def test_align_after_last_anchor_single_remaining_scene_inferred_with_flag():
    utts = [U(1.0, "저기 높은 산봉우리까지 단숨에 올라가 보자")]
    res, _ = align.align(SC, utts, segs(3), FPS)
    assert (res[1].scene, res[1].basis) == (3, "inferred")
    assert res[1].flags == ["마지막 앵커 이후(추정)"]
    assert res[0].scene == 3 and res[0].basis == "anchored"


def test_align_before_first_anchor_has_candidates_only():
    utts = [U(5.0, "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다")]
    res, _ = align.align(SC, utts, segs(4), FPS)
    assert res[0].scene is None and res[0].candidates == (1, 2)


def test_align_without_evidence_never_invents_scene():
    res, chain = align.align(SC, [], segs(3), FPS)
    assert chain == [] and all(r.scene is None for r in res)
    assert all(r.candidates == (1, 2, 3) and r.flags for r in res)


def test_unreliable_utterance_ignored():
    utts = [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아", p=0.2)]
    res, chain = align.align(SC, utts, segs(2), FPS)
    assert chain == []


def test_two_scene_anchors_in_one_cut_not_decided():
    utts = [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아"), U(1.5, "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다")]
    res, _ = align.align(SC, utts, segs(2), FPS)
    assert res[0].scene is None and res[0].candidates == (1, 2) and res[0].flags


def test_single_scene_scenario():
    sc = scenario.parse(["S#1. 가 (실외/낮)", "가나", "바람이 불어오는 언덕에서 우리 만나자고 했잖아"])
    res, _ = align.align(sc, [U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아")], segs(2), FPS)
    assert res[0].scene == 1


def test_align_does_not_depend_on_input_order():
    utts = [U(13.0, "오늘 저녁에는 따뜻한 국수를 끓여서 먹어야겠다"), U(1.0, "바람이 불어오는 언덕에서 우리 만나자고 했잖아"),
            U(5.0, "바람이 불어오는 언덕에서 우리 만나자고")]
    a, _ = align.align(SC, utts, segs(8), FPS)
    b, _ = align.align(SC, sorted(utts, key=lambda u: u.start), segs(8), FPS)
    assert [(r.scene, r.basis) for r in a] == [(r.scene, r.basis) for r in b]
    assert a[0].scene == 1 and a[6].scene == 2
