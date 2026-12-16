"""공용 위젯: 머리줄, 배너, 모달."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import theme

STEPS = ("1 입력", "2 분석", "3 검수", "4 저장")
KINDS = {"warn": (theme.warn_bg, theme.warn_fg), "err": (theme.err_bg, theme.err_fg),
         "info": (theme.info_bg, theme.text), "ok": (theme.ok_bg, theme.ok_fg)}


class Banner(tk.Frame):
    """색 있는 한 줄(또는 여러 줄) 안내. kind: warn · err · info · ok."""

    def __init__(self, parent, kind: str, text: str, **kw):
        bg, fg = KINDS[kind]
        border = {"warn": theme.warn_fg, "err": theme.err_fg, "info": theme.ctl, "ok": theme.ok_line}[kind]
        super().__init__(parent, background=bg, highlightbackground=border, highlightcolor=border, highlightthickness=1, **kw)
        self.label = tk.Label(self, text=text, background=bg, foreground=fg, anchor="w", justify="left",
                              font=parent.winfo_toplevel().fonts["font_body"], padx=12, pady=7)
        self.label.pack(fill="x")
        self.bind("<Configure>", lambda e: self.label.configure(wraplength=max(100, e.width - 28)))


class Header(ttk.Frame):
    """왼쪽 SL 배지 + 이름, 가운데 단계 표시, 오른쪽 에피소드·fps / 안내."""

    def __init__(self, parent):
        super().__init__(parent, style="Head.TFrame")
        fonts = parent.winfo_toplevel().fonts
        left = ttk.Frame(self, style="Head.TFrame")
        left.pack(side="left", padx=(16, 0), pady=10)
        badge = tk.Canvas(left, width=44, height=24, background=theme.surface, highlightthickness=0)
        badge.create_polygon(8, 0, 44, 0, 36, 24, 0, 24, fill=theme.primary, outline="")
        badge.create_text(22, 12, text="SL", fill="#ffffff", font=fonts["font_bold"])
        badge.pack(side="left")
        ttk.Label(left, text="ShotList Generator", style="Head.TLabel", font=fonts["font_logo"]).pack(side="left", padx=(10, 0))
        self.right = ttk.Label(self, text="", style="Hint.TLabel")
        self.right.pack(side="right", padx=16)
        self.steps_frame = ttk.Frame(self, style="Head.TFrame")
        self.steps_frame.place(relx=0.5, rely=0.5, anchor="center")
        self._labels: list[tk.Label] = []
        self._bars: list[tk.Frame] = []
        for i, name in enumerate(STEPS):
            cell = tk.Frame(self.steps_frame, background=theme.surface)
            cell.pack(side="left")
            label = tk.Label(cell, text=name, background=theme.surface, foreground=theme.mute, font=fonts["font_body"], padx=20, pady=3)
            label.pack()
            bar = tk.Frame(cell, background=theme.surface, height=2)
            bar.pack(fill="x", padx=14)
            self._labels.append(label)
            self._bars.append(bar)
            if i < len(STEPS) - 1:
                tk.Frame(self.steps_frame, background=theme.line, width=1, height=16).pack(side="left")

    def set_step(self, current: int, reached: int | None = None) -> None:
        """current: 지금 단계(0~3). reached: 여기까지는 완료 표시(기본 current 앞)."""
        reached = current if reached is None else reached
        for i, (label, bar) in enumerate(zip(self._labels, self._bars)):
            if i == current:
                label.configure(foreground=theme.text)
                bar.configure(background=theme.primary)
            else:
                label.configure(foreground=theme.ok_fg if i < reached else theme.mute)
                bar.configure(background=theme.surface)

    def set_info(self, text: str) -> None:
        self.right.configure(text=text)


class Modal(tk.Toplevel):
    """가운데 모달. 제목줄 + 본문 + 오른쪽 버튼줄. result에 누른 버튼의 키가 들어간다(닫기/Esc는 cancel_key)."""

    def __init__(self, parent, title: str, build, buttons: list[tuple[str, str]], default: str | None = None,
                 cancel_key: str | None = None, width: int = 520):
        super().__init__(parent, background=theme.surface, highlightbackground=theme.ctl, highlightthickness=1)
        self.result = cancel_key
        self.withdraw()
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        theme.dark_title_bar(self)
        tk.Label(self, text=title, background=theme.pick, foreground=theme.text, anchor="w", padx=14, pady=8,
                 font=parent.winfo_toplevel().fonts["font_bold"]).pack(fill="x")
        body = tk.Frame(self, background=theme.surface, padx=14, pady=14, width=width)
        body.pack(fill="both", expand=True)
        build(body)
        foot = tk.Frame(self, background=theme.surface, highlightbackground=theme.line, highlightthickness=1)
        foot.pack(fill="x")
        inner = tk.Frame(foot, background=theme.surface)
        inner.pack(side="right", padx=14, pady=10)
        self.buttons: dict[str, ttk.Button] = {}
        for key, text in buttons:
            b = ttk.Button(inner, text=text, style="Primary.TButton" if key == default else "TButton",
                           command=lambda k=key: self._close(k))
            b.pack(side="left", padx=(8, 0))
            self.buttons[key] = b
        self.protocol("WM_DELETE_WINDOW", lambda: self._close(cancel_key))
        self.bind("<Escape>", lambda e: self._close(cancel_key))
        if default:
            self.bind("<Return>", lambda e: self._close(default))
        self.update_idletasks()
        top = parent.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - self.winfo_reqwidth()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.grab_set()
        (self.buttons[default] if default else next(iter(self.buttons.values()))).focus_set()

    def _close(self, key):
        self.result = key
        self.grab_release()
        self.destroy()

    def run(self):
        self.wait_window()
        return self.result


def show_problems(parent, title: str, messages: list[str]) -> None:
    def build(body):
        for m in messages:
            Banner(body, "warn", m).pack(fill="x", pady=(0, 8))
    Modal(parent, title, build, [("ok", "확인")], default="ok", cancel_key="ok").run()


def confirm(parent, title: str, text: str, buttons: list[tuple[str, str]], default: str, cancel_key: str, note: str = "",
            width: int = 520):
    def build(body):
        tk.Label(body, text=text, background=theme.surface, foreground=theme.text, justify="left", anchor="w",
                 wraplength=width - 30, font=parent.winfo_toplevel().fonts["font_body"]).pack(fill="x")
        if note:
            Banner(body, "info", note).pack(fill="x", pady=(10, 0))
    return Modal(parent, title, build, buttons, default=default, cancel_key=cancel_key, width=width).run()
