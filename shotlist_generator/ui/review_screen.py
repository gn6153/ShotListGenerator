"""화면 3 — 검수(06_UI_SPEC §5). 순수 로직은 review.ReviewSession이 맡고 이 파일은 표시와 입력만 한다."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..review import BulkEdit, EditError
from . import theme
from .widgets import Banner

try:  # 썸네일 표시는 Pillow가 있을 때만(openpyxl 의존으로 항상 있음)
    from PIL import Image, ImageTk
except ImportError:  # pragma: no cover
    Image = ImageTk = None

COLUMNS = (("order", "순서", 40), ("cut", "컷넘버", 56), ("start", "시작", 42), ("end", "끝", 42), ("length", "길이", 42),
           ("time", "time", 56), ("bg", "bg", 80), ("chr", "chr", 80), ("prp", "prp/ui", 70),
           ("dialogue", "대사", 190), ("note", "비고", 170))
SEARCH_COLUMN = {"cut_label": "cut", "time": "time", "bg": "bg", "chr": "chr", "prp": "prp", "dialogue": "dialogue"}
THUMB = (64, 36)
BIG = (320, 180)


def _one_line(text: str) -> str:
    return " ⏎ ".join(part for part in text.split("\n") if part != "")


def row_values(row) -> tuple:
    return (row.order, row.cut_label, row.start_frame, row.end_frame, row.length, row.time, row.bg,
            ", ".join(row.chr), ", ".join(row.prp), _one_line(row.dialogue), _one_line(row.note))


class ReviewScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="App.TFrame")
        self.app = app
        self.fonts = app.fonts
        self.session = None
        self.review = None
        self.shown: list[int] = []            # 표에 보이는 행 번호(영상 순서)
        self.matches: dict[int, tuple] = {}
        self.only_flagged = tk.BooleanVar(value=False)
        self.query = tk.StringVar()
        self._cache: dict[tuple, object] = {}
        self._load_after = None
        self._search_after = None
        self._editor = None

        tools = ttk.Frame(self, style="Bar.TFrame")
        tools.pack(fill="x")
        self.chip_all = ttk.Button(tools, text="전체", command=lambda: self.set_filter(False))
        self.chip_flag = ttk.Button(tools, text="검수 필요", command=lambda: self.set_filter(True))
        self.chip_all.pack(side="left", padx=(16, 4), pady=8)
        self.chip_flag.pack(side="left", padx=4, pady=8)
        ttk.Label(tools, text="검색", style="Hint.TLabel").pack(side="left", padx=(18, 6))
        self.search_entry = ttk.Entry(tools, textvariable=self.query, width=26)
        self.search_entry.pack(side="left")
        ttk.Button(tools, text="이전 검수 필요", command=lambda: self.jump_flag(-1)).pack(side="left", padx=(18, 4))
        ttk.Button(tools, text="다음 검수 필요  F3", command=lambda: self.jump_flag(1)).pack(side="left")
        self.redo_button = ttk.Button(tools, text="다시", command=self.redo)
        self.redo_button.pack(side="right", padx=(4, 16))
        self.undo_button = ttk.Button(tools, text="되돌리기  Ctrl+Z", command=self.undo)
        self.undo_button.pack(side="right")
        self.query.trace_add("write", lambda *_: self._schedule_search())
        tk.Frame(self, background=theme.line, height=1).pack(fill="x")

        foot = ttk.Frame(self, style="Bar.TFrame")
        foot.pack(side="bottom", fill="x")
        self.status = ttk.Label(foot, text="", style="Hint.TLabel")
        self.status.pack(side="left", padx=16, pady=10)
        self.next_button = ttk.Button(foot, text="다음: 저장", style="Primary.TButton", command=app.go_save)
        self.next_button.pack(side="right", padx=16, pady=10)
        ttk.Button(foot, text="새 분석", command=app.new_analysis).pack(side="right")

        main = ttk.Frame(self, style="App.TFrame")
        main.pack(fill="both", expand=True)
        outer = tk.Frame(main, background=theme.surface, width=360, highlightbackground=theme.line, highlightthickness=1)
        outer.pack(side="right", fill="y")
        outer.pack_propagate(False)
        self.panel_canvas = tk.Canvas(outer, background=theme.surface, highlightthickness=0)
        panel_bar = ttk.Scrollbar(outer, orient="vertical", command=self.panel_canvas.yview)
        self.panel_canvas.configure(yscrollcommand=panel_bar.set)
        panel_bar.pack(side="right", fill="y")
        self.panel_canvas.pack(side="left", fill="both", expand=True)
        self.panel = tk.Frame(self.panel_canvas, background=theme.surface)
        window = self.panel_canvas.create_window(0, 0, window=self.panel, anchor="nw")
        self.panel.bind("<Configure>", lambda e: self.panel_canvas.configure(scrollregion=self.panel_canvas.bbox("all")))
        self.panel_canvas.bind("<Configure>", lambda e: self.panel_canvas.itemconfigure(window, width=e.width))
        outer.bind("<Enter>", lambda e: self.panel_canvas.bind_all("<MouseWheel>", self._panel_wheel))
        outer.bind("<Leave>", lambda e: self.panel_canvas.unbind_all("<MouseWheel>"))
        left = ttk.Frame(main, style="App.TFrame")
        left.pack(side="left", fill="both", expand=True)
        ttk.Style(self).configure("Review.Treeview", rowheight=THUMB[1] + 8)
        self.tree = ttk.Treeview(left, style="Review.Treeview", columns=[c[0] for c in COLUMNS], selectmode="extended")
        self.tree.heading("#0", text="썸네일")
        self.tree.column("#0", width=THUMB[0] + 16, stretch=False)
        for key, title, width in COLUMNS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, stretch=key in ("dialogue", "note"), anchor="w")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=lambda a, b: (sb.set(a, b), self._schedule_load()))
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.empty = tk.Label(left, text="일치하는 컷이 없습니다", background=theme.bg, foreground=theme.mute, font=self.fonts["font_body"])
        self.tree.tag_configure("flag", background=theme.warn_bg)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_select())
        self.tree.bind("<Double-1>", self._begin_edit)
        self.tree.bind("<MouseWheel>", lambda e: self._schedule_load())
        self.tree.bind("<Configure>", lambda e: self._schedule_load())
        for widget in (self, self.tree):
            widget.bind("<F3>", lambda e: self.jump_flag(1))
            widget.bind("<Shift-F3>", lambda e: self.jump_flag(-1))
        self.bind_all("<Control-z>", self._shortcut(self.undo))
        self.bind_all("<Control-y>", self._shortcut(self.redo))
        self.bind_all("<Control-f>", self._shortcut(lambda: self.search_entry.focus_set()))

    def _panel_wheel(self, event) -> None:
        if self.panel.winfo_reqheight() > self.panel_canvas.winfo_height():
            self.panel_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _shortcut(self, action):
        def handler(event):
            if self.app.current != "review" or isinstance(event.widget, (tk.Text, ttk.Entry, tk.Entry)):
                return None
            action()
            return "break"
        return handler

    # ---- 세션 ----
    def load(self, session) -> None:
        self.session, self.review = session, session.review
        self._cache.clear()
        self.query.set("")
        self.only_flagged.set(False)
        self.reload()
        self._show_panel()

    def reload(self, keep_selection: bool = False) -> None:
        keep = self.selected() if keep_selection else []
        matches = self.review.search(self.query.get(), self.only_flagged.get())
        self.shown = [m.index for m in matches]
        self.matches = {m.index: m.columns for m in matches}
        self.tree.delete(*self.tree.get_children())
        for i in self.shown:
            row = self.review.rows[i]
            self.tree.insert("", "end", iid=str(i), values=row_values(row), tags=("flag",) if row.reasons else ())
        self._mark_headers()
        if self.shown:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        still = [i for i in keep if i in self.matches]
        if still:
            self.tree.selection_set([str(i) for i in still])
        self._update_chrome()
        self._schedule_load()

    def _mark_headers(self) -> None:
        hit = {SEARCH_COLUMN[c] for cols in self.matches.values() for c in cols} if self.query.get().strip() else set()
        for key, title, _ in COLUMNS:
            self.tree.heading(key, text=f"● {title}" if key in hit else title)

    def _update_chrome(self) -> None:
        r = self.review
        self.chip_all.configure(text=f"전체 {len(r.rows)}", style="TButton" if self.only_flagged.get() else "Primary.TButton")
        self.chip_flag.configure(text=f"검수 필요 {r.flagged_count}", style="Primary.TButton" if self.only_flagged.get() else "TButton")
        self.undo_button.configure(state="normal" if r.can_undo else "disabled")
        self.redo_button.configure(state="normal" if r.can_redo else "disabled")
        self.status.configure(text=f"컷 {len(r.rows)} · 검수 필요 {r.flagged_count} · 수정 {r.modified_count}")
        self.app.header.set_info(f"{self.session.options.episode} · 변경 사항은 분석 결과와 따로 보존됩니다")

    def refresh_rows(self, indices) -> None:
        for i in set(indices):
            iid = str(i)
            if self.tree.exists(iid):
                row = self.review.rows[i]
                self.tree.item(iid, values=row_values(row), tags=("flag",) if row.reasons else ())
        if self.only_flagged.get() and any(not self.review.rows[i].reasons for i in indices):
            self.reload(keep_selection=True)  # 필터에서 빠지는 컷이 생겼다
        self._update_chrome()

    # ---- 필터·검색·이동 ----
    def set_filter(self, flagged: bool) -> None:
        self.only_flagged.set(flagged)
        self.reload(keep_selection=True)

    def _schedule_search(self) -> None:
        if self._search_after is not None:
            self.after_cancel(self._search_after)
        self._search_after = self.after(150, self._run_search)

    def _run_search(self) -> None:
        self._search_after = None
        if self.review is not None:
            self.reload(keep_selection=True)

    def selected(self) -> list[int]:
        return sorted(int(i) for i in self.tree.selection())

    def jump_flag(self, step: int) -> None:
        flagged = [i for i in self.shown if self.review.rows[i].reasons]
        if not flagged:
            return
        current = self.selected()
        here = current[-1] if step > 0 and current else (current[0] if current else None)
        if here is None:
            target = flagged[0] if step > 0 else flagged[-1]
        else:
            later = [i for i in flagged if (i > here if step > 0 else i < here)]
            target = (later[0] if step > 0 else later[-1]) if later else (flagged[0] if step > 0 else flagged[-1])
        self.select_only(target)

    def select_only(self, index: int) -> None:
        iid = str(index)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)

    # ---- 썸네일(보이는 행만) ----
    def _schedule_load(self) -> None:
        if self._load_after is None:
            self._load_after = self.after(60, self._load_visible)

    def _photo(self, path: str, size):
        if not Image or not path:
            return None
        key = (path, size)
        if key not in self._cache:
            try:
                with Image.open(path) as im:
                    im = im.convert("RGB")
                    im.thumbnail(size)
                    self._cache[key] = ImageTk.PhotoImage(im)
            except (OSError, ValueError):
                self._cache[key] = None
        return self._cache[key]

    def _load_visible(self) -> None:
        self._load_after = None
        if not self.shown:
            return
        first, last = self.tree.yview()
        n = len(self.shown)
        lo, hi = max(0, int(first * n) - 2), min(n, int(last * n) + 3)
        for i in self.shown[lo:hi]:
            photo = self._photo(self.review.rows[i].thumbnail, THUMB)
            if photo is not None and not self.tree.item(str(i), "image"):
                self.tree.item(str(i), image=photo)

    # ---- 오른쪽 패널 ----
    def _on_select(self) -> None:
        self._end_edit()
        self._show_panel()

    def _clear_panel(self) -> None:
        for child in self.panel.winfo_children():
            child.destroy()
        self.panel_canvas.yview_moveto(0)

    def _show_panel(self) -> None:
        self._clear_panel()
        sel = self.selected()
        if not sel:
            tk.Label(self.panel, text="컷을 선택하면 여기에 자세히 나옵니다.\n여러 컷을 고르면(Ctrl/Shift) 한꺼번에 고칠 수 있어요.",
                     background=theme.surface, foreground=theme.mute, justify="left", wraplength=320,
                     font=self.fonts["font_body"]).pack(anchor="w", padx=16, pady=16)
        elif len(sel) == 1:
            self._detail(sel[0])
        else:
            self._bulk(sel)

    def _label(self, parent, text, **kw):
        return tk.Label(parent, text=text, background=theme.surface, foreground=kw.pop("fg", theme.sub), anchor="w",
                        justify="left", font=kw.pop("font", self.fonts["font_body"]), **kw)

    def _detail(self, i: int) -> None:
        row = self.review.rows[i]
        p = self.panel
        self._label(p, f"컷 {row.cut_label or row.order}", fg=theme.text, font=self.fonts["font_heading"]).pack(fill="x", padx=16, pady=(14, 4))
        if row.reasons:
            Banner(p, "warn", " · ".join(row.reasons)).pack(fill="x", padx=16, pady=(0, 8))
        photo = self._photo(row.thumbnail, BIG)
        if photo is not None:
            tk.Label(p, image=photo, background=theme.inset).pack(padx=16, pady=(0, 8))
            self._big = photo
        grid = tk.Frame(p, background=theme.surface)
        grid.pack(fill="x", padx=16)
        self._label(grid, "시작 프레임(영상)").grid(row=0, column=0, sticky="w")
        start = tk.StringVar(value=str(row.video_start))
        ttk.Entry(grid, textvariable=start, width=9).grid(row=0, column=1, padx=8)
        ttk.Button(grid, text="적용", command=lambda: self._apply_start(i, start.get())).grid(row=0, column=2)
        self._label(p, f"길이 {row.length}프레임 · 시트 시작 {row.start_frame} · 끝 {row.end_frame}", fg=theme.mute,
                    font=self.fonts["font_small"]).pack(fill="x", padx=16, pady=(2, 8))
        entries = {}
        for attr, title, tall in (("time", "time", False), ("bg", "bg", False), ("chr", "chr (한 줄에 하나)", True),
                                  ("prp", "prp/ui (한 줄에 하나)", True), ("dialogue", "대사", True), ("memo", "내 메모", True)):
            self._label(p, title).pack(fill="x", padx=16, pady=(4, 0))
            value = getattr(row, attr)
            text = "\n".join(value) if isinstance(value, list) else value
            if tall:
                w = tk.Text(p, height=2 if attr in ("chr", "prp", "memo") else 3, wrap="word", background=theme.inset,
                            foreground=theme.text, insertbackground=theme.text, relief="flat", highlightthickness=1,
                            highlightbackground=theme.ctl, highlightcolor=theme.focus, font=self.fonts["font_body"])
                w.insert("1.0", text)
            else:
                w = ttk.Entry(p)
                w.insert(0, text)
            w.pack(fill="x", padx=16)
            entries[attr] = w
        buttons = tk.Frame(p, background=theme.surface)
        buttons.pack(fill="x", padx=16, pady=12)
        ttk.Button(buttons, text="수정 적용", style="Primary.TButton", command=lambda: self._apply_fields(i, entries)).pack(side="left")
        if row.reasons:
            ttk.Button(buttons, text="확인함", command=lambda: self._resolve(i)).pack(side="left", padx=8)

    def _read(self, w) -> str:
        return w.get("1.0", "end-1c") if isinstance(w, tk.Text) else w.get()

    def _apply_fields(self, i: int, entries: dict) -> None:
        for attr, w in entries.items():
            self.review.set_cell(i, attr, self._read(w))
        self.refresh_rows([i])

    def _resolve(self, i: int) -> None:
        self.review.resolve(i)
        self.refresh_rows([i])
        self._show_panel()

    def _apply_start(self, i: int, text: str) -> None:
        try:
            self.review.move_boundary(i, int(text))
        except ValueError:
            self._error("시작 프레임은 숫자로 입력해 주세요.")
            return
        except EditError as error:
            self._error(str(error))
            return
        self._cache = {k: v for k, v in self._cache.items() if k[0] != self.review.rows[i].thumbnail}
        self.refresh_rows([i - 1, i])
        self._show_panel()

    def _error(self, text: str) -> None:
        from .widgets import show_problems
        show_problems(self, "적용하지 못했습니다", [text])

    # ---- 일괄 편집 ----
    def _bulk(self, sel: list[int]) -> None:
        p = self.panel
        self._label(p, f"{len(sel)}컷 선택됨", fg=theme.text, font=self.fonts["font_heading"]).pack(fill="x", padx=16, pady=(14, 4))
        q = self.query.get().strip()
        Banner(p, "info", (f"검색 \"{q}\" 결과가 선택되어 있습니다. " if q else "") + "비워 둔 항목은 바꾸지 않아요.").pack(fill="x", padx=16, pady=(0, 8))
        time_var, bg_var = tk.StringVar(), tk.StringVar()
        for title, var in (("time 설정", time_var), ("bg 설정", bg_var)):
            self._label(p, title).pack(fill="x", padx=16)
            ttk.Entry(p, textvariable=var).pack(fill="x", padx=16, pady=(0, 4))
        field_var, mode_var, value_var, new_var = tk.StringVar(value="chr"), tk.StringVar(value="바꾸기"), tk.StringVar(), tk.StringVar()
        row = tk.Frame(p, background=theme.surface)
        row.pack(fill="x", padx=16, pady=(8, 2))
        ttk.Combobox(row, textvariable=field_var, values=("chr", "prp"), width=5, state="readonly").pack(side="left")
        ttk.Combobox(row, textvariable=mode_var, values=("바꾸기", "추가", "제거"), width=8, state="readonly").pack(side="left", padx=6)
        self._label(p, "항목(정확히 같은 낱말만 대상)").pack(fill="x", padx=16)
        ttk.Entry(p, textvariable=value_var).pack(fill="x", padx=16, pady=(0, 4))
        new_label = self._label(p, "바꿀 값")
        new_label.pack(fill="x", padx=16)
        new_entry = ttk.Entry(p, textvariable=new_var)
        new_entry.pack(fill="x", padx=16)
        info = self._label(p, "", fg=theme.sub, wraplength=320)
        info.pack(fill="x", padx=16, pady=(10, 0))
        apply = ttk.Button(p, text="적용", style="Primary.TButton", state="disabled")
        apply.pack(anchor="w", padx=16, pady=10)

        def edit():
            mode = {"바꾸기": "replace", "추가": "add", "제거": "remove"}[mode_var.get()]
            has_entry = bool(value_var.get().strip())
            return BulkEdit(time=time_var.get().strip() or None, bg=bg_var.get().strip() or None,
                            field=field_var.get() if has_entry else None, mode=mode if has_entry else None,
                            value=value_var.get().strip(), new_value=new_var.get().strip())

        def preview(*_):
            e = edit()
            if mode_var.get() != "바꾸기":
                new_entry.configure(state="disabled")
            else:
                new_entry.configure(state="normal")
            if e.time is None and e.bg is None and e.field is None:
                info.configure(text="바꿀 항목을 입력해 주세요.")
                apply.configure(state="disabled", text="적용")
                return
            pv = self.review.preview_bulk(sel, e)
            text = f"{pv.total_selected}컷 중 {len(pv.changed)}컷이 바뀝니다."
            if pv.flagged_included:
                text += f" 검수 필요 {pv.flagged_included}컷 포함."
            info.configure(text=text)
            apply.configure(state="normal" if pv.changed else "disabled", text=f"{len(pv.changed)}컷에 적용")

        def do_apply():
            self.review.apply_bulk(sel, edit())
            self.refresh_rows(sel)
            self._show_panel()

        apply.configure(command=do_apply)
        for var in (time_var, bg_var, field_var, mode_var, value_var, new_var):
            var.trace_add("write", preview)
        preview()
        row2 = tk.Frame(p, background=theme.surface)
        row2.pack(fill="x", padx=16)
        ttk.Button(row2, text="전체 선택 해제", command=lambda: self.tree.selection_set(())).pack(side="left")

    # ---- 셀 직접 편집 ----
    EDIT_COLUMNS = {"time": "time", "bg": "bg", "chr": "chr", "prp": "prp", "dialogue": "dialogue"}

    def _begin_edit(self, event) -> None:
        self._end_edit()
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        col = int(self.tree.identify_column(event.x)[1:])
        key = COLUMNS[col - 1][0] if col >= 1 else None
        attr = self.EDIT_COLUMNS.get(key)
        iid = self.tree.identify_row(event.y)
        if not attr or not iid:
            return
        i = int(iid)
        x, y, w, h = self.tree.bbox(iid, f"#{col}")
        value = getattr(self.review.rows[i], attr)
        entry = ttk.Entry(self.tree)
        entry.insert(0, ", ".join(value) if isinstance(value, list) else value.replace("\n", " "))
        entry.place(x=x, y=y, width=max(w, 120), height=h)
        entry.focus_set()
        entry.select_range(0, "end")
        entry.bind("<Return>", lambda e: self._commit(i, attr))
        entry.bind("<Escape>", lambda e: self._end_edit())
        entry.bind("<FocusOut>", lambda e: self._end_edit())
        self._editor = entry

    def _commit(self, i: int, attr: str) -> None:
        if self._editor is None:
            return
        value = self._editor.get()
        self._end_edit()
        self.review.set_cell(i, attr, value)
        self.refresh_rows([i])
        if len(self.selected()) == 1:
            self._show_panel()

    def _end_edit(self) -> None:
        if self._editor is not None:
            editor, self._editor = self._editor, None
            editor.destroy()

    # ---- 되돌리기 ----
    def undo(self) -> None:
        if self.review and self.review.undo():
            self.reload(keep_selection=True)
            self._show_panel()

    def redo(self) -> None:
        if self.review and self.review.redo():
            self.reload(keep_selection=True)
            self._show_panel()
