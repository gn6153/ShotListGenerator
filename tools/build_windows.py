"""Windows 배포본(풀어서 쓰는 ZIP)을 만든다: python tools/build_windows.py
이식 출처: 같은 작성자의 별도 도구 빌드 스크립트(Tcl/Tk 3.14 우회, --check, ZIP)를 이 프로젝트에 맞게 고쳤다."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
NAME = "ShotListGenerator"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from collect_licenses import collect as collect_licenses  # noqa: E402
from shotlist_generator import __version__  # noqa: E402


def build_environment(work: Path) -> dict:
    """Python 3.14의 Tcl/Tk는 압축 파일이라 풀어서 PyInstaller에 알려 준다."""
    environment = os.environ.copy()
    for prefix, variable, entry in (("tcl", "TCL_LIBRARY", "init.tcl"), ("tk", "TK_LIBRARY", "tk.tcl")):
        archives = sorted((Path(sys.base_prefix) / "tcl").glob(f"lib{prefix}9*.zip"))
        if archives:
            output = work / "tcl-tk"
            with ZipFile(archives[-1]) as archive:
                archive.extractall(output)
            library = output / f"{prefix}_library"
            if not (library / entry).is_file():
                raise RuntimeError(f"Tcl/Tk 압축 파일에 {entry}가 없습니다.")
            environment[variable] = str(library)
    return environment


def check(executable: Path) -> None:
    """방금 만든 실행 파일은 백신 검사 때문에 잠깐 막힐 수 있어 몇 번 다시 시도한다."""
    for attempt in range(1, 4):
        code = subprocess.run([str(executable), "--check"], timeout=180).returncode
        if code == 0:
            return
        print(f"실행 점검 실패 (종료 코드 {code}), {attempt}/3")
        time.sleep(15)
    raise SystemExit("실행 점검에 실패했습니다. 위 '문제:' 줄을 확인하거나, 백신이 dist 폴더의 실행 파일을 막는지 확인하세요.")


def main() -> None:
    model = ROOT / "models" / "small"
    for needed in (model / "model.bin", model / "LICENSE.txt", ROOT / "THIRD_PARTY_NOTICES.txt", ROOT / "설치안내.txt"):
        if not needed.is_file():
            raise SystemExit(f"빌드에 필요한 파일이 없습니다: {needed.relative_to(ROOT)}")
    work, release = ROOT / "build", ROOT / "dist"
    work.mkdir(exist_ok=True)
    icon = ROOT / "shotlist_generator" / "assets" / "app.ico"
    # 모델이 들어가 커지므로 실행할 때마다 푸는 onefile 대신 폴더 방식을 쓴다.
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--noupx", "--noconfirm",
        "--name", NAME, "--paths", str(ROOT), "--workpath", str(work), "--specpath", str(work),
        "--distpath", str(release),
        "--icon", str(icon), "--add-data", f"{icon}{os.pathsep}shotlist_generator/assets",
        # 자동으로 잡히지 않는 것: 음성 감지 자산, 번들 DLL, Windows OCR 연결 모듈, 문서 서식 자료
        "--collect-data", "faster_whisper", "--collect-binaries", "ctranslate2", "--collect-binaries", "onnxruntime",
        "--collect-all", "av", "--collect-all", "winrt", "--collect-data", "docx", "--collect-data", "openpyxl",
        str(ROOT / "tools" / "app_entry.py"),
    ], cwd=ROOT, env=build_environment(work), check=True)
    out = release / NAME
    shutil.copytree(model, out / "models" / model.name, ignore=shutil.ignore_patterns(".cache"))
    shutil.copyfile(ROOT / "THIRD_PARTY_NOTICES.txt", out / "THIRD_PARTY_NOTICES.txt")
    shutil.copyfile(ROOT / "설치안내.txt", out / "설치안내.txt")
    # 라이선스 고지 파일과 전문(licenses/)을 ZIP에 함께 넣는다. 목록(INVENTORY.txt)이 없으면 빌드를 멈춘다.
    inventory = collect_licenses(out)
    if not inventory.is_file():
        raise SystemExit("라이선스 목록을 만들지 못했습니다.")
    check(out / f"{NAME}.exe")
    print(shutil.make_archive(str(release / f"{NAME}-{__version__}"), "zip", release, NAME))


if __name__ == "__main__":
    main()
