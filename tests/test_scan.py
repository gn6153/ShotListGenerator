import numpy as np

from shotlist_generator.scan import ScanConfig, changed, mask_of, render_variants

CFG = ScanConfig(text_color=(5, 41, 24))


def frame_with_text(color=(5, 41, 24), box=(5, 5, 20, 12)):
    img = np.full((40, 100, 3), 255, dtype=np.uint8)
    y, x, h, w = box
    img[y:y + h, x:x + w] = color
    return img


def test_mask_picks_only_text_color_and_ignores_black_lines():
    img = frame_with_text()
    img[30:32, :] = (0, 0, 0)  # 배경의 검은 선
    mask = mask_of(img, CFG.text_color, CFG.tolerance)
    assert mask[10, 10] and not mask[30, 10]


def test_no_overflow_on_white_background():
    img = np.full((10, 10, 3), 255, dtype=np.uint8)
    assert not mask_of(img, CFG.text_color, CFG.tolerance).any()


def test_changed_detects_small_glyph_difference_but_not_identical():
    a = mask_of(frame_with_text(), CFG.text_color, CFG.tolerance)
    b = mask_of(frame_with_text(box=(5, 5, 20, 12)), CFG.text_color, CFG.tolerance)
    assert not changed(a, b, CFG)
    c = b.copy()
    c[8:12, 8:14] = ~c[8:12, 8:14]
    assert changed(a, c, CFG)
    assert changed(None, a, CFG)


def test_no_text_yields_no_ocr_variants():
    assert list(render_variants(np.full((40, 100, 3), 255, dtype=np.uint8), CFG)) == []


def test_variants_are_black_on_white_with_margin():
    first = next(render_variants(frame_with_text(), CFG))
    assert first[0, 0] == 255 and (first == 0).any()
