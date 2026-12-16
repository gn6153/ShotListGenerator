from shotlist_generator import scenario as sc

DOC = [
    "", "시리즈 A", "Episode 1", "",
    "등장 캐릭터",
    "가나, 다라",
    "마바",
    "사아, 자차",
    "", "", "",
    "S# 1. 숲 속 (꿈) (실외/새벽 – 어린 시점 샷)",
    "<(가나)(V.O) 안녕> 가나가 걷는다.",
    "가나(V.O)",
    "(놀란) 안 돼!",
    "다라",
    "응?",
    "다라의 모습이 보인다.",
    "",
    "S#2. 협곡 (실외/낮)",
    "소제목 : 시작",
    "(FLASH) S#1. 문 앞으로 구체가 굴러간다.",
    "워치(E)\t",
    "경보!",
    "마바가 나타난다. 가나는 놀란다.",
    "S#3. 실내 복도 (실내/밤)",
    "나레이션",
    "S#3. 같은 번호",
]


def test_heading_fields_and_notes():
    s = sc.parse_heading("S# 1. 숲 속 (꿈) (실외/새벽 – 어린 시점 샷)")
    assert (s.number, s.place, s.setting, s.time) == (1, "숲 속", "실외", "새벽")
    assert s.notes == ["꿈", "어린 시점 샷"]


def test_heading_without_dot_or_space():
    s = sc.parse_heading("S#12 협곡 (실내/낮)")
    assert (s.number, s.place, s.setting, s.time) == (12, "협곡", "실내", "낮")


def test_heading_without_setting_group():
    s = sc.parse_heading("S#4. 어딘가")
    assert s.setting == "" and s.time == "" and s.place == "어딘가"


def test_non_heading_is_none():
    assert sc.parse_heading("(FLASH) S#1. 문 앞") is None
    assert sc.parse_heading("일반 문장") is None


def test_roster_and_scenes():
    r = sc.parse(DOC)
    assert r.roster == ["가나", "다라", "마바", "사아", "자차"]
    assert [s.number for s in r.scenes] == [1, 2, 3, 3]
    assert r.scenes[0].time == "새벽" and r.scenes[1].time == "낮"


def test_dialogue_pairs_and_tags():
    s = sc.parse(DOC).scene(1)
    d = [l for l in s.lines if l.kind == "dialogue"]
    assert [(l.speaker, l.tag, l.text) for l in d] == [
        ("가나", "V.O", "(놀란) 안 돼!"),
        ("다라", "", "응?"),
    ]
    assert s.speakers == ["가나", "다라"]


def test_tab_and_tag_without_space():
    s = sc.parse(DOC).scene(2)
    d = [l for l in s.lines if l.kind == "dialogue"]
    assert d[0].speaker == "워치" and d[0].tag == "E" and d[0].text == "경보!"


def test_flash_and_marker_kinds_and_origin_index():
    s = sc.parse(DOC).scene(2)
    kinds = [l.kind for l in s.lines]
    assert kinds[:2] == ["marker", "flash"]
    assert all(DOC[l.index].strip() for l in s.lines)  # 원문 위치 보존


def test_flash_is_not_a_new_scene():
    assert [s.number for s in sc.parse(DOC).scenes].count(1) == 1


def test_characters_sources_not_equal_screen_presence():
    r = sc.parse(DOC)
    hits = {h.name: h.sources for h in r.scenes[0].characters(r.roster)}
    assert hits["가나"] == ("action", "speaker")
    assert hits["다라"] == ("action", "speaker")
    assert "마바" not in hits
    hits2 = {h.name: h.sources for h in r.scenes[1].characters(r.roster)}
    assert hits2 == {"마바": ("action",), "가나": ("action",)}


def test_mentions_prefers_longer_name_and_dedupes():
    assert sc.mentions("가나다가나다", ["가나", "가나다"]) == ["가나다"]
    assert sc.mentions("아무도 없다", ["가나"]) == []
    assert sc.mentions("가나", []) == []


def test_warnings_duplicate_and_missing_time():
    w = sc.parse(DOC).warnings
    assert any("S#3" in x and "중복" in x for x in w)
    assert sum("S#3" in x and "시간대" in x for x in w) == 1  # 두 번째 S#3만 시간대 없음


def test_warning_no_scenes():
    assert sc.parse(["그냥", "문서"]).warnings == ["씬 제목(S#N.)을 찾지 못했습니다."]


def test_speaker_label_at_end_is_action():
    r = sc.parse(["S#1. 곳 (실외/낮)", "가나"])
    assert [l.kind for l in r.scenes[0].lines] == ["action"]


def test_speaker_label_before_heading_is_action():
    r = sc.parse(["S#1. 곳 (실외/낮)", "가나", "S#2. 곳 (실외/낮)"])
    assert [l.kind for l in r.scenes[0].lines] == ["action"]


def test_punctuated_line_is_not_speaker():
    r = sc.parse(["S#1. 곳 (실외/낮)", "가나가 걷는다.", "다음 줄"])
    assert [l.kind for l in r.scenes[0].lines] == ["action", "action"]


def test_no_roster_title():
    r = sc.parse(["S#1. 곳 (실외/낮)", "본문입니다."])
    assert r.roster == [] and len(r.scenes) == 1


def test_load_docx(tmp_path):
    import docx

    d = docx.Document()
    for t in DOC:
        d.add_paragraph(t)
    p = tmp_path / "s.docx"
    d.save(p)
    assert [s.number for s in sc.load(p).scenes] == [1, 2, 3, 3]


def test_unlisted_speakers():
    r = sc.parse(DOC)
    assert r.scenes[1].unlisted_speakers(r.roster) == ["워치"]
    assert r.scenes[0].unlisted_speakers(r.roster) == []


def test_review_notes_lists_unlisted_speakers():
    r = sc.parse(DOC)
    assert r.scenes[1].review_notes(r.roster) == ["로스터 외 화자: 워치"]
    assert r.scenes[0].review_notes(r.roster) == []
