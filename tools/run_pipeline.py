"""통합 분석 실행: python tools/run_pipeline.py <영상> <시나리오 docx|-> <출력 루트> <에피소드>"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")
from shotlist_generator import pipeline  # noqa: E402

if __name__ == "__main__":
    video, scen, root, episode = sys.argv[1:5]
    opt = pipeline.Options(Path(video), Path(root), episode, Path(scen) if scen != "-" else None)
    t0 = time.time()
    last = {}

    def progress(stage, fraction):
        if int(fraction * 10) != last.get(stage):
            last[stage] = int(fraction * 10)
            print(f"[{time.time() - t0:6.1f}s] {stage} {fraction:.0%}", flush=True)

    try:
        r = pipeline.run(opt, progress=progress)
    except pipeline.AnalysisError as error:
        raise SystemExit(str(error))
    a = r.analysis
    print(f"cuts={len(r.rows)} frames={a.total_frames} fps={a.fps} ocr_calls={a.ocr_calls} "
          f"flagged={sum(1 for x in r.rows if x.note)} total={time.time() - t0:.1f}s")
    for w in a.warnings:
        print("경고:", w)
    print(r.xlsx)
