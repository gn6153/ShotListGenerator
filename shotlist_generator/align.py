"""컷↔씬 정렬(규칙 기반, 외부 모델 없음).

1. 신뢰할 수 있는 음성 발화를 시나리오 대사와 비교해 씬 후보에 점수를 매긴다(희소한 낱말쌍에 가중).
2. 씬은 영상에서 시나리오 순서대로 나온다고 보고, 순서가 맞는 앵커 집합을 고른다.
3. 컷에 씬을 붙인다. 근거 없는 구간은 씬을 정하지 않고 후보와 검수 사유만 남긴다.
   - anchored: 컷 안에 앵커 발화가 있음
   - inferred: 같은 씬의 앞뒤 앵커 사이
   - uncertain: 씬 경계이거나 앵커 밖 → scene=None, candidates에 후보
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

MIN_HANGUL = 6  # 이보다 짧은 발화는 씬을 가르는 근거로 쓰지 않는다
MIN_SCORE = 0.35
MIN_MARGIN = 0.15


@dataclass(frozen=True)
class Anchor:
    time: float
    scene: int
    score: float
    text: str


@dataclass
class CutScene:
    scene: int | None = None
    basis: str = "uncertain"  # anchored | inferred | uncertain
    candidates: tuple[int, ...] = ()
    flags: list[str] = field(default_factory=list)


def _grams(text: str) -> set[str]:
    h = re.sub(r"[^가-힣]", "", text)
    return {h[i:i + 2] for i in range(len(h) - 1)}


def _hangul_len(text: str) -> int:
    return len(re.findall(r"[가-힣]", text))


_INLINE = re.compile(r"<([^<>]*)>")


def _spoken_text(scene) -> str:
    """씬의 대사 줄 + 지문 속 `<(이름)(V.O) 대사>` 조각."""
    parts = [l.text for l in scene.lines if l.kind == "dialogue"]
    for l in scene.lines:
        if l.kind in ("action", "flash"):
            parts += [re.sub(r"\([^)]*\)", " ", m) for m in _INLINE.findall(l.text)]
    return " ".join(parts)


class SceneIndex:
    """씬별 대사 낱말쌍과 희소도 가중치."""

    def __init__(self, scenario):
        self.numbers = [s.number for s in scenario.scenes]
        self.grams = {s.number: _grams(_spoken_text(s)) for s in scenario.scenes}
        n = max(1, len(self.numbers))
        df: dict[str, int] = {}
        for g in self.grams.values():
            for b in g:
                df[b] = df.get(b, 0) + 1
        self.weight = {b: math.log(n / c) if n > 1 else 1.0 for b, c in df.items()}

    def scores(self, text: str) -> dict[int, float]:
        u = _grams(text)
        # 어느 씬에도 없는 낱말쌍(인식 오류)은 분모에서 빼서 오인식이 점수를 깎지 않게 한다
        known = sum(self.weight[b] for b in u if b in self.weight) or 1.0
        return {n: sum(self.weight[b] for b in u if b in self.grams[n]) / known if known else 0.0 for n in self.numbers}


def find_anchors(index: SceneIndex, utts) -> list[Anchor]:
    """발화마다 점수가 뚜렷한 씬이 있으면 앵커 후보로 삼는다."""
    out = []
    for u in utts:
        if _hangul_len(u.text) < MIN_HANGUL or len(index.numbers) == 0:
            continue
        sc = index.scores(u.text)
        ranked = sorted(sc.items(), key=lambda kv: kv[1], reverse=True)
        best, score = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        if score >= MIN_SCORE and (len(ranked) == 1 or score - second >= MIN_MARGIN):
            out.append(Anchor(u.start, best, score, u.text))
    return out


def monotonic(anchors: list[Anchor]) -> list[Anchor]:
    """씬 번호가 시간순으로 줄어들지 않게 점수 합이 최대인 부분 수열을 고른다."""
    n = len(anchors)
    if n == 0:
        return []
    best = [a.score for a in anchors]
    prev = [-1] * n
    for i in range(n):
        for j in range(i):
            if anchors[j].scene <= anchors[i].scene and best[j] + anchors[i].score > best[i]:
                best[i], prev[i] = best[j] + anchors[i].score, j
    i = max(range(n), key=lambda k: best[k])
    chain = []
    while i != -1:
        chain.append(anchors[i])
        i = prev[i]
    return chain[::-1]


def align(scenario, utts, segments, fps: float, min_probability: float | None = None) -> tuple[list[CutScene], list[Anchor]]:
    """컷마다 씬을 붙인다. 반환: (컷별 결과, 사용한 앵커)."""
    from .speech import MIN_PROBABILITY, frame_of, is_reliable

    mp = MIN_PROBABILITY if min_probability is None else min_probability
    index = SceneIndex(scenario)
    reliable = sorted((u for u in utts if is_reliable(u, mp)), key=lambda u: u.start)  # 순서 제약은 시간순 입력이 전제
    chain = monotonic(find_anchors(index, reliable))

    # 앵커가 있는 컷 번호
    by_cut: dict[int, list[Anchor]] = {}
    from bisect import bisect_right

    starts = [s.start for s in segments]
    for a in chain:
        f = frame_of(a.time, fps)
        i = bisect_right(starts, f) - 1
        if 0 <= i < len(segments) and f < segments[i].end:
            by_cut.setdefault(i, []).append(a)

    result = [CutScene() for _ in segments]
    anchored = sorted(by_cut)
    numbers = index.numbers
    for i, anchors in by_cut.items():
        scenes = sorted({a.scene for a in anchors})
        r = result[i]
        if len(scenes) == 1:
            r.scene, r.basis, r.candidates = scenes[0], "anchored", (scenes[0],)
        else:  # 한 컷 안에서 씬이 바뀌는 앵커: 정하지 않는다
            r.candidates, r.flags = tuple(scenes), ["씬 매칭 불확실"]

    # 앵커 사이 채우기
    for a_i, b_i in zip(anchored, anchored[1:]):
        sa, sb = result[a_i].scene, result[b_i].scene
        for k in range(a_i + 1, b_i):
            r = result[k]
            if sa is not None and sa == sb:
                r.scene, r.basis, r.candidates = sa, "inferred", (sa,)
            else:
                lo = sa if sa is not None else (min(result[a_i].candidates) if result[a_i].candidates else None)
                hi = sb if sb is not None else (max(result[b_i].candidates) if result[b_i].candidates else None)
                r.candidates = tuple(n for n in numbers if lo is not None and hi is not None and lo <= n <= hi)
                r.flags = ["씬 경계 불확실"]
    # 첫/마지막 앵커 밖
    if anchored:
        for k in range(0, anchored[0]):
            hi = result[anchored[0]].scene or (min(result[anchored[0]].candidates or (numbers[-1],)))
            result[k].candidates = tuple(n for n in numbers if n <= hi)
            result[k].flags = ["씬 매칭 불확실(앵커 앞)"]
        for k in range(anchored[-1] + 1, len(segments)):
            lo = result[anchored[-1]].scene or (max(result[anchored[-1]].candidates or (numbers[0],)))
            cands = tuple(n for n in numbers if n >= lo)
            result[k].candidates = cands
            if len(cands) == 1:  # 남은 씬이 하나뿐이면 그 씬으로 추정하되 검수 표시
                result[k].scene, result[k].basis = cands[0], "inferred"
                result[k].flags = ["마지막 앵커 이후(추정)"]
            else:
                result[k].flags = ["씬 매칭 불확실(앵커 뒤)"]
    else:
        for r in result:
            r.candidates = tuple(numbers)
            r.flags = ["씬 매칭 불확실(근거 발화 없음)"]
    return result, chain
