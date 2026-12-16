"""화면 색·글꼴·ttk 스타일(06_UI_SPEC §1). 무채색 near-black 바탕에 빨강을 주 행동·현재 단계·선택에만 쓴다."""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font, ttk

bg = "#111112"
surface = "#161718"
inset = "#0d0e0e"
hover = "#1c1d1e"
pick = "#232425"
line = "#2b2c2d"
ctl = "#4c4d4e"
text = "#f3f3f3"
sub = "#b8b9ba"
mute = "#8a8b8c"
primary = "#ee011e"
primary_hover = "#ff2a40"
primary_pressed = "#c40118"
focus = "#ff5a6a"
sel = "#3b1519"
warn_bg, warn_fg = "#3a2b10", "#f0b33d"
err_bg, err_fg = "#3a1218", "#ff6b6b"
info_bg = "#1b2026"
ok_bg, ok_fg, ok_line = "#0f2a1a", "#6fe3a0", "#1f9d55"

window = (1400, 900)
minimum_window = (1280, 720)
APP_ID = "ShotListGenerator.App"


def asset(name: str) -> Path:
    """패키지 자산 경로. PyInstaller 실행본(_MEIPASS)과 소스 실행 모두 지원."""
    base = Path(getattr(sys, "_MEIPASS", "")) / "shotlist_generator" if hasattr(sys, "_MEIPASS") \
        else Path(__file__).resolve().parents[1]
    return base / "assets" / name


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def set_app_id() -> None:
    """작업표시줄이 python.exe가 아닌 이 앱으로 묶이고 앱 아이콘을 쓰게 한다."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass


def set_icon(root: tk.Tk) -> None:
    icon = asset("app.ico")
    if icon.is_file():
        try:
            root.iconbitmap(default=str(icon))
        except tk.TclError:
            pass


def dark_title_bar(win) -> None:
    def apply():
        try:
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
            value = ctypes.c_int(1)
            for attribute in (20, 19):
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                    break
        except (AttributeError, OSError, tk.TclError):
            pass

    apply()
    win.after_idle(apply)


def install(root: tk.Tk) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    families = {n.casefold(): n for n in font.families(root)}
    default = font.nametofont("TkDefaultFont", root).actual("family")
    body = next((families[n.casefold()] for n in ("맑은 고딕", "Malgun Gothic", "Noto Sans KR") if n.casefold() in families), default)
    root.fonts = {name: font.Font(root, name=name, family=body, size=size, weight=weight) for name, size, weight in (
        ("font_title", 15, "bold"), ("font_heading", 11, "bold"), ("font_body", 10, "normal"),
        ("font_small", 9, "normal"), ("font_bold", 10, "bold"), ("font_logo", 12, "bold"))}
    font.nametofont("TkDefaultFont", root).configure(family=body, size=10)
    root.configure(background=bg)
    dark_title_bar(root)
    root.option_add("*TCombobox*Listbox.background", inset)
    root.option_add("*TCombobox*Listbox.foreground", text)

    pad = 5
    style.configure(".", background=surface, foreground=text, font="font_body", bordercolor=ctl, darkcolor=surface,
                    lightcolor=surface, focuscolor=focus, troughcolor=inset)
    for name, base in (("App.TFrame", bg), ("Card.TFrame", surface), ("Inset.TFrame", inset), ("Head.TFrame", surface),
                       ("Bar.TFrame", surface)):
        style.configure(name, background=base)
    style.configure("App.TLabel", background=bg)
    style.configure("Card.TLabel", background=surface, foreground=sub)
    style.configure("Head.TLabel", background=surface)
    style.configure("Hint.TLabel", background=surface, foreground=mute, font="font_small")
    style.configure("HintApp.TLabel", background=bg, foreground=mute, font="font_small")
    style.configure("Heading.TLabel", background=surface, foreground=sub, font="font_bold")
    style.configure("Title.TLabel", background=bg, font="font_title")

    style.configure("TButton", padding=(14, pad), borderwidth=1, relief="flat", background=pick, foreground=text, bordercolor=ctl)
    style.map("TButton", background=[("disabled", hover), ("pressed", hover), ("active", hover)], foreground=[("disabled", mute)],
              bordercolor=[("focus", focus), ("disabled", line)])
    style.configure("Primary.TButton", background=primary, foreground="#ffffff", bordercolor=primary, font="font_bold",
                    padding=(22, pad + 2))
    style.map("Primary.TButton", background=[("disabled", hover), ("pressed", primary_pressed), ("active", primary_hover)],
              foreground=[("disabled", mute)], bordercolor=[("disabled", line), ("focus", focus)])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground=inset, foreground=text, bordercolor=ctl, insertcolor=text, padding=(7, 5),
                        arrowcolor=text, borderwidth=1)
        style.map(name, bordercolor=[("focus", focus)], fieldbackground=[("readonly", inset), ("disabled", hover)])
    style.configure("Error.TEntry", bordercolor=err_fg)
    style.map("Error.TEntry", bordercolor=[("focus", err_fg)])
    style.configure("TScrollbar", background=pick, troughcolor=inset, arrowcolor=text, bordercolor=inset)
    style.configure("Horizontal.TProgressbar", background=primary, troughcolor=inset, bordercolor=line,
                    lightcolor=primary, darkcolor=primary)
    style.configure("Treeview", background=surface, fieldbackground=surface, foreground=text, borderwidth=0, relief="flat")
    style.map("Treeview", background=[("selected", sel)], foreground=[("selected", text)])
    style.configure("Treeview.Heading", background=pick, foreground=sub, font="font_body", relief="flat", padding=(6, 5))
    style.map("Treeview.Heading", background=[("active", hover)])
