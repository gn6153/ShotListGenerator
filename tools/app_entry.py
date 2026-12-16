"""PyInstaller 진입점."""
import multiprocessing
import sys

from shotlist_generator.__main__ import run

multiprocessing.freeze_support()  # 분석 프로세스(spawn)가 창을 다시 띄우지 않게 한다
if __name__ == "__main__":
    sys.exit(run())
