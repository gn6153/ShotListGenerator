"""영상을 프레임 순서대로 한 번 디코딩하며 좌상단 컷 표기가 바뀐 곳에서만 OCR을 호출한다.

표기 글자는 단색이라 그 색의 픽셀 마스크가 바뀌면 후보로 본다. 글자색은 프로젝트마다 다를 수 있어 설정값이다.
마스크가 비어 있으면(표기 없음) 그것도 하나의 상태다. OCR은 변화 프레임에서만 호출한다.
"""
from dataclasses import dataclass

import av
import numpy as np

from .cutindex import Observation, build_segments

ROI = (0.0, 0.14, 0.0, 0.45)  # 세로 시작·끝, 가로 시작·끝(전체 대비 비율)


@dataclass
class ScanConfig:
    text_color: tuple[int, int, int] | None = None   # None이면 영상에서 자동 검출
    tolerance: float = 22.0
    change_ratio: float = 0.01   # 마스크가 이만큼 달라지면 변화
    min_change_pixels: int = 12
    scale_width: int = 960       # 변화 감지용 축소 폭


def mask_of(rgb: np.ndarray, color, tolerance: float) -> np.ndarray:
    diff = rgb.astype(np.int32) - np.array(color, dtype=np.int32)
    return (diff * diff).sum(axis=2) <= tolerance * tolerance


def changed(previous: np.ndarray | None, current: np.ndarray, config: ScanConfig) -> bool:
    if previous is None:
        return True
    size = max(int(previous.sum()), int(current.sum()))
    flips = int((previous ^ current).sum())
    return flips >= max(config.min_change_pixels, config.change_ratio * size)


def _trim(mask: np.ndarray, min_pixels: int = 3) -> np.ndarray | None:
    """글자 덩어리만 남기도록 가장자리의 점 노이즈 열·행을 잘라 낸다. 글자가 없으면 None."""
    cols = np.nonzero(mask.sum(axis=0) >= min_pixels)[0]
    rows = np.nonzero(mask.sum(axis=1) >= min_pixels)[0]
    if len(cols) == 0 or len(rows) == 0:
        return None
    return mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def render_variants(rgb: np.ndarray, config: ScanConfig):
    """OCR에 넣을 이미지들(흰 바탕 검은 글자). Windows OCR은 여백·글자 크기에 민감해 여러 형태를 시도한다."""
    from PIL import Image

    trimmed = _trim(mask_of(rgb, config.text_color, config.tolerance))
    if trimmed is None:
        return
    base = np.where(trimmed, 0, 255).astype(np.uint8)
    for height, margin in ((80, 30), (150, 60), (60, 30)):
        scale = height / base.shape[0]
        image = Image.fromarray(base).resize((max(1, int(base.shape[1] * scale)), height), Image.LANCZOS)
        yield np.pad(np.array(image), margin, constant_values=255)


def read_label(reader, rgb: np.ndarray, config: ScanConfig) -> str:
    """표기를 읽는다. 정상 번호(4자리)가 나오면 바로 쓰고, 아니면 다른 형태로 다시 읽어 본다. 글자가 없으면 빈 문자열."""
    from .labels import classify

    first = ""
    for image in render_variants(rgb, config):
        text = " ".join(reader.text(image).split())
        if classify(text).kind == "normal":
            return text
        first = first or text
    return first


def roi_slice(height: int, width: int):
    y0, y1, x0, x1 = ROI
    return slice(int(height * y0), int(height * y1)), slice(int(width * x0), int(width * x1))


def sample_rois(path, config: ScanConfig, count: int = 12) -> list[np.ndarray]:
    """영상 여러 곳(앞에서 뒤까지 고르게)에서 ROI를 뽑는다. 글자색 검출용."""
    container = av.open(str(path))
    try:
        stream = container.streams.video[0]
        duration = float(container.duration or 0) / av.time_base
        rois = []
        for k in range(count):
            container.seek(int(duration * (k + 0.5) / count / stream.time_base), stream=stream)
            for frame in container.decode(stream):
                small = frame.reformat(width=config.scale_width, format="rgb24").to_ndarray()
                rows, cols = roi_slice(*small.shape[:2])
                rois.append(small[rows, cols])
                break
        return rois
    finally:
        container.close()


class LabelScanner:
    """프레임을 하나씩 받아 좌상단 컷 표기가 바뀐 곳에서만 OCR을 호출한다."""

    def __init__(self, reader, config: ScanConfig):
        if config.text_color is None:
            raise ValueError("글자색이 필요합니다(prepare_config로 먼저 검출)")
        self.reader, self.config = reader, config
        self.observations: list[Observation] = []
        self.calls = 0
        self._previous = None

    def feed(self, index: int, frame) -> None:
        config = self.config
        small = frame.reformat(width=config.scale_width, format="rgb24").to_ndarray()
        rows, cols = roi_slice(*small.shape[:2])
        mask = mask_of(small[rows, cols], config.text_color, config.tolerance)
        if changed(self._previous, mask, config):
            full = frame.to_ndarray(format="rgb24")
            rows, cols = roi_slice(*full.shape[:2])
            self.observations.append(
                Observation(index, read_label(self.reader, full[rows, cols], config), float(small.mean())))
            self.calls += 1
        self._previous = mask

    def finish(self, total: int):
        return build_segments(self.observations, total)


def prepare_config(path, config: ScanConfig) -> ScanConfig:
    """글자색이 설정에 없으면 영상에서 자동 검출한다(못 찾으면 ColorNotFound)."""
    from dataclasses import replace

    from .colordetect import detect_text_color

    if config.text_color is None:
        return replace(config, text_color=detect_text_color(sample_rois(path, config)))
    return config


def decode_pass(path, scanners, progress=lambda index, total: None, should_cancel=lambda: False):
    """영상을 한 번만 디코딩하며 모든 스캐너에 프레임을 준다. (총 프레임 수, fps)"""
    from .cancel import Cancelled

    container = av.open(str(path))
    try:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        rate = stream.average_rate
        total = stream.frames
        index = -1
        for index, frame in enumerate(container.decode(stream)):
            if index % 50 == 0 and should_cancel():
                raise Cancelled()
            for scanner in scanners:
                scanner.feed(index, frame)
            if index % 500 == 0:
                progress(index, total)
        total = index + 1
    finally:
        container.close()
    return total, float(rate)


def scan(path, reader, config: ScanConfig = ScanConfig(), progress=lambda index, total: None,
         should_cancel=lambda: False):
    """(총 프레임 수, fps, 구간 목록, OCR 호출 수, 사용한 글자색). 글자색이 설정에 없으면 자동 검출하고 못 찾으면 ColorNotFound."""
    config = prepare_config(path, config)
    scanner = LabelScanner(reader, config)
    total, fps = decode_pass(path, [scanner], progress, should_cancel)
    return total, fps, scanner.finish(total), scanner.calls, config.text_color
