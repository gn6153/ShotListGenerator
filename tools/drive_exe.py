"""배포본 exe로 분석→검수→저장을 실제 클릭으로 확인(검증용, 로컬 전용).
python tools/drive_exe.py <exe> <영상> <시나리오|-> <스크린샷 접두사>  — 임시 출력 폴더를 쓰고 끝나면 지운다."""
import ctypes
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import ImageGrab

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


def window():
    h = user32.FindWindowW(None, "ShotList Generator")
    r = RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return h, r


def shot(path):
    h, r = window()
    user32.SetForegroundWindow(h)
    time.sleep(0.5)
    ImageGrab.grab((r.l, r.t, r.r, r.b)).save(path)


def click(dx, dy):
    """창 오른쪽 아래 기준 오프셋(dx, dy는 음수)으로 클릭."""
    h, r = window()
    user32.SetForegroundWindow(h)
    time.sleep(0.3)
    user32.SetCursorPos(r.r + dx, r.b + dy)
    user32.mouse_event(2, 0, 0, 0, 0)
    user32.mouse_event(4, 0, 0, 0, 0)


def wait(cond, seconds, label):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(1)
    print("시간 초과:", label)
    return False


if __name__ == "__main__":
    exe, video, scenario, prefix = sys.argv[1:5]
    out = Path(tempfile.mkdtemp())
    args = [exe, "--video", video, "--out", str(out), "--episode", "EP001"]
    if scenario != "-":
        args += ["--scenario", scenario]
    proc = subprocess.Popen(args)
    ok = False
    try:
        wait(lambda: window()[0] != 0, 60, "창")
        time.sleep(4)
        shot(f"{prefix}_1_input.png")
        click(-90, -38)                       # 분석 시작
        folder = out / "EP001"
        wait(lambda: (folder / "thumbs").exists() and len(list((folder / "thumbs").glob("*.jpg"))) >= 150, 900, "썸네일")
        time.sleep(8)
        shot(f"{prefix}_2_review.png")
        click(-90, -38)                       # 다음: 저장
        time.sleep(2)
        shot(f"{prefix}_3_save_screen.png")
        click(-90, -38)                       # 저장
        ok = wait(lambda: any(folder.glob("*.xlsx")), 120, "XLSX")
        time.sleep(3)
        shot(f"{prefix}_4_saved.png")
        if ok:
            x = next(folder.glob("*.xlsx"))
            print("XLSX:", x.name, x.stat().st_size, "bytes; thumbs:", len(list((folder / "thumbs").glob("*.jpg"))),
                  "manifest:", (folder / "thumbs" / "manifest.csv").exists())
            shutil.copyfile(x, f"{prefix}_result.xlsx")
    finally:
        proc.terminate()
        time.sleep(2)
        shutil.rmtree(out, ignore_errors=True)
    print("OK" if ok else "FAIL")
