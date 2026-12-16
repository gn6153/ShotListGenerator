import pytest

from shotlist_generator.review import BulkEdit, EditError, ReviewSession, split_entries
from shotlist_generator.shots import ShotRow


def make(n=5, length=10):
    rows = []
    for i in range(n):
        rows.append(ShotRow(i + 1, f"{110 + i * 10:04d}", 101, length, video_start=i * length,
                            time="낮", bg="숲속", chr=["주인공A", "동료B"] if i % 2 == 0 else ["동료B"], prp=["돌"] if i == 1 else []))
    rows[2].reasons = ["페이드 경계"]
    rows[2].memo = "내 메모"
    return ReviewSession(rows, total_frames=n * length)


def test_set_cell_and_modified_count_and_original_kept():
    s = make()
    assert s.modified_count == 0
    assert s.set_cell(0, "time", " 밤 ") == 1
    assert s.rows[0].time == "밤" and s.original(0, "time") == "낮"
    assert s.modified_count == 1
    assert s.set_cell(0, "time", "밤") == 0  # 같은 값은 수정이 아니다


def test_list_cell_accepts_text_with_separators_and_dedupes():
    s = make()
    s.set_cell(1, "chr", "가나, 다라\n가나 / 마바")
    assert s.rows[1].chr == ["가나", "다라", "마바"]
    assert split_entries("a,b\n\n b ,c") == ["a", "b", "c"]


def test_non_editable_cell_rejected():
    s = make()
    with pytest.raises(EditError):
        s.set_cell(0, "length", 5)
    with pytest.raises(EditError):
        s.set_cell(0, "cut_label", "x")


def test_undo_redo_roundtrip_and_redo_cleared_by_new_edit():
    s = make()
    s.set_cell(0, "bg", "협곡")
    s.set_cell(0, "bg", "초원")
    assert s.undo() and s.rows[0].bg == "협곡"
    assert s.redo() and s.rows[0].bg == "초원"
    s.undo()
    s.set_cell(0, "time", "밤")
    assert not s.can_redo
    assert s.undo() and s.undo() and s.rows[0].bg == "숲속"
    assert not s.undo()


def test_undo_limit():
    s = make()
    for i in range(250):
        s.set_cell(0, "memo", f"m{i}")
    n = 0
    while s.undo():
        n += 1
    assert n == 200


def test_resolve_clears_only_tool_reasons_keeps_memo():
    s = make()
    assert s.flagged_count == 1
    s.resolve(2)
    assert s.rows[2].reasons == [] and s.rows[2].memo == "내 메모" and s.rows[2].note == "내 메모"
    assert s.flagged_count == 0 and s.modified_count == 1
    s.undo()
    assert s.rows[2].note == "검수 필요: 페이드 경계\n내 메모"


def test_revert_cell_to_original_is_undoable():
    s = make()
    s.set_cell(1, "prp", "카드")
    s.revert_cell(1, "prp")
    assert s.rows[1].prp == ["돌"] and s.modified_count == 0
    s.undo()
    assert s.rows[1].prp == ["카드"]


def test_bulk_set_time_bg_only_nonempty():
    s = make()
    n = s.apply_bulk([0, 1, 2], BulkEdit(time="밤"))
    assert n == 3 and all(s.rows[i].time == "밤" for i in (0, 1, 2)) and s.rows[0].bg == "숲속"
    assert s.undo() and s.rows[0].time == "낮"  # 한 번의 되돌리기


def test_bulk_replace_whole_entry_only():
    s = make()
    s.rows[3].chr = ["주인공A2", "동료B"]
    s.rows[4].prp = ["주인공A"]  # 다른 분류의 같은 글자는 건드리지 않는다
    edit = BulkEdit(field="chr", mode="replace", value="주인공A", new_value="주인공 A(청년)")
    prev = s.preview_bulk(list(range(5)), edit)
    assert prev.changed == [0, 2, 4] and prev.total_selected == 5 and prev.flagged_included == 1
    s.apply_bulk(list(range(5)), edit)
    assert s.rows[0].chr == ["주인공 A(청년)", "동료B"]
    assert s.rows[3].chr == ["주인공A2", "동료B"] and s.rows[4].prp == ["주인공A"]


def test_bulk_replace_merges_duplicates():
    s = make()
    s.apply_bulk([0], BulkEdit(field="chr", mode="replace", value="주인공A", new_value="동료B"))
    assert s.rows[0].chr == ["동료B"]


def test_bulk_add_and_remove():
    s = make()
    assert s.apply_bulk([0, 1], BulkEdit(field="prp", mode="add", value="카드")) == 2
    assert s.rows[1].prp == ["돌", "카드"] and s.rows[0].prp == ["카드"]
    assert s.apply_bulk([0, 1], BulkEdit(field="prp", mode="add", value="카드")) == 0  # 이미 있음
    assert s.apply_bulk([0, 1], BulkEdit(field="prp", mode="remove", value="카드")) == 2
    assert s.rows[1].prp == ["돌"]


def test_bulk_preview_zero_and_invalid():
    s = make()
    assert s.preview_bulk([0, 1], BulkEdit(field="chr", mode="remove", value="없는항목")).changed == []
    with pytest.raises(EditError):
        s.preview_bulk([0], BulkEdit(field="dialogue", mode="add", value="x"))
    assert s.apply_bulk([0], BulkEdit()) == 0


def test_search_columns_case_insensitive_and_flag_filter():
    s = make()
    s.rows[0].dialogue = "Hello 안녕"
    r = s.search("hello")
    assert [(m.index, m.columns) for m in r] == [(0, ("dialogue",))]
    assert [m.index for m in s.search("주인공A")] == [0, 2, 4]
    assert [m.index for m in s.search("0120")] == [1]
    assert [m.index for m in s.search("", only_flagged=True)] == [2]
    assert s.search("없는말") == []
    assert len(s.search("  ")) == 5


def test_move_boundary_keeps_total_and_marks_thumbnail_dirty():
    s = make()
    assert s.move_boundary(2, 15) == 2
    assert [r.length for r in s.rows] == [10, 5, 15, 10, 10]
    assert s.rows[2].video_start == 15 and sum(r.length for r in s.rows) == 50
    assert s.thumbnail_dirty() == [2] and s.check() == []
    s.undo()
    assert [r.length for r in s.rows] == [10] * 5 and s.thumbnail_dirty() == []


@pytest.mark.parametrize("index,start,msg", [
    (0, 5, "첫 컷"), (2, 30, "끝"), (2, 10, "앞 컷"), (2, 9, "앞 컷"), (9, 1, "첫 컷"),
])
def test_move_boundary_rejected(index, start, msg):
    s = make()
    with pytest.raises(EditError, match=msg):
        s.move_boundary(index, start)
    assert s.modified_count == 0


def test_check_detects_broken_invariants():
    s = make()
    s.rows[1].length = 9
    problems = s.check()
    assert any("합계" in p for p in problems)
    assert any("이어지지" in p for p in problems)
