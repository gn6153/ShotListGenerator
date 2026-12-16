"""화면 4 — 저장(06_UI_SPEC §6)."""
from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .. import pipeline
from . import theme
from .widgets import Banner, confirm, show_problems


def free_name(folder: Path, base: str) -> str:
    """base.xlsx가 이미 있으면 base_2.xlsx, base_3.xlsx … 중 비어 있는 이름."""
    stem = Path(base).stem
    n = 2
    while (folder / f"{stem}_{n}.xlsx").exists():
        n += 1
    return f"{stem}_{n}.xlsx"


def open_folder(path: Path) -> None:
    try:
        os.startfile(str(path))  # noqa: S606 - 사용자가 누른 버튼에서만, 우리가 만든 폴더만
    except OSError:
        pass


class SaveScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="App.TFrame")
        self.app = app
        self.session = None
        self.fonts = app.fonts
        self.card = tk.Frame(self, background=theme.surface, highlightbackground=theme.line, highlightthickness=1)
        self.card.place(relx=0.5, rely=0.08, anchor="n", width=680)
        self.inner = ttk.Frame(self.card, style="Card.TFrame")
        self.inner.pack(fill="both", padx=28, pady=24)
        foot = ttk.Frame(self, style="Bar.TFrame")
        foot.pack(side="bottom", fill="x")
        self.back_button = ttk.Button(foot, text="이전: 검수", command=lambda: app.show("review"))
        self.back_button.pack(side="left", padx=16, pady=10)
        self.save_button = ttk.Button(foot, text="저장", style="Primary.TButton", command=self.save)
        self.save_button.pack(side="right", padx=16, pady=10)
        self.new_button = ttk.Button(foot, text="새 분석", command=app.new_analysis)
        self.new_button.pack(side="right")
        self.saved_path: Path | None = None

    def load(self, session) -> None:
        self.session, self.saved_path = session, None
        for child in self.inner.winfo_children():
            child.destroy()
        review = session.review
        rows = session.rows
        total = sum(r.length for r in rows)
        problems = review.check()
        ttk.Label(self.inner, text="저장 전 확인", style="Card.TLabel", font=self.fonts["font_bold"], foreground=theme.text).pack(anchor="w")
        if problems:
            for p in problems:
                Banner(self.inner, "err", p).pack(fill="x", pady=(10, 0))
        else:
            Banner(self.inner, "ok", f"컷 {len(rows)}개 · 길이 합계 {total:,}프레임 = 영상 전체 프레임 ✔").pack(fill="x", pady=(10, 0))
        if review.flagged_count:
            Banner(self.inner, "warn", f"검수 필요가 {review.flagged_count}컷 남아 있습니다. 그대로 저장하면 비고(P열)에 적힙니다.").pack(fill="x", pady=(8, 0))
        ttk.Label(self.inner, text="저장 위치", style="Card.TLabel").pack(anchor="w", pady=(16, 4))
        row = ttk.Frame(self.inner, style="Card.TFrame")
        row.pack(fill="x")
        entry = ttk.Entry(row)
        entry.insert(0, str(session.xlsx))
        entry.configure(state="readonly")
        entry.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="폴더 열기", command=lambda: open_folder(session.folder)).pack(side="left", padx=(10, 0))
        ttk.Label(self.inner, text="같은 폴더의 thumbs/ 안 manifest.csv는 구글 시트에 썸네일을 넣는 스크립트용입니다.",
                  style="Hint.TLabel").pack(anchor="w", pady=(6, 0))
        self.result = ttk.Frame(self.inner, style="Card.TFrame")
        self.result.pack(fill="x", pady=(12, 0))
        self.save_button.configure(state="disabled" if problems else "normal", text="저장")
        self.back_button.configure(state="normal")
        self.new_button.configure(state="normal")

    def save(self) -> None:
        s = self.session
        filename = None
        if s.xlsx.exists():  # 분석 뒤에 같은 이름이 생겼다: 덮어쓰지 않고 묻는다
            alt = free_name(s.folder, s.xlsx.name)
            answer = confirm(self, "같은 이름의 파일이 있습니다", f"{s.xlsx.name} 파일이 이미 있어 덮어쓰지 않습니다.\n{alt} 로 저장할까요?",
                             [("alt", "다른 이름으로 저장"), ("cancel", "취소")], default="alt", cancel_key="cancel")
            if answer != "alt":
                return
            filename = alt
        self.save_button.configure(state="disabled", text="저장하는 중…")
        self.back_button.configure(state="disabled")
        self.update_idletasks()
        try:
            path = pipeline.save(s, filename)
        except pipeline.AnalysisError as error:
            show_problems(self, "저장하지 못했습니다", [str(error)])
            self.save_button.configure(state="normal", text="저장")
            self.back_button.configure(state="normal")
            return
        except Exception as error:  # noqa: BLE001
            show_problems(self, "저장하지 못했습니다", [f"예기치 못한 오류입니다 ({type(error).__name__})"])
            self.save_button.configure(state="normal", text="저장")
            self.back_button.configure(state="normal")
            return
        self.saved_path = path
        for child in self.result.winfo_children():
            child.destroy()
        count = len(list((s.folder / "thumbs").glob("*.jpg")))
        Banner(self.result, "ok", f"저장 완료: {path.name} (썸네일 {count}개 포함)").pack(fill="x")
        ttk.Button(self.result, text="폴더 열기", command=lambda: open_folder(s.folder)).pack(anchor="w", pady=(8, 0))
        self.save_button.configure(state="disabled", text="저장 완료")
        self.app.header.set_step(3, 4)
