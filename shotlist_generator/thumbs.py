"""컷 시작 프레임의 썸네일을 프레임 번호 기준으로 정확히 뽑아 폴더로 내보낸다(결정적 코드, 모델·네트워크 없음).

프레임 번호는 표시 시각(pts)과 fps로 계산한 0부터의 인덱스이며 뽑은 프레임이 요청한 번호와 다르면 오류로 중단한다.
출력은 임시 폴더에 만든 뒤 성공했을 때만 최종 폴더로 옮겨, 취소·실패 시 반쪽짜리 결과가 남지 않게 한다.
"""
import csv
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import av

from .cutindex import Segment

from .cancel import Cancelled  # noqa: F401  (공용 취소 예외를 다시 내보냄)





class FrameMismatch(RuntimeError):
    pass


@dataclass(frozen=True)
class ThumbRecord:
    order: int           # 1부터
    filename: str
    label: str           # 좌상단 표기 원문(비어 있을 수 있음)
    start_frame: int     # 영상 프레임 인덱스(0부터)
    length: int
    review: str          # "검수 필요: …" 또는 빈 문자열


def safe_name(order: int, label: str) -> str:
    """파일명: 순서 3자리 + 표기(윈도우 금지 문자 제거). 표기가 없으면 nolabel."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", label).strip("._")
    return f"{order:03d}_{cleaned or 'nolabel'}.jpg"


def frame_at(container, stream, index: int, fps: float):
    """프레임 인덱스 index의 프레임. 가까운 앞쪽 키프레임으로 이동해 순서대로 디코딩하고, 번호가 맞는지 확인한다."""
    seconds = max(0.0, (index - 0.5) / fps)
    container.seek(int(seconds / stream.time_base), stream=stream)
    for frame in container.decode(stream):
        found = round(float(frame.pts * stream.time_base) * fps)
        if found >= index:
            if found != index:
                raise FrameMismatch(f"프레임 {index}를 찾지 못했습니다(대신 {found})")
            return frame
    raise FrameMismatch(f"프레임 {index}가 영상 끝을 넘었습니다")


def export_thumbnails(video, segments: list[Segment], out_dir, fps: float, width: int = 320, quality: int = 85,
                      progress=lambda done, total: None, should_cancel=lambda: False) -> list[ThumbRecord]:
    """각 구간의 시작 프레임을 JPEG로 저장하고 manifest.csv를 함께 쓴다. out_dir가 이미 있으면 덮어쓰지 않고 오류."""
    out = Path(out_dir)
    if out.exists():
        raise FileExistsError(f"이미 있는 폴더입니다: {out}")
    temp = out.with_name(out.name + ".partial")
    if temp.exists():
        shutil.rmtree(temp)
    temp.mkdir(parents=True)
    records: list[ThumbRecord] = []
    container = av.open(str(video))
    try:
        stream = container.streams.video[0]
        for order, segment in enumerate(segments, 1):
            if should_cancel():
                raise Cancelled("취소했습니다")
            frame = frame_at(container, stream, segment.start, fps)
            image = frame.to_image()
            height = max(1, round(image.height * width / image.width))
            image = image.resize((width, height))
            name = safe_name(order, segment.label.raw)
            image.save(temp / name, "JPEG", quality=quality)
            records.append(ThumbRecord(order, name, segment.label.raw, segment.start, segment.length, segment.review_note))
            progress(order, len(segments))
        with open(temp / "manifest.csv", "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["order", "filename", "label", "start_frame", "length", "review"])
            for r in records:
                writer.writerow([r.order, r.filename, r.label, r.start_frame, r.length, r.review])
        temp.rename(out)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    finally:
        container.close()
    return records


def rewrite_thumbnails(video, thumb_dir, rows, indices, fps: float, width: int = 320, quality: int = 85,
                       should_cancel=lambda: False) -> None:
    """시작 프레임이 바뀐 컷(rows[i].video_start)의 썸네일 파일만 다시 만든다. 파일 이름은 그대로.

    임시 파일에 쓴 뒤 교체하므로 실패해도 기존 썸네일은 남는다."""
    container = av.open(str(video))
    try:
        stream = container.streams.video[0]
        for i in indices:
            if should_cancel():
                raise Cancelled("취소했습니다")
            target = Path(rows[i].thumbnail)
            frame = frame_at(container, stream, rows[i].video_start, fps)
            image = frame.to_image()
            image = image.resize((width, max(1, round(image.height * width / image.width))))
            temp = target.with_name(target.stem + ".new.jpg")
            image.save(temp, "JPEG", quality=quality)
            temp.replace(target)
    finally:
        container.close()


def write_manifest(thumb_dir, rows) -> None:
    """현재 행 상태로 manifest.csv를 다시 쓴다(구글 시트 스크립트가 읽는 파일)."""
    path = Path(thumb_dir) / "manifest.csv"
    temp = path.with_name("manifest.new.csv")
    with open(temp, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["order", "filename", "label", "start_frame", "length", "review"])
        for r in rows:
            writer.writerow([r.order, Path(r.thumbnail).name, r.cut_label, r.video_start, r.length,
                             ("검수 필요: " + ", ".join(r.reasons)) if r.reasons else ""])
    temp.replace(path)
