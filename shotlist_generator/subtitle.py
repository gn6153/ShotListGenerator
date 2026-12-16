"""번인 자막 OCR. 자막 위치를 고정하지 않고 '단색 박스 + 밝은 글자'로 찾는다.

1. 박스 색 자동 검출: 영상 여러 곳에서 후보 회색 단색 사각형을 찾아 가장 많이 나온 색을 쓴다.
2. 프레임마다 그 색의 사각형(박스)을 찾는다. 박스가 없으면 자막 없음.
3. 박스 안의 밝은 글자만 흰 바탕 검은 글자로 다시 그려 Windows OCR로 읽는다(변할 때만).
박스 색을 찾지 못하면 SubtitleNotFound — 이 영상은 자막이 없거나 다른 양식이므로 음성 인식으로 넘어간다.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

from .cancel import Cancelled  # noqa: F401  (공용 취소 예외를 다시 내보냄)

STEP = 2  # N프레임마다 검사(컷 최소 길이 4프레임보다 작다)
GAP_CHECKS = 4  # 박스가 이 횟수(검사 단위) 연속 없어야 자막이 끝난 것으로 본다
TEXT_LUMA = 160  # 박스 안에서 이보다 밝으면 글자




class SubtitleNotFound(RuntimeError):
    pass


@dataclass(frozen=True)
class Box:
    y0: int
    y1: int  # 끝 포함 아님
    x0: int
    x1: int

    @property
    def height(self) -> int:
        return self.y1 - self.y0

    @property
    def width(self) -> int:
        return self.x1 - self.x0


@dataclass
class Event:
    start: int  # 첫 프레임
    end: int  # 끝 프레임(포함 아님)
    text: str
    box: Box | None = None


def _near(rgb: np.ndarray, color, tol: int) -> np.ndarray:
    diff = np.abs(rgb.astype(np.int16) - np.array(color, dtype=np.int16))
    return (diff <= tol).all(axis=2)


def _longest_run(row: np.ndarray, gap: int = 12) -> tuple[int, int] | None:
    """True가 gap 이하 틈으로 이어진 가장 긴 구간 [a, b)."""
    idx = np.flatnonzero(row)
    if len(idx) == 0:
        return None
    breaks = np.flatnonzero(np.diff(idx) > gap)
    starts = np.r_[idx[0], idx[breaks + 1]]
    ends = np.r_[idx[breaks], idx[-1]] + 1
    k = int(np.argmax(ends - starts))
    return int(starts[k]), int(ends[k])


def find_box(rgb: np.ndarray, color, tol: int = 8) -> Box | None:
    """color 색으로 채워진 가장 큰 가로 띠 사각형을 찾는다. 밝은 글자가 안에 있어야 한다."""
    small = rgb[::2, ::2]
    mask = _near(small, color, tol)
    h, w = mask.shape
    count = mask.sum(axis=1)
    left = np.zeros(h, dtype=np.int32)
    right = np.zeros(h, dtype=np.int32)
    ok = np.zeros(h, dtype=bool)
    for y in np.nonzero(count >= 20)[0]:
        run = _longest_run(mask[y])
        if run is None:
            continue
        a, b = run  # 글자 사이 틈은 메운 가장 긴 구간
        inside = int(mask[y, a:b].sum())
        if b - a >= 40 and inside >= 0.25 * (b - a):
            left[y], right[y], ok[y] = a, b, True
    best: tuple[int, int, int, int, int] | None = None
    y = 0
    while y < h:
        if not ok[y]:
            y += 1
            continue
        top = y
        while y < h and ok[y]:
            y += 1
        bottom = y
        block_h = bottom - top
        if block_h < 6 or block_h > 0.15 * h:
            continue
        x0, x1 = int(np.median(left[top:bottom])), int(np.median(right[top:bottom]))
        area = block_h * (x1 - x0)
        if best is None or area > best[0]:
            best = (area, top, bottom, x0, x1)
    if best is None:
        return None
    _, top, bottom, x0, x1 = best
    region = small[top:bottom, x0:x1]
    box_like = _near(region, color, tol)
    light = region.mean(axis=2) >= TEXT_LUMA
    covered = (box_like | light).mean()
    light_ratio = light.mean()
    if covered < 0.9 or not (0.02 <= light_ratio <= 0.6):
        return None
    return Box(top * 2, bottom * 2, x0 * 2, x1 * 2)


def _gray_candidates(rgb: np.ndarray, count: int = 3) -> list[tuple[int, int, int]]:
    """화면에서 흔한 어두운 회색(r≈g≈b) 후보. 박스 색은 단색이라 상위에 온다."""
    sub = rgb[::4, ::4].astype(np.int16)
    gray = (np.abs(sub[..., 0] - sub[..., 1]) <= 3) & (np.abs(sub[..., 1] - sub[..., 2]) <= 3)
    value = sub[..., 0]
    pick = gray & (value >= 30) & (value <= 120)
    counts = Counter((value[pick] // 2 * 2).tolist())
    return [(v + 1, v + 1, v + 1) for v, _ in counts.most_common(count)]


def detect_box_color(frames: list[np.ndarray], min_votes: int = 2) -> tuple[int, int, int]:
    """표본 프레임에서 박스가 가장 자주 확인되는 색. 없으면 SubtitleNotFound."""
    votes: Counter = Counter()
    exact: dict[int, list[np.ndarray]] = {}
    for rgb in frames:
        for color in _gray_candidates(rgb):
            box = find_box(rgb, color)
            if box is not None:
                inner = rgb[box.y0 + 1:box.y0 + 3, box.x0 + 2:box.x0 + 8].reshape(-1, 3)
                key = int(color[0])
                votes[key] += 1
                exact.setdefault(key, []).append(np.median(inner, axis=0))
                break
    if not votes or votes.most_common(1)[0][1] < min_votes:
        raise SubtitleNotFound("자막 박스를 찾지 못했습니다(자막이 없거나 다른 형식).")
    key = votes.most_common(1)[0][0]
    c = np.median(np.array(exact[key]), axis=0)
    return int(c[0]), int(c[1]), int(c[2])


def render_text(rgb: np.ndarray, box: Box, box_luma: float = 71.0):
    """박스 안을 흰 바탕 어두운 글자(그레이스케일 반전)로 바꾼 이미지들. 크기·여백에 따라 결과가 달라 여러 크기를 만든다."""
    from PIL import Image

    inner = rgb[box.y0 + 2:box.y1 - 2, box.x0 + 3:box.x1 - 3]
    if inner.size == 0:
        return
    gray = inner.mean(axis=2)
    ys, xs = np.where(gray >= TEXT_LUMA)
    if len(ys) < 10:
        return
    crop = gray[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    base = (255 - np.clip((crop - box_luma) * (255 / (255 - box_luma)), 0, 255)).astype(np.uint8)
    for height, margin in ((40, 20), (60, 25), (90, 30)):
        scale = height / base.shape[0]
        image = Image.fromarray(base).resize((max(1, int(base.shape[1] * scale)), height), Image.LANCZOS)
        yield np.pad(np.array(image), margin, constant_values=255)


def consensus(texts: list[str]) -> str:
    """변환별 결과 중 가장 많이 같은 것(공백 무시). 동률이면 한글이 많고 긴 것."""
    texts = [" ".join(t.split()) for t in texts if t and t.strip()]
    if not texts:
        return ""
    import re

    votes = Counter(re.sub(r"\s+", "", t) for t in texts)
    def score(t: str):
        return (votes[re.sub(r"\s+", "", t)], len(re.findall(r"[가-힣]", t)), len(t))
    return max(texts, key=score)


def read_box(reader, rgb: np.ndarray, box: Box, box_luma: float = 71.0) -> str:
    return consensus([reader.text(image) for image in render_text(rgb, box, box_luma)])


def _same_box(a: Box | None, b: Box | None, slack: int = 4) -> bool:
    if a is None or b is None:
        return a is b
    return all(abs(p - q) <= slack for p, q in ((a.x0, b.x0), (a.x1, b.x1), (a.y0, b.y0), (a.y1, b.y1)))


def _light_changed(a: np.ndarray, b: np.ndarray, ratio: float = 0.02) -> bool:
    # 박스 경계가 1~2픽셀 흔들려도 같은 자막이다: 공통 영역만 비교(크기 차가 크면 다른 자막)
    if abs(a.shape[0] - b.shape[0]) > 4 or abs(a.shape[1] - b.shape[1]) > 4:
        return True
    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    return (a[:h, :w] != b[:h, :w]).mean() > ratio




class SubtitleScanner:
    """프레임을 하나씩 받아 자막이 보이는 구간마다 Event를 만든다."""

    def __init__(self, reader, color, step: int = STEP):
        self.reader, self.color, self.step = reader, color, step
        self.events: list[Event] = []
        self.calls = 0
        self._current: Event | None = None
        self._prev_light: np.ndarray | None = None
        self._missing = 0
        self._first_missing = 0
        self._last_index = -1

    def feed(self, index: int, frame) -> None:
        self._last_index = index
        if index % self.step:
            return
        rgb = frame.to_ndarray(format="rgb24")
        box = find_box(rgb, self.color)
        if box is None:
            # 압축·페이드로 박스가 몇 프레임 안 잡히는 것은 같은 자막의 끊김으로 본다
            if self._current is not None:
                if self._missing == 0:
                    self._first_missing = index
                self._missing += 1
                if self._missing >= GAP_CHECKS:
                    self._current.end, self._current, self._prev_light = self._first_missing, None, None
            return
        self._missing = 0
        light = rgb[box.y0 + 2:box.y1 - 2, box.x0 + 3:box.x1 - 3].mean(axis=2) >= TEXT_LUMA
        cur = self._current
        if cur is not None and _same_box(cur.box, box) and self._prev_light is not None \
                and not _light_changed(self._prev_light, light):
            self._prev_light = light
            return
        if cur is not None:
            cur.end = index
        text = read_box(self.reader, rgb, box, float(sum(self.color)) / 3)
        self.calls += 1
        self._current = Event(index, index, text, box)
        self.events.append(self._current)
        self._prev_light = light

    def finish(self) -> list[Event]:
        if self._current is not None:
            self._current.end = self._first_missing if self._missing else self._last_index + 1
            self._current = None
        return self.events


def scan_subtitles(path, reader, color=None, step: int = STEP, progress=lambda i, n: None,
                   should_cancel=lambda: False):
    """(이벤트들, 박스 색, OCR 호출 수). color가 없으면 자동 검출(못 찾으면 SubtitleNotFound)."""
    from .scan import decode_pass

    if color is None:
        color = detect_box_color(sample_frames(path))
    scanner = SubtitleScanner(reader, color, step)
    decode_pass(path, [scanner], progress, should_cancel)
    return scanner.finish(), color, scanner.calls


def sample_frames(path, count: int = 40) -> list[np.ndarray]:
    import av

    container = av.open(str(path))
    stream = container.streams.video[0]
    duration = float(stream.duration * stream.time_base) if stream.duration else float(container.duration) / 1e6
    out = []
    for k in range(count):
        t = duration * (k + 0.5) / count
        container.seek(int(t / stream.time_base), stream=stream)
        for frame in container.decode(stream):
            if frame.time >= t:
                out.append(frame.to_ndarray(format="rgb24"))
                break
    container.close()
    return out


_STRAY_END = " |]」[「"


def tidy(text: str) -> str:
    """OCR이 줄 끝에 붙이는 막대·괄호 찌꺼기를 지운다. 내용은 건드리지 않는다."""
    return " ".join(text.split()).rstrip(_STRAY_END)


@dataclass
class CutSubtitle:
    texts: list[str]  # 읽은 자막(컷마다 겹치는 것, 비슷한 문구는 하나로)
    unread: bool = False  # 박스는 있었으나 읽지 못함


def _readable(text: str) -> bool:
    import re

    return len(re.findall(r"[가-힣]", text)) >= 2


def _similar(a: str, b: str) -> bool:
    import difflib
    import re

    na, nb = re.sub(r"[^가-힣0-9A-Za-z]", "", a), re.sub(r"[^가-힣0-9A-Za-z]", "", b)
    return na == nb or difflib.SequenceMatcher(None, na, nb).ratio() >= 0.9


def texts_for_cuts(events: list[Event], segments, min_overlap: int = 2) -> list[CutSubtitle]:
    """컷마다 겹치는 자막. 한 자막이 여러 컷에 걸치면 각 컷에 모두 넣는다(사람이 컷마다 적던 방식).
    한글이 2자 미만인 결과는 쓰지 않고 unread로 표시한다."""
    result = [CutSubtitle([]) for _ in segments]
    for ev in events:
        text = tidy(ev.text)
        for i, seg in enumerate(segments):
            overlap = min(ev.end, seg.end) - max(ev.start, seg.start)
            if overlap < min(min_overlap, seg.end - seg.start):
                continue
            cut = result[i]
            if not _readable(text):
                cut.unread = True
            elif not any(_similar(text, t) for t in cut.texts):
                cut.texts.append(text)
    for cut in result:
        if cut.texts:
            cut.unread = False  # 읽은 자막이 있으면 표시하지 않는다
    return result
