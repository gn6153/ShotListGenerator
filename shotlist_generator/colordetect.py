"""좌상단 컷 표기 글자색을 영상에서 자동으로 찾는다.

표기는 컷이 바뀌어도 같은 단색으로 계속 나오고, 배경 그림은 프레임마다 달라진다. 영상 여러 곳에서 ROI의 색 분포를 보고
표본마다 일관되게 많이 나오는 색을 글자색으로 본다(중앙값). 흰색에 가까운 색은 제외한다.
"""
import numpy as np

STEP = 8                 # 색을 8단계 간격 칸으로 묶는다(압축 잡음 흡수)
WHITEISH = 176           # 세 채널이 모두 이 이상이면 배경 흰색 계열로 제외
MIN_PIXELS = 150         # 중앙값 기준 이만큼도 안 나오면 검출 실패


class ColorNotFound(RuntimeError):
    pass


def _smooth(hist: np.ndarray) -> np.ndarray:
    """3×3×3 이웃 칸을 더한다(글자색이 인접 칸으로 퍼지는 것을 합침)."""
    padded = np.pad(hist, 1)
    total = np.zeros_like(hist)
    n = hist.shape[0]
    for dy in range(3):
        for dx in range(3):
            for dz in range(3):
                total += padded[dy:dy + n, dx:dx + n, dz:dz + n]
    return total


def detect_text_color(rois: list[np.ndarray]) -> tuple[int, int, int]:
    """rois: 서로 다른 시점의 ROI 이미지(RGB uint8) 목록. 글자색 (R, G, B)를 돌려주고 못 찾으면 ColorNotFound."""
    if len(rois) < 3:
        raise ColorNotFound("글자색을 찾기에는 표본 프레임이 부족합니다")
    bins = 256 // STEP
    hists = []
    for roi in rois:
        q = (roi.reshape(-1, 3) // STEP).astype(np.int64)
        hist = np.bincount(q[:, 0] * bins * bins + q[:, 1] * bins + q[:, 2], minlength=bins ** 3).reshape(bins, bins, bins)
        hists.append(_smooth(hist))
    stack = np.stack(hists)
    score = np.median(stack, axis=0)
    light = WHITEISH // STEP
    score[light:, light:, light:] = 0
    best = np.unravel_index(int(score.argmax()), score.shape)
    if score[best] < MIN_PIXELS:
        raise ColorNotFound("일정하게 나타나는 글자색을 찾지 못했습니다")
    center = (np.array(best) + 0.5) * STEP
    pixels = [p for roi in rois for p in [roi.reshape(-1, 3)]]
    allpx = np.concatenate(pixels).astype(np.int32)
    near = allpx[((allpx - center) ** 2).sum(axis=1) <= (1.5 * STEP) ** 2 * 3]
    return tuple(int(round(v)) for v in np.median(near, axis=0))
