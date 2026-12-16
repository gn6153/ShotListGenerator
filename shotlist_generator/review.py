"""검수 화면의 수정 세션(화면과 무관한 순수 로직).

- 분석 결과(original)는 읽기 전용으로 따로 보관하고 수정은 되돌릴 수 있는 변경 목록으로 기록한다.
- 셀 편집, 일괄 편집(낱말 단위), 검색, 확인함(도구 사유 해결), 컷 경계 이동, 되돌리기/다시를 제공한다.
- 컷 길이 합계 = 영상 전체 프레임 수 불변식을 지킨다(경계를 옮기면 앞 컷 길이를 함께 조정).
"""
from __future__ import annotations

from dataclasses import dataclass

from .shots import ShotRow

TEXT_FIELDS = ("time", "bg", "dialogue", "memo")
LIST_FIELDS = ("chr", "prp")
EDITABLE = TEXT_FIELDS + LIST_FIELDS
# 수정 카운트·되돌리기 대상(검수 사유, 경계 포함)
TRACKED = EDITABLE + ("reasons", "video_start", "length")
SEARCH_FIELDS = ("cut_label", "time", "bg", "chr", "prp", "dialogue")
UNDO_LIMIT = 200


class EditError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 한국어 메시지."""


@dataclass(frozen=True)
class Change:
    index: int
    attr: str
    old: object
    new: object


@dataclass
class BulkEdit:
    """일괄 편집 요청. 비워 둔 항목(None)은 바꾸지 않는다."""
    time: str | None = None
    bg: str | None = None
    field: str | None = None      # "chr" | "prp"
    mode: str | None = None       # "replace" | "add" | "remove"
    value: str = ""
    new_value: str = ""           # replace 대상


@dataclass
class BulkPreview:
    changed: list[int]
    flagged_included: int
    total_selected: int


@dataclass
class Match:
    index: int
    columns: tuple[str, ...]


def _clone(value):
    return list(value) if isinstance(value, list) else value


def _entries(values: list[str]) -> list[str]:
    return [v.strip() for v in values if v and v.strip()]


def split_entries(text: str) -> list[str]:
    """셀 입력(줄바꿈·쉼표·슬래시로 구분)을 항목 목록으로."""
    import re

    return list(dict.fromkeys(_entries(re.split(r"[\n,/]", text))))


class ReviewSession:
    def __init__(self, rows: list[ShotRow], total_frames: int):
        self.rows = rows
        self.total_frames = total_frames
        self._original = [{a: _clone(getattr(r, a)) for a in TRACKED} for r in rows]
        self._undo: list[list[Change]] = []
        self._redo: list[list[Change]] = []

    # ---- 조회 ----
    def original(self, index: int, attr: str):
        return _clone(self._original[index][attr])

    def modified_indices(self) -> list[int]:
        return [i for i, r in enumerate(self.rows)
                if any(getattr(r, a) != self._original[i][a] for a in TRACKED)]

    @property
    def modified_count(self) -> int:
        return len(self.modified_indices())

    def flagged_indices(self) -> list[int]:
        return [i for i, r in enumerate(self.rows) if r.reasons]

    @property
    def flagged_count(self) -> int:
        return len(self.flagged_indices())

    def thumbnail_dirty(self) -> list[int]:
        """시작 프레임이 바뀌어 썸네일을 다시 만들어야 하는 컷."""
        return [i for i, r in enumerate(self.rows) if r.video_start != self._original[i]["video_start"]]

    def check(self) -> list[str]:
        """저장 전 검증. 문제가 있으면 한국어 문구 목록."""
        problems = []
        total = sum(r.length for r in self.rows)
        if total != self.total_frames:
            problems.append(f"컷 길이 합계({total:,}프레임)가 영상 전체 프레임({self.total_frames:,})과 다릅니다.")
        pos = 0
        for r in self.rows:
            if r.length < 1 or r.video_start != pos:
                problems.append(f"컷 {r.cut_label or r.order}의 시작/길이가 앞 컷과 이어지지 않습니다.")
                break
            pos += r.length
        return problems

    # ---- 변경 적용(되돌리기 단위) ----
    def _apply(self, changes: list[Change]) -> int:
        changes = [c for c in changes if c.old != c.new]
        if not changes:
            return 0
        for c in changes:
            setattr(self.rows[c.index], c.attr, _clone(c.new))
        self._undo.append(changes)
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        return len({c.index for c in changes})

    def undo(self) -> bool:
        if not self._undo:
            return False
        changes = self._undo.pop()
        for c in reversed(changes):
            setattr(self.rows[c.index], c.attr, _clone(c.old))
        self._redo.append(changes)
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        changes = self._redo.pop()
        for c in changes:
            setattr(self.rows[c.index], c.attr, _clone(c.new))
        self._undo.append(changes)
        return True

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    # ---- 셀 편집 ----
    def set_cell(self, index: int, attr: str, value) -> int:
        """셀 하나를 바꾼다. 리스트 칸(chr/prp)은 문자열(줄바꿈·쉼표 구분) 또는 목록을 받는다."""
        if attr not in EDITABLE:
            raise EditError("이 칸은 직접 고칠 수 없습니다.")
        if attr in LIST_FIELDS:
            new = split_entries(value) if isinstance(value, str) else list(dict.fromkeys(_entries(value)))
        else:
            new = (value or "").strip()
        return self._apply([Change(index, attr, _clone(getattr(self.rows[index], attr)), new)])

    def revert_cell(self, index: int, attr: str) -> int:
        """분석 결과 값으로 되돌린다(되돌리기 가능한 수정으로 기록)."""
        if attr not in TRACKED:
            raise EditError("이 칸은 되돌릴 수 없습니다.")
        return self._apply([Change(index, attr, _clone(getattr(self.rows[index], attr)), self.original(index, attr))])

    def resolve(self, index: int) -> int:
        """[확인함]: 도구가 붙인 검수 사유만 비운다. 사용자 메모는 그대로."""
        return self._apply([Change(index, "reasons", list(self.rows[index].reasons), [])])

    # ---- 일괄 편집 ----
    def _bulk_changes(self, indices: list[int], edit: BulkEdit) -> list[Change]:
        out: list[Change] = []
        for i in indices:
            row = self.rows[i]
            if edit.time:
                out.append(Change(i, "time", row.time, edit.time.strip()))
            if edit.bg:
                out.append(Change(i, "bg", row.bg, edit.bg.strip()))
            if edit.field:
                if edit.field not in LIST_FIELDS or edit.mode not in ("replace", "add", "remove"):
                    raise EditError("일괄 편집 설정이 올바르지 않습니다.")
                old = list(getattr(row, edit.field))
                value = edit.value.strip()
                if not value:
                    continue
                if edit.mode == "replace":
                    new = [edit.new_value.strip() if v == value else v for v in old]  # 낱말 전체가 같은 항목만
                    new = [v for v in new if v]
                elif edit.mode == "add":
                    new = old + [value] if value not in old else old
                else:
                    new = [v for v in old if v != value]
                new = list(dict.fromkeys(new))
                out.append(Change(i, edit.field, old, new))
        return [c for c in out if c.old != c.new]

    def preview_bulk(self, indices: list[int], edit: BulkEdit) -> BulkPreview:
        changes = self._bulk_changes(indices, edit)
        changed = sorted({c.index for c in changes})
        return BulkPreview(changed, sum(1 for i in changed if self.rows[i].reasons), len(indices))

    def apply_bulk(self, indices: list[int], edit: BulkEdit) -> int:
        """한 번의 되돌리기 단위로 적용하고 바뀐 컷 수를 돌려준다."""
        return self._apply(self._bulk_changes(indices, edit))

    # ---- 검색 ----
    def search(self, query: str, only_flagged: bool = False) -> list[Match]:
        q = query.strip().lower()
        result = []
        for i, row in enumerate(self.rows):
            if only_flagged and not row.reasons:
                continue
            if not q:
                result.append(Match(i, ()))
                continue
            cols = []
            for f in SEARCH_FIELDS:
                v = getattr(row, f)
                text = "\n".join(v) if isinstance(v, list) else str(v or "")
                if q in text.lower():
                    cols.append(f)
            if cols:
                result.append(Match(i, tuple(cols)))
        return result

    # ---- 컷 경계 이동 ----
    def move_boundary(self, index: int, new_start: int) -> int:
        """index번 컷의 영상 시작 프레임을 옮긴다. 앞 컷 길이가 같은 만큼 늘거나 줄어 합계는 유지된다."""
        if index <= 0 or index >= len(self.rows):
            raise EditError("첫 컷의 시작 프레임은 바꿀 수 없습니다.")
        row, prev = self.rows[index], self.rows[index - 1]
        end = row.video_start + row.length  # 이 컷의 끝(포함 안 함)은 그대로
        if new_start >= end:
            raise EditError(f"시작 프레임은 이 컷의 끝({end - 1})보다 작아야 합니다.")
        if new_start <= prev.video_start:
            raise EditError(f"시작 프레임은 앞 컷의 시작({prev.video_start})보다 커야 합니다.")
        return self._apply([
            Change(index, "video_start", row.video_start, new_start),
            Change(index, "length", row.length, end - new_start),
            Change(index - 1, "length", prev.length, new_start - prev.video_start),
        ])
