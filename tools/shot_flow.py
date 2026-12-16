"""실제 영상으로 분석→검수→저장 화면을 차례로 캡처(검증용, 로컬 전용).
python tools/shot_flow.py <영상> <시나리오|-> <출력 PNG 접두사>  — 임시 폴더에 결과를 만들고 끝나면 지운다."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import ImageGrab  # noqa: E402

from shotlist_generator.pipeline import Options  # noqa: E402
from shotlist_generator.ui.app import App  # noqa: E402


def grab(app, path):
    app.attributes("-topmost", True)
    for _ in range(10):
        app.update()
        time.sleep(0.05)
    x, y, w, h = app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height()
    ImageGrab.grab((x - 8, y - 40, x + w + 8, y + h + 8)).save(path)
    app.attributes("-topmost", False)


if __name__ == "__main__":
    video, scenario, prefix = sys.argv[1], sys.argv[2], sys.argv[3]
    tmp = Path(tempfile.mkdtemp())
    app = App(tmp / "settings.json")
    app.geometry("1400x820+40+20")
    opts = Options(video=Path(video), out_root=tmp, episode="EP001", scenario=None if scenario == "-" else Path(scenario),
                   expected_fps=24.0)
    app.start_analysis(opts)
    shot = False
    end = time.monotonic() + 900
    while app.current == "analysis" and time.monotonic() < end:
        app.update()
        time.sleep(0.05)
        if not shot and time.monotonic() % 1 < 0.05 and app.screens["analysis"].fractions.get("video", 0) > 0.3:
            grab(app, f"{prefix}_analysis.png")
            shot = True
    if app.current == "review":
        grab(app, f"{prefix}_review.png")
        review = app.screens["review"]
        review.set_filter(True)
        review.jump_flag(1)
        grab(app, f"{prefix}_review_detail.png")
        review.tree.selection_set(review.tree.get_children()[:3])
        grab(app, f"{prefix}_review_bulk.png")
        app.go_save()
        grab(app, f"{prefix}_save.png")
        app.session.saved = False
    app.session and shutil.rmtree(app.session.folder, ignore_errors=True)
    app.destroy()
    shutil.rmtree(tmp, ignore_errors=True)
