"""프로토타입 실행: python tools/try_thumbs.py <영상> <출력폴더> -> 컷 구간을 찾고 시작 프레임 썸네일을 내보낸다."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shotlist_generator.ocr import Reader  # noqa: E402
from shotlist_generator.scan import scan  # noqa: E402
from shotlist_generator.thumbs import export_thumbnails  # noqa: E402

if __name__ == "__main__":
    t = time.time()
    total, fps, segments, calls, color = scan(sys.argv[1], Reader())
    print(f"scan: frames={total} fps={fps} segments={len(segments)} seconds={time.time() - t:.1f}")
    t = time.time()
    records = export_thumbnails(sys.argv[1], segments, sys.argv[2], fps)
    print(f"thumbnails={len(records)} seconds={time.time() - t:.1f} flagged={sum(1 for r in records if r.review)}")
