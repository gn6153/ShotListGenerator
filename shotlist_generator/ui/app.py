"""앱 창: 머리줄 + 화면 전환(입력 · 분석 · 검수 · 저장)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import inputmodel, settings
from . import theme
from .analysis_screen import AnalysisScreen
from .input_screen import InputScreen
from .review_screen import ReviewScreen
from .save_screen import SaveScreen
from .widgets import Header, confirm


class App(tk.Tk):
    def __init__(self, settings_path=None):
        theme.enable_dpi_awareness()
        theme.set_app_id()
        super().__init__()
        self.title("ShotList Generator")
        theme.install(self)
        theme.set_icon(self)
        self.settings_path = settings_path
        self.settings = settings.load(settings_path)
        self.env = inputmodel.environment()
        self.minsize(*theme.minimum_window)
        self.geometry(self.settings.window or f"{theme.window[0]}x{theme.window[1]}")
        self.header = Header(self)
        self.header.pack(fill="x")
        tk.Frame(self, background=theme.line, height=1).pack(fill="x")
        self.body = ttk.Frame(self, style="App.TFrame")
        self.body.pack(fill="both", expand=True)
        self.screens: dict[str, ttk.Frame] = {}
        self.session = None
        self.add_screen("input", InputScreen(self.body, self))
        self.add_screen("analysis", AnalysisScreen(self.body, self))
        self.add_screen("review", ReviewScreen(self.body, self))
        self.add_screen("save", SaveScreen(self.body, self))
        self.show("input")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def add_screen(self, name: str, frame: ttk.Frame) -> None:
        self.screens[name] = frame
        frame.place(relx=0, rely=0, relwidth=1, relheight=1)

    STEP_OF = {"input": 0, "analysis": 1, "review": 2, "save": 3}

    def show(self, name: str, reached: int | None = None) -> None:
        self.screens[name].tkraise()
        self.header.set_step(self.STEP_OF[name], reached)
        self.current = name

    def save_settings_from(self, screen: InputScreen) -> None:
        s = self.settings
        s.out_root = screen.out_root.get().strip()
        try:
            s.start_frame = int(screen.start_frame.get())
            s.fps = float(screen.fps.get())
        except ValueError:
            pass
        s.label_color = screen.color.get().strip()
        settings.save(s, self.settings_path)

    def start_analysis(self, options, job=None) -> None:
        self.header.set_info(f"{options.episode} · {options.expected_fps:g} fps")
        self.show("analysis")
        self.screens["analysis"].start(options, job)

    def analysis_done(self, session) -> None:
        """분석이 끝났다: 검수 화면으로."""
        self.session = session
        self.screens["review"].load(session)
        self.show("review")
        warnings = session.analysis.warnings
        if warnings:
            from .widgets import show_problems
            show_problems(self, "분석은 끝났지만 확인할 것이 있습니다", list(warnings))

    def go_save(self) -> None:
        self.screens["save"].load(self.session)
        self.show("save", reached=3)

    def new_analysis(self) -> None:
        """검수 중 새 분석: 저장하지 않은 결과 폴더는 지우므로 먼저 묻는다."""
        if self.session is not None and not self.session.saved:
            answer = confirm(self, "새 분석을 시작할까요?", "저장하지 않은 검수 결과는 사라지고, 이번 분석이 만든 폴더도 지웁니다.",
                             [("new", "결과를 버리고 새 분석"), ("stay", "계속 검수")], default="stay", cancel_key="stay")
            if answer != "new":
                return
            from .. import pipeline
            pipeline.discard(self.session)
        self.session = None
        self.show("input")

    def analysis_ended(self) -> None:
        """취소 또는 실패: 입력 화면으로(입력 값은 그대로)."""
        self.show("input")

    def close(self) -> None:
        if getattr(self, "current", "") in ("review", "save") and self.session is not None and not self.session.saved:
            answer = confirm(self, "저장하지 않고 닫을까요?", "검수한 내용은 저장되지 않고, 이번 분석이 만든 폴더도 지웁니다.",
                             [("quit", "버리고 닫기"), ("stay", "계속 작업")], default="stay", cancel_key="stay")
            if answer != "quit":
                return
            from .. import pipeline
            pipeline.discard(self.session)
        if getattr(self, "current", "") == "analysis":
            answer = confirm(self, "분석을 중단할까요?", "분석 중입니다. 지금 닫으면 이번 분석 결과는 저장되지 않습니다.",
                             [("stop", "중단하고 닫기"), ("stay", "계속 분석")], default="stay", cancel_key="stay")
            if answer != "stop":
                return
            self.screens["analysis"].stop_now()
        self.settings.window = self.geometry()
        settings.save(self.settings, self.settings_path)
        self.destroy()


def main() -> None:
    App().mainloop()
