"""분석 작업 실행기. 별도 프로세스에서 pipeline.prepare를 돌리고 진행·결과를 큐로 받는다.

프로세스를 쓰는 이유: 중지가 협조적으로 먹지 않을 때(예: 음성 인식 중) 강제 종료할 수 있어야 한다.
메시지(튜플): ("progress", stage, fraction) · ("done", Session) · ("error", 문구) · ("cancelled",)
"""
from __future__ import annotations

import multiprocessing
import queue
import shutil
import threading
import time
from pathlib import Path

from ..cancel import Cancelled
from ..pipeline import AnalysisError, Options, prepare

FORCE_AFTER = 10.0  # 중지 요청 뒤 이 시간(초) 안에 안 끝나면 강제 종료


def _target(options: Options, out, cancel) -> None:
    """프로세스(또는 시험용 스레드) 본체. 오류 문구에는 대사·시나리오 원문을 넣지 않는다."""
    try:
        session = prepare(options, progress=lambda stage, f: out.put(("progress", stage, float(f))),
                          should_cancel=cancel.is_set)
    except Cancelled:
        out.put(("cancelled",))
    except AnalysisError as error:
        out.put(("error", str(error)))
    except Exception as error:  # noqa: BLE001
        out.put(("error", f"예기치 못한 오류로 분석을 마치지 못했습니다 ({type(error).__name__})"))
    else:
        out.put(("done", session))


class Job:
    """한 번의 분석. poll()을 주기적으로 불러 새 메시지를 받는다."""

    def __init__(self, options: Options, in_process: bool = False, target=_target):
        self.options = options
        self.folder = Path(options.out_root) / options.episode
        self.existed = self.folder.exists()
        if in_process:
            self.out, self.cancel = queue.Queue(), threading.Event()
            self.proc = threading.Thread(target=target, args=(options, self.out, self.cancel), daemon=True)
        else:
            ctx = multiprocessing.get_context("spawn")
            self.out, self.cancel = ctx.Queue(), ctx.Event()
            self.proc = ctx.Process(target=target, args=(options, self.out, self.cancel), daemon=True)
        self.started = time.monotonic()
        self.cancel_at: float | None = None
        self.finished = False
        self.proc.start()

    def request_cancel(self) -> None:
        if self.cancel_at is None:
            self.cancel_at = time.monotonic()
            self.cancel.set()

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def poll(self) -> list[tuple]:
        """쌓인 메시지를 모두 돌려준다. 프로세스가 말없이 죽었거나 강제 종료 시점이 되면 마무리 메시지를 만든다."""
        messages: list[tuple] = []
        while True:
            try:
                messages.append(self.out.get_nowait())
            except queue.Empty:
                break
        if any(m[0] in ("done", "error", "cancelled") for m in messages):
            self.finished = True
            return messages
        if self.cancel_at is not None and time.monotonic() - self.cancel_at > FORCE_AFTER and self.proc.is_alive():
            self.kill()
            self.finished = True
            messages.append(("cancelled",))
        elif not self.proc.is_alive() and not self.finished:
            # 마지막 메시지가 늦게 도착했을 수 있어 한 번 더 읽는다
            try:
                messages.append(self.out.get(timeout=0.5))
                self.finished = True
            except queue.Empty:
                self.finished = True
                if self.cancel_at is not None:
                    self.clean()
                    messages.append(("cancelled",))
                else:
                    self.clean()
                    messages.append(("error", "분석 프로세스가 예기치 않게 종료되었습니다."))
        return messages

    def kill(self) -> None:
        """강제 종료하고, 이번 실행이 만든 폴더만 지운다."""
        terminate = getattr(self.proc, "terminate", None)
        if terminate:
            terminate()
        self.proc.join(2)
        self.clean()

    def clean(self) -> None:
        if not self.existed:
            shutil.rmtree(self.folder, ignore_errors=True)
