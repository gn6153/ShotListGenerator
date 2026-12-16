"""화면 1 — 입력(06_UI_SPEC §3)."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .. import inputmodel
from ..pipeline import Options
from ..workspace import check_output_target
from . import theme
from .widgets import Banner, show_problems


class InputScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="App.TFrame")
        self.app = app
        s = app.settings
        self.video = tk.StringVar(value="")
        self.scenario = tk.StringVar(value="")
        self.out_root = tk.StringVar(value=s.out_root)
        self.episode = tk.StringVar(value="")
        self.start_frame = tk.StringVar(value=str(s.start_frame))
        self.fps = tk.StringVar(value=f"{s.fps:g}")
        self.color = tk.StringVar(value=s.label_color)
        self._probe_cache: dict = {}
        self._after = None
        self.state = inputmodel.InputState()

        files = self._card("입력 파일")
        self._path_row(files, "편집 영상", self.video, self._pick_video)
        self._path_row(files, "시나리오 (선택)", self.scenario, self._pick_scenario)
        row = self._path_row(files, "출력 폴더", self.out_root, self._pick_out)
        ttk.Label(row, text="안에 에피소드 폴더를 만들어 저장합니다", style="Hint.TLabel").pack(side="left", padx=(10, 0))
        tpl = ttk.Frame(files, style="Card.TFrame")
        tpl.pack(fill="x", pady=4)
        ttk.Label(tpl, text="샷리스트 양식", style="Card.TLabel", width=14).pack(side="left")
        e = ttk.Entry(tpl, state="readonly")
        e.configure(state="normal")
        e.insert(0, "기본 양식 (내장)")
        e.configure(state="readonly")
        e.pack(side="left", fill="x", expand=True)
        ttk.Button(tpl, text="다른 양식 선택", state="disabled").pack(side="left", padx=(10, 0))
        ttk.Label(files, text="처음부터 줄 필요 없어요. 기본 양식은 앱에 들어 있습니다. 다른 양식 선택은 준비 중입니다.",
                  style="Hint.TLabel").pack(anchor="w", padx=(116, 0))

        cfg = self._card("설정")
        r = ttk.Frame(cfg, style="Card.TFrame")
        r.pack(fill="x", pady=4)
        ttk.Label(r, text="에피소드", style="Card.TLabel", width=14).pack(side="left")
        self.episode_entry = ttk.Entry(r, textvariable=self.episode, width=14)
        self.episode_entry.pack(side="left")
        ttk.Label(r, text="시작 프레임", style="Card.TLabel").pack(side="left", padx=(22, 8))
        ttk.Entry(r, textvariable=self.start_frame, width=7).pack(side="left")
        ttk.Label(r, text="fps", style="Card.TLabel").pack(side="left", padx=(22, 8))
        ttk.Entry(r, textvariable=self.fps, width=6).pack(side="left")
        self.hint = ttk.Label(r, text="", style="Hint.TLabel")
        self.hint.pack(side="left", padx=(16, 0))
        self.episode_msg = ttk.Label(cfg, text="", style="Hint.TLabel", foreground=theme.err_fg)
        self.episode_msg.pack(anchor="w", padx=(116, 0))
        c = ttk.Frame(cfg, style="Card.TFrame")
        c.pack(fill="x", pady=4)
        ttk.Label(c, text="컷 번호 글자색", style="Card.TLabel", width=14).pack(side="left")
        ttk.Entry(c, textvariable=self.color, width=14).pack(side="left")
        ttk.Label(c, text="비워 두면 자동 검출합니다. 못 찾으면 #rrggbb 로 지정하세요.", style="Hint.TLabel").pack(side="left", padx=(10, 0))

        self.banners = ttk.Frame(self, style="App.TFrame")
        self.banners.pack(fill="x", padx=16, pady=(10, 0))
        foot = ttk.Frame(self, style="Bar.TFrame")
        foot.pack(side="bottom", fill="x")
        self.start_button = ttk.Button(foot, text="분석 시작", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="right", padx=16, pady=10)
        self.missing = ttk.Label(foot, text="", style="Hint.TLabel")
        self.missing.pack(side="right", padx=8)

        for var in (self.video, self.scenario, self.out_root, self.episode, self.start_frame, self.fps, self.color):
            var.trace_add("write", lambda *_: self._schedule())
        self.refresh()

    # ---- 구성 ----
    def _card(self, title: str):
        card = tk.Frame(self, background=theme.surface, highlightbackground=theme.line, highlightthickness=1)
        card.pack(fill="x", padx=16, pady=(12, 0))
        inner = ttk.Frame(card, style="Card.TFrame")
        inner.pack(fill="x", padx=16, pady=12)
        ttk.Label(inner, text=title, style="Heading.TLabel").pack(anchor="w", pady=(0, 6))
        return inner

    def _path_row(self, parent, label, var, command):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, style="Card.TLabel", width=14).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="찾아보기", command=command).pack(side="left", padx=(10, 0))
        return row

    # ---- 파일 선택 ----
    def _pick_video(self):
        path = filedialog.askopenfilename(title="편집 영상 선택", initialdir=self.app.settings.video_dir or None,
                                          filetypes=[("영상", "*.mp4 *.mov *.mkv"), ("모든 파일", "*.*")])
        if path:
            self.video.set(path)
            self.app.settings.video_dir = str(Path(path).parent)

    def _pick_scenario(self):
        path = filedialog.askopenfilename(title="시나리오 선택", initialdir=self.app.settings.scenario_dir or None,
                                          filetypes=[("Word 문서", "*.docx"), ("모든 파일", "*.*")])
        if path:
            self.scenario.set(path)
            self.app.settings.scenario_dir = str(Path(path).parent)

    def _pick_out(self):
        path = filedialog.askdirectory(title="출력 폴더 선택", initialdir=self.out_root.get() or None)
        if path:
            self.out_root.set(path)

    # ---- 판정 ----
    def _schedule(self):
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(200, self.refresh)

    def _info(self, video: str):
        path = Path(video.strip()) if video.strip() else None
        if path is None or not path.is_file():
            return None
        try:
            key = (str(path), path.stat().st_mtime_ns)
        except OSError:
            return None
        if key not in self._probe_cache:
            self._probe_cache[key] = inputmodel.probe_video(path)
        return self._probe_cache[key]

    def refresh(self):
        self._after = None
        st = inputmodel.evaluate(self.video.get(), self.scenario.get(), self.out_root.get(), self.episode.get(),
                                 self.start_frame.get(), self.fps.get(), self.color.get(), self.app.env,
                                 self._info(self.video.get()))
        self.state = st
        self.hint.configure(text=st.hint)
        self.episode_msg.configure(text=st.episode_error)
        self.episode_entry.configure(style="Error.TEntry" if st.episode_error else "TEntry")
        for child in self.banners.winfo_children():
            child.destroy()
        for m in st.errors:
            Banner(self.banners, "err", m).pack(fill="x", pady=(0, 6))
        for m in st.warnings:
            Banner(self.banners, "warn", m).pack(fill="x", pady=(0, 6))
        if st.ok_line:
            Banner(self.banners, "ok", st.ok_line).pack(fill="x", pady=(0, 6))
        self.start_button.configure(state="normal" if st.can_start else "disabled")
        self.missing.configure(text=("먼저 선택해 주세요: " + ", ".join(st.missing)) if st.missing else "")
        self.app.header.set_info("")

    # ---- 시작 ----
    def options(self) -> Options:
        scen = self.scenario.get().strip()
        return Options(
            video=Path(self.video.get().strip()), out_root=Path(self.out_root.get().strip()), episode=self.episode.get().strip(),
            scenario=Path(scen) if scen else None, start_frame=int(self.start_frame.get()),
            expected_fps=float(self.fps.get()), label_color=inputmodel.parse_color(self.color.get()))

    def start(self):
        self.refresh()
        if not self.state.can_start:
            return
        problems = check_output_target(self.out_root.get().strip(), self.episode.get().strip())
        if problems:  # 시작을 눌렀을 때만 모달로 한꺼번에 알린다
            show_problems(self, "입력을 확인해 주세요", [p.message for p in problems])
            return
        self.app.save_settings_from(self)
        self.app.start_analysis(self.options())
