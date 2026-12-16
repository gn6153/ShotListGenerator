"""UI 스크린샷(검증용): python tools/shot_ui.py <out.png> [--demo]  — 창을 띄워 화면 영역을 캡처하고 닫는다."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import ImageGrab  # noqa: E402

from shotlist_generator.ui.app import App  # noqa: E402

if __name__ == "__main__":
    out = sys.argv[1]
    app = App(Path(tempfile.mkdtemp()) / "settings.json")
    app.geometry("1400x820+40+20")
    if "--demo" in sys.argv:
        s = app.screens["input"]
        s.video.set(sys.argv[sys.argv.index("--demo") + 1]) if len(sys.argv) > sys.argv.index("--demo") + 1 else None
        s.episode.set("EP001")
        s.out_root.set(str(Path(tempfile.gettempdir())))
    app.attributes("-topmost", True)  # 다른 창에 가려지지 않게 캡처하는 동안만
    app.update()
    for _ in range(8):
        app.update()
        app.after(100)
    x, y, w, h = app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height()
    app.lift()
    app.update()
    ImageGrab.grab((x - 8, y - 40, x + w + 8, y + h + 8)).save(out)
    app.destroy()
