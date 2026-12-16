import numpy as np
import pytest

from shotlist_generator.colordetect import ColorNotFound, detect_text_color


def roi(color, seed, text=True, strokes=True, background=(255, 255, 255)):
    rng = np.random.default_rng(seed)
    img = np.full((76, 432, 3), background, dtype=np.uint8)
    if strokes:  # 프레임마다 위치가 다른 검은 선
        for _ in range(6):
            y, x = int(rng.integers(0, 70)), int(rng.integers(0, 400))
            img[y:y + 2, x:x + int(rng.integers(20, 120))] = (0, 0, 0)
    if text:
        x = int(rng.integers(10, 30))  # 컷마다 글자 모양은 달라도 색은 같다
        img[10:50, x:x + 90] = color
        img[20:30, x + 20:x + 60] = background
    noise = rng.integers(-2, 3, img.shape)
    return np.clip(img.astype(int) + noise, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("color", [(5, 41, 24), (200, 30, 30), (20, 20, 120), (0, 0, 0)])
def test_detects_overlay_color_among_black_strokes(color):
    found = detect_text_color([roi(color, s) for s in range(8)])
    assert max(abs(a - b) for a, b in zip(found, color)) <= 6


def test_robust_when_some_frames_are_dark_fades_or_have_no_text():
    frames = [roi((5, 41, 24), s) for s in range(6)] + [roi((5, 41, 24), 9, background=(24, 24, 24)), roi((5, 41, 24), 10, text=False)]
    found = detect_text_color(frames)
    assert max(abs(a - b) for a, b in zip(found, (5, 41, 24))) <= 6


def test_fails_when_no_consistent_color():
    frames = [roi((5, 41, 24), s, text=False, strokes=False) for s in range(6)]
    with pytest.raises(ColorNotFound):
        detect_text_color(frames)


def test_needs_enough_samples():
    with pytest.raises(ColorNotFound):
        detect_text_color([roi((5, 41, 24), 1)])
