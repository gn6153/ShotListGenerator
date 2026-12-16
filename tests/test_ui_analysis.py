"""분석 작업 실행기와 분석 화면(합성 데이터, 가짜 작업 본체)."""
import time
from pathlib import Path

import pytest

from shotlist_generator.cancel import Cancelled
from shotlist_generator.pipeline import Options
from shotlist_generator.ui import analysis_screen, worker


def opts(tmp_path, episode="EP1"):
    return Options(video=tmp_path / "v.mp4", out_root=tmp_path, episode=episode, expected_fps=24.0)


def fake_done(options, out, cancel):
    out.put(("progress", "video", 0.5))
    out.put(("done", "SESSION"))


def fake_error(options, out, cancel):
    out.put(("error", "문제가 있습니다"))


def fake_wait_cancel(options, out, cancel):
    (options.out_root / options.episode).mkdir()
    while not cancel.is_set():
        time.sleep(0.01)
    out.put(("cancelled",))


def fake_hang(options, out, cancel):
    (options.out_root / options.episode).mkdir()
    time.sleep(5)


def drain(job, timeout=3.0):
    got = []
    end = time.monotonic() + timeout
    while time.monotonic() < end and not job.finished:
        got += job.poll()
        time.sleep(0.01)
    return got


def test_overall_progress_monotonic_and_bounded():
    assert analysis_screen.overall({}, True) == 0.0
    mid = analysis_screen.overall({"video": 1.0, "speech": 0.5}, True)
    assert mid == pytest.approx(0.30)  # 음성이 늦으면 늦은 쪽 기준
    assert analysis_screen.overall({"video": 1.0, "speech": 1.0}, True) == pytest.approx(0.60)
    assert analysis_screen.overall({"video": 1.0, "speech": 0.0}, False) == pytest.approx(0.60)  # 음성 미사용
    full = analysis_screen.overall({"video": 1.0, "speech": 1.0, "thumbs": 1.0, "export": 1.0}, True)
    assert full == pytest.approx(1.0)


def test_clock_format():
    assert analysis_screen.clock(7) == "7초"
    assert analysis_screen.clock(125) == "2분 05초"


def test_job_done_and_error(tmp_path):
    job = worker.Job(opts(tmp_path), in_process=True, target=fake_done)
    got = drain(job)
    assert ("progress", "video", 0.5) in got and ("done", "SESSION") in got
    job = worker.Job(opts(tmp_path), in_process=True, target=fake_error)
    assert ("error", "문제가 있습니다") in drain(job)


def test_job_cancel_cooperative(tmp_path):
    job = worker.Job(opts(tmp_path), in_process=True, target=fake_wait_cancel)
    time.sleep(0.1)
    job.request_cancel()
    assert ("cancelled",) in drain(job)


def test_job_force_kill_cleans_only_own_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "FORCE_AFTER", 0.0)
    job = worker.Job(opts(tmp_path, "NEW"), in_process=True, target=fake_hang)
    time.sleep(0.1)
    assert (tmp_path / "NEW").exists()
    job.request_cancel()
    time.sleep(0.05)
    assert ("cancelled",) in job.poll()
    assert not (tmp_path / "NEW").exists()  # 이번 실행이 만든 폴더는 지운다


def test_job_does_not_remove_preexisting_folder(tmp_path):
    (tmp_path / "OLD").mkdir()
    (tmp_path / "OLD" / "keep.txt").write_text("x")
    job = worker.Job(opts(tmp_path, "OLD"), in_process=True, target=fake_done)
    job.clean()
    assert (tmp_path / "OLD" / "keep.txt").exists()


def test_target_converts_errors_without_leaking_text(tmp_path, monkeypatch):
    import queue
    import threading

    def boom(*a, **k):
        raise ValueError("대사 원문이 들어간 오류")

    monkeypatch.setattr(worker, "prepare", boom)
    out = queue.Queue()
    worker._target(opts(tmp_path), out, threading.Event())
    kind, text = out.get_nowait()
    assert kind == "error" and "원문" not in text and "ValueError" in text


def test_target_reports_cancel(tmp_path, monkeypatch):
    import queue
    import threading

    def stop(*a, **k):
        raise Cancelled()

    monkeypatch.setattr(worker, "prepare", stop)
    out = queue.Queue()
    worker._target(opts(tmp_path), out, threading.Event())
    assert out.get_nowait() == ("cancelled",)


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


def pump(app, seconds=1.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        time.sleep(0.01)


def test_app_analysis_flow_error_returns_to_input(app, tmp_path, monkeypatch):
    monkeypatch.setattr(analysis_screen, "show_problems", lambda *a, **k: None)
    job = worker.Job(opts(tmp_path), in_process=True, target=fake_error)
    app.start_analysis(opts(tmp_path), job)
    assert app.current == "analysis"
    pump(app, 0.8)
    assert app.current == "input"


def test_app_cancel_returns_to_input(app, tmp_path):
    job = worker.Job(opts(tmp_path), in_process=True, target=fake_wait_cancel)
    app.start_analysis(opts(tmp_path), job)
    pump(app, 0.2)
    app.screens["analysis"].cancel()
    assert str(app.screens["analysis"].cancel_button.cget("state")) == "disabled"
    pump(app, 0.8)
    assert app.current == "input"
