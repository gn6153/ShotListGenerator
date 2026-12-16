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


def test_free_name(tmp_path):
    from shotlist_generator.ui.save_screen import free_name
    (tmp_path / "A.xlsx").write_text("x")
    assert free_name(tmp_path, "A.xlsx") == "A_2.xlsx"
    (tmp_path / "A_2.xlsx").write_text("x")
    assert free_name(tmp_path, "A.xlsx") == "A_3.xlsx"


def test_save_screen_saves_and_blocks_second_save(app, screen):
    app.session = screen.session
    app.go_save()
    save = app.screens["save"]
    assert str(save.save_button.cget("state")) == "normal"
    save.save()
    assert screen.session.saved and screen.session.xlsx.exists()
    assert str(save.save_button.cget("state")) == "disabled"


def test_save_screen_blocks_when_lengths_inconsistent(app, screen):
    screen.review.rows[0].length += 1
    app.session = screen.session
    app.go_save()
    assert str(app.screens["save"].save_button.cget("state")) == "disabled"


def test_existing_file_is_not_overwritten(app, screen, monkeypatch):
    from shotlist_generator.ui import save_screen
    app.session = screen.session
    app.go_save()
    screen.session.xlsx.write_bytes(b"user file")
    monkeypatch.setattr(save_screen, "confirm", lambda *a, **k: "alt")
    app.screens["save"].save()
    assert screen.session.xlsx.read_bytes() == b"user file"
    assert (screen.session.folder / "EP1_샷리스트_2.xlsx").exists() or any(
        p.name.endswith("_2.xlsx") for p in screen.session.folder.iterdir())
