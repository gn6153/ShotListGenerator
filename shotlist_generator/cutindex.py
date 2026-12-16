"""관측된 컷 표기 목록을 컷 구간으로 만들고 검수 사유를 붙인다. 경계는 [start, end)이며 번호를 읽지 못한 구간도 버리지 않는다."""
from dataclasses import dataclass

from .labels import Label, classify

DARK_LUMA = 120.0    # 경계 프레임 평균 밝기가 이보다 낮으면 페이드 중으로 본다(샘플: 페이드 프레임 24~104, 일반 컷 200 안팎)
SHORT_FRAMES = 4     # 이보다 짧은 구간은 오독일 수 있어 검수 표시(삭제하지 않는다)

_KIND_REASON = {"none": "번호 미인식", "other": "번호 형식 확인", "annotated": "괄호 주석 번호", "merged": "번호 병합 표기"}


@dataclass(frozen=True)
class Observation:
    index: int
    text: str
    luma: float | None = None   # 그 프레임의 평균 밝기(0~255)


@dataclass(frozen=True)
class Segment:
    start: int          # 첫 프레임 인덱스(포함)
    end: int            # 끝 프레임 인덱스(제외)
    label: Label
    flags: tuple[str, ...] = ()

    @property
    def length(self) -> int:
        return self.end - self.start

    @property
    def review_note(self) -> str:
        """P열(비고)에 적을 문구. 사유가 없으면 빈 문자열."""
        return "검수 필요: " + ", ".join(self.flags) if self.flags else ""


def build_segments(observations, total_frames: int) -> list[Segment]:
    """observations: 표기가 바뀐 것으로 관측된 Observation(또는 (프레임, 원문) 튜플). 같은 표기가 이어지면 하나로 합친다.

    첫 관측이 0번 프레임이 아니면 앞부분은 표기 없는 구간으로 둔다(이전 컷에 붙이지 않는다).
    """
    if total_frames <= 0:
        return []
    items = sorted((o if isinstance(o, Observation) else Observation(*o) for o in observations), key=lambda o: o.index)
    points: list[Observation] = []
    if not items or items[0].index > 0:
        points.append(Observation(0, ""))
    for item in items:
        if not 0 <= item.index < total_frames:
            raise ValueError(f"프레임 번호가 범위 밖입니다: {item.index}")
        text = " ".join(item.text.split())
        item = Observation(item.index, text, item.luma)
        if points and points[-1].text == text:
            continue
        if points and points[-1].index == item.index:
            points[-1] = item
        else:
            points.append(item)
    ends = [p.index for p in points[1:]] + [total_frames]
    segments: list[Segment] = []
    seen: set[str] = set()
    for point, end in zip(points, ends):
        label = classify(point.text)
        flags = []
        if label.kind in _KIND_REASON:
            flags.append(_KIND_REASON[label.kind])
        if label.kind == "normal":
            if label.number in seen:
                flags.append("번호 반복")
            seen.add(label.number)
        if point.index > 0 and point.luma is not None and point.luma < DARK_LUMA:
            flags.append("페이드 경계")
        if end - point.index < SHORT_FRAMES:
            flags.append("짧은 구간")
        segments.append(Segment(point.index, end, label, tuple(flags)))
    return segments
