"""컷 인덱서 평가: python tools/eval_cuts.py <영상> <정답.xlsx> [탭이름]  (정답 탭: 컷넘버, 길이). 탭 이름 기본값은 환경변수 SHOTLIST_TRUTH_SHEET.
작품 내용은 출력하지 않고 경계/번호 일치 통계와 불일치 위치(프레임, 번호)만 낸다."""
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shotlist_generator.ocr import Reader  # noqa: E402
from shotlist_generator.scan import ScanConfig, scan  # noqa: E402


def truth(path, sheet_name=None):
    import os
    sheet = openpyxl.load_workbook(path, data_only=True)[sheet_name or os.environ["SHOTLIST_TRUTH_SHEET"]]
    rows, start = [], 0
    for r in range(7, sheet.max_row + 1):
        if not isinstance(sheet.cell(r, 1).value, (int, float)):
            continue
        length = int(sheet.cell(r, 5).value)
        rows.append((start, start + length, str(sheet.cell(r, 2).value)))
        start += length
    return rows


def evaluate(segments, rows):
    pred = {s.start: s for s in segments}
    hit = [r for r in rows if r[0] in pred]
    label_ok = [r for r in hit if pred[r[0]].label.kind == "normal" and pred[r[0]].label.number == r[2]]
    extra = [s for s in segments if s.start not in {r[0] for r in rows}]
    return hit, label_ok, extra


if __name__ == "__main__":
    video, answer = sys.argv[1], sys.argv[2]
    config = ScanConfig()
    for arg in sys.argv[3:]:
        key, value = arg.split("=")
        setattr(config, key, type(getattr(config, key))(value))
    rows = truth(answer)  # 탭 이름: SHOTLIST_TRUTH_SHEET
    total, fps, segments, calls, color = scan(video, Reader(), config)
    hit, label_ok, extra = evaluate(segments, rows)
    print(f"frames={total} truth_cuts={len(rows)} truth_total={rows[-1][1]} segments={len(segments)} ocr_calls={calls} text_color={color}")
    print(f"boundary_hit={len(hit)}/{len(rows)} label_ok_at_hit={len(label_ok)} extra_boundaries={len(extra)}")
    flagged = {s.start for s in segments if s.flags}
    wrong = [r for r in rows if r not in hit or r not in label_ok]
    caught = [r for r in wrong if (r[0] in flagged) or any(s.flags and abs(s.start - r[0]) <= 12 for s in segments)]
    print(f"flagged_segments={len(flagged)} errors={len(wrong)} errors_near_flag={len(caught)} extra_flagged={sum(1 for s in extra if s.flags)}/{len(extra)}")
    print("missed:", [(r[0], r[2]) for r in rows if r not in hit][:60])
    print("hit_but_wrong_label:", [(r[0], r[2], segments[[s.start for s in segments].index(r[0])].label.raw) for r in hit if r not in label_ok][:40])
    print("extra:", [(s.start, ascii(s.label.raw)) for s in extra][:40])
