"""실행: python -m shotlist_generator  ·  배포본 점검: ShotListGenerator.exe --check"""
import sys


def _spawn_works() -> bool:
    """분석은 별도 프로세스(spawn)에서 돌므로, 배포본에서도 프로세스를 띄워 값을 받을 수 있는지 본다."""
    import multiprocessing

    from .selfcheck import echo
    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=echo, args=(queue,))
    proc.start()
    try:
        return queue.get(timeout=60) == "ok"
    except Exception:  # noqa: BLE001
        return False
    finally:
        proc.join(10)


def check() -> int:
    """창 없이 필요한 구성(라이브러리, OCR, 음성 모델, 아이콘, Tk)을 점검한다. 영상·대사 내용은 다루지 않는다."""
    problems = []
    for name in ("av", "numpy", "PIL", "openpyxl", "docx", "faster_whisper", "ctranslate2", "tkinter"):
        try:
            __import__(name)
        except Exception as error:  # noqa: BLE001
            problems.append(f"라이브러리 {name}: {type(error).__name__}")
    from . import inputmodel
    from .ui import theme
    env = inputmodel.environment()
    if not env.ocr:
        problems.append("Windows 한국어 OCR을 쓸 수 없습니다")
    if not env.speech_model:
        problems.append("음성 인식 모델이 없습니다(models/small)")
    if not theme.asset("app.ico").is_file():
        problems.append("앱 아이콘이 없습니다")
    try:
        import tkinter
        root = tkinter.Tk()
        root.destroy()
    except Exception as error:  # noqa: BLE001
        problems.append(f"Tk 창을 열 수 없습니다: {type(error).__name__}")
    if not _spawn_works():
        problems.append("분석용 별도 프로세스를 띄울 수 없습니다")
    for p in problems:
        print("문제:", p)
    print("점검 통과" if not problems else "점검 실패")
    return 1 if problems else 0


def run(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--check" in argv:
        return check()
    import argparse
    parser = argparse.ArgumentParser(prog="ShotListGenerator")
    for name in ("video", "scenario", "out", "episode"):  # 입력 칸을 미리 채워 연다(선택). 파일은 열기만 한다.
        parser.add_argument(f"--{name}")
    args, _ = parser.parse_known_args(argv)
    from .ui.app import App
    app = App()
    screen = app.screens["input"]
    for key, var in (("video", screen.video), ("scenario", screen.scenario), ("out", screen.out_root), ("episode", screen.episode)):
        if getattr(args, key):
            var.set(getattr(args, key))
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(run())
