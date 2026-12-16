"""검수 화면 스모크 시험(합성 세션)."""
import time

import pytest
from test_pipeline import FakeReader, opts, quiet_transcribe, video  # noqa: F401

from shotlist_generator import pipeline


@pytest.fixture
def app(tmp_path):
    tk = pytest.importorskip("tkinter")
    from shotlist_generator.ui.app import App
    try:
        a = App(settings_path=tmp_path / "s.json")
    except tk.TclError:
        pytest.skip("화면을 열 수 없는 환경")
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


@pytest.fixture
def screen(app, video, tmp_path):  # noqa: F811
    session = pipeline.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    session.review.rows[0].reasons = ["시험 사유"]
    session.review._original[0]["reasons"] = ["시험 사유"]  # 분석 결과가 이미 사유를 가진 상태로
    app.screens["review"].load(session)
    app.show("review")
    app.update()
    return app.screens["review"]


def test_review_lists_all_cuts_and_flag_filter(screen):
    assert len(screen.tree.get_children()) == 3
    screen.set_filter(True)
    assert len(screen.tree.get_children()) == screen.review.flagged_count
    screen.set_filter(False)
    assert len(screen.tree.get_children()) == 3


def test_search_filters_and_marks_columns(screen):
    screen.review.set_cell(1, "bg", "교실")
    screen.reload()
    screen.query.set("교실")
    screen._run_search()
    assert screen.shown == [1]
    assert "● bg" in screen.tree.heading("bg", "text")


def test_cell_edit_undo_redo(screen):
    screen.select_only(0)
    screen.update()
    screen.review.set_cell(0, "time", "낮")
    screen.refresh_rows([0])
    assert screen.tree.set("0", "time") == "낮" and screen.review.modified_count == 1
    screen.undo()
    assert screen.tree.set("0", "time") == "" and screen.review.modified_count == 0
    screen.redo()
    assert screen.tree.set("0", "time") == "낮"


def test_resolve_removes_row_from_flag_filter(screen):
    screen.set_filter(True)
    screen.select_only(0)
    screen.update()
    screen._resolve(0)
    assert 0 not in screen.shown and screen.review.rows[0].reasons == []


def test_bulk_panel_for_multi_selection(screen):
    screen.tree.selection_set(["0", "1"])
    screen.update()
    assert "2컷 선택됨" in [w.cget("text") for w in screen.panel.winfo_children() if w.winfo_class() == "Label"][0]


def test_boundary_move_rejects_bad_value_without_crash(screen, monkeypatch):
    shown = []
    monkeypatch.setattr(screen, "_error", shown.append)
    screen._apply_start(1, "abc")
    screen._apply_start(0, "5")
    assert len(shown) == 2
