"""프로토타입 실행: python tools/try_scan.py <영상> -> 구간 목록 출력(작품 내용은 기록하지 않는다)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shotlist_generator.ocr import Reader  # noqa: E402
from shotlist_generator.scan import scan  # noqa: E402

if __name__ == "__main__":
    t = time.time()
    total, fps, segments, calls, color = scan(sys.argv[1], Reader(), progress=lambda i, n: print(f"{i}/{n}", file=sys.stderr))
    print(f"frames={total} fps={fps} segments={len(segments)} ocr_calls={calls} text_color={color} seconds={time.time() - t:.1f}")
    for s in segments:
        print(s.start, s.end, s.length, s.label.kind, ascii(s.label.raw))
