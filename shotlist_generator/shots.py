"""컷 구간·썸네일·설정을 샷리스트 한 행(ShotRow)으로 모은다. 분석하지 못한 열(time/bg/chr/prp/대사)은 빈칸으로 둔다."""
import re
from dataclasses import dataclass, field

from .cutindex import Segment
from .thumbs import ThumbRecord


@dataclass
class ShotRow:
    order: int
    cut_label: str                 # B열: OCR 원문(문자열, 선행 0 보존)
    start_frame: int               # C열: 설정값(기본 101)
    length: int                    # E열
    thumbnail: str = ""            # 썸네일 파일 경로(없으면 빈 문자열)
    video_name: str = ""           # G열
    time: str = ""
    bg: str = ""
    chr: list[str] = field(default_factory=list)
    prp: list[str] = field(default_factory=list)
    dialogue: str = ""
    reasons: list[str] = field(default_factory=list)  # 도구가 붙인 검수 사유(확인함으로 비울 수 있음)
    memo: str = ""                 # 사용자가 쓴 비고(도구가 지우지 않는다)
    video_start: int = 0           # 영상 안의 실제 시작 프레임(0부터). C열 start_frame은 설정값이라 별개

    @property
    def end_frame(self) -> int:    # D열 = C + E - 1
        return self.start_frame + self.length - 1

    @property
    def note(self) -> str:
        """P열 내용: '검수 필요: 사유1, 사유2' + (있으면) 줄바꿈 후 내 메모."""
        parts = []
        if self.reasons:
            parts.append("검수 필요: " + ", ".join(dict.fromkeys(self.reasons)))
        if self.memo:
            parts.append(self.memo)
        return "\n".join(parts)


def rows_from(segments: list[Segment], records: list[ThumbRecord], thumb_dir, episode: str, start_frame: int = 101) -> list[ShotRow]:
    """G열 파일명은 번호가 정상 4자리이고 중복되지 않은 컷에만 `{episode}_{번호}.mp4`로 넣는다(그 외는 비워 검수)."""
    if len(segments) != len(records):
        raise ValueError("구간과 썸네일 수가 다릅니다")
    counts: dict[str, int] = {}
    for seg in segments:
        if seg.label.kind == "normal":
            counts[seg.label.number] = counts.get(seg.label.number, 0) + 1
    rows = []
    for order, (seg, rec) in enumerate(zip(segments, records), 1):
        unique = seg.label.kind == "normal" and counts[seg.label.number] == 1
        name = f"{episode}_{seg.label.number}.mp4" if unique else ""
        rows.append(ShotRow(order, seg.label.raw, start_frame, seg.length, str(thumb_dir / rec.filename) if thumb_dir else "",
                            name, reasons=list(seg.flags), video_start=seg.start))
    return rows


def valid_episode(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9가-힣_\-]{1,40}", name))
