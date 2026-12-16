"""화면 2 — 분석(06_UI_SPEC §4). 별도 프로세스의 진행 메시지를 받아 보여 준다."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import theme
from .widgets import Banner, show_problems
from .worker import Job

# (stage, 표시 이름). 시나리오 정렬은 pipeline이 video 끝~thumbs 시작 사이에 하며 따로 신호가 없어 video 100% 직후로 본다.
ROWS = (("video", "영상 분석 (컷 번호 · 자막 읽기)"), ("speech", "음성 인식"), ("align", "시나리오 정렬"),
        ("thumbs", "썸네일 만들기"), ("export", "정리"))
# 전체 진행률 가중치(실측 후 조정). speech는 video와 겹쳐 가중치 없이 둘 중 늦은 쪽을 video 구간에 쓴다.
WEIGHTS = {"video": 0.60, "align": 0.05, "thumbs": 0.30, "export": 0.05}
POLL_MS = 150


def overall(fractions: dict[str, float], speech_used: bool) -> float:
    """단계별 진행(0~1)에서 전체 진행률(0~1)을 계산한다."""
    video = fractions.get("video", 0.0)
    if speech_used:
        video = min(video, fractions.get("speech", 0.0))
    total = WEIGHTS["video"] * video
    total += WEIGHTS["align"] * (1.0 if fractions.get("thumbs", 0.0) > 0 or fractions.get("export", 0.0) > 0 else 0.0)
    total += WEIGHTS["thumbs"] * fractions.get("thumbs", 0.0) + WEIGHTS["export"] * fractions.get("export", 0.0)
    return max(0.0, min(1.0, total))


def clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}분 {s % 60:02d}초" if s >= 60 else f"{s}초"


class AnalysisScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="App.TFrame")
        self.app = app
        self.job: Job | None = None
        self.fractions: dict[str, float] = {}
        self.speech_used = True
        self._after = None
        fonts = app.fonts

        card = tk.Frame(self, background=theme.surface, highlightbackground=theme.line, highlightthickness=1)
        card.place(relx=0.5, rely=0.1, anchor="n", width=640)
        inner = ttk.Frame(card, style="Card.TFrame")
        inner.pack(fill="both", padx=28, pady=24)
        ttk.Label(inner, text="컷과 샷리스트 초안을 만들고 있습니다", style="Card.TLabel", font=fonts["font_bold"],
                  foreground=theme.text).pack(anchor="w")
        self.bar = ttk.Progressbar(inner, maximum=1000, mode="determinate")
        self.bar.pack(fill="x", pady=(14, 4))
        self.percent = ttk.Label(inner, text="", style="Hint.TLabel")
        self.percent.pack(anchor="w")
        self.rows: dict[str, tuple[tk.Label, tk.Label]] = {}
        table = ttk.Frame(inner, style="Card.TFrame")
        table.pack(fill="x", pady=(14, 0))
        for stage, name in ROWS:
            row = ttk.Frame(table, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            mark = tk.Label(row, text="○", width=2, background=theme.surface, foreground=theme.mute, font=fonts["font_body"])
            mark.pack(side="left")
            tk.Label(row, text=name, background=theme.surface, foreground=theme.sub, font=fonts["font_body"]).pack(side="left")
            state = tk.Label(row, text="대기", background=theme.surface, foreground=theme.mute, font=fonts["font_body"])
            state.pack(side="right")
            self.rows[stage] = (mark, state)
        self.warnings = ttk.Frame(inner, style="Card.TFrame")
        self.warnings.pack(fill="x", pady=(10, 0))
        foot = ttk.Frame(inner, style="Card.TFrame")
        foot.pack(fill="x", pady=(16, 0))
        self.cancel_button = ttk.Button(foot, text="취소", command=self.cancel)
        self.cancel_button.pack(side="right")
        self.hint = ttk.Label(foot, text="취소하면 결과는 저장되지 않고 원본 파일은 그대로 둡니다.", style="Hint.TLabel",
                              wraplength=480, justify="left")
        self.hint.pack(side="left")

    # ---- 시작 / 진행 ----
    def start(self, options, job: Job | None = None) -> None:
        self.fractions = {}
        self.speech_used = options.use_speech
        self.warned = False
        for child in self.warnings.winfo_children():
            child.destroy()
        self.cancel_button.configure(state="normal", text="취소")
        self.hint.configure(text="취소하면 결과는 저장되지 않고 원본 파일은 그대로 둡니다.")
        self._paint()
        self.job = job or Job(options)
        self._after = self.after(POLL_MS, self._tick)

    def _tick(self) -> None:
        self._after = None
        job = self.job
        if job is None:
            return
        for message in job.poll():
            kind = message[0]
            if kind == "progress":
                self.fractions[message[1]] = message[2]
            elif kind == "done":
                self._finish_done(message[1])
                return
            elif kind == "error":
                self._finish_error(message[1])
                return
            elif kind == "cancelled":
                self._finish_cancelled()
                return
        self._paint()
        self._after = self.after(POLL_MS, self._tick)

    def _paint(self) -> None:
        f = self.fractions
        value = overall(f, self.speech_used)
        self.bar.configure(value=value * 1000)
        elapsed = self.job.elapsed() if self.job else 0.0
        self.percent.configure(text=f"{int(value * 100)}% · 경과 {clock(elapsed)}")
        video_done = f.get("video", 0.0) >= 1.0
        speech_done = (not self.speech_used) or f.get("speech", 0.0) >= 1.0
        states = {
            "video": f.get("video", 0.0),
            "speech": f.get("speech", 0.0) if self.speech_used else None,
            "align": 1.0 if (f.get("thumbs", 0.0) > 0 or f.get("export", 0.0) > 0) else (0.01 if video_done and speech_done else 0.0),
            "thumbs": f.get("thumbs", 0.0),
            "export": f.get("export", 0.0),
        }
        for stage, (mark, label) in self.rows.items():
            v = states[stage]
            if v is None:
                mark.configure(text="–", foreground=theme.mute)
                label.configure(text="사용 안 함", foreground=theme.mute)
            elif v >= 1.0:
                mark.configure(text="●", foreground=theme.ok_fg)
                label.configure(text="완료", foreground=theme.ok_fg)
            elif v > 0:
                mark.configure(text="◐", foreground=theme.primary_hover)
                label.configure(text=f"{int(v * 100)}%" if stage != "align" else "진행 중", foreground=theme.text)
            else:
                mark.configure(text="○", foreground=theme.mute)
                label.configure(text="대기", foreground=theme.mute)

    # ---- 끝 ----
    def cancel(self) -> None:
        if self.job is None or self.job.cancel_at is not None:
            return
        self.job.request_cancel()
        self.cancel_button.configure(state="disabled", text="취소하는 중…")
        self.hint.configure(text="멈추는 중입니다. 음성 인식은 몇 초 늦게 멈출 수 있어요.")

    def _finish_done(self, session) -> None:
        self.job = None
        self.app.analysis_done(session)

    def _finish_error(self, text: str) -> None:
        self.job = None
        show_problems(self, "분석하지 못했습니다", [text])
        self.app.analysis_ended()

    def _finish_cancelled(self) -> None:
        self.job = None
        self.app.analysis_ended()

    def stop_now(self) -> None:
        """창을 닫을 때: 작업을 중지하고 이번 실행이 만든 폴더를 정리한다."""
        if self._after is not None:
            self.after_cancel(self._after)
            self._after = None
        if self.job is not None:
            self.job.kill()
            self.job = None

    def add_warnings(self, messages: list[str]) -> None:
        for m in messages:
            Banner(self.warnings, "warn", m).pack(fill="x", pady=(0, 6))
