"""출력 폴더 구조: <출력 루트>/<에피소드>/ 아래에 샷리스트 XLSX와 thumbs/ 를 둔다.

입력(출력 폴더, 에피소드 이름)에 문제가 있으면 사용자에게 보여 줄 한국어 문구 목록을 돌려준다(화면은 이것을 모달/경고로 표시).
구글 시트 이전 스크립트도 이 구조를 기준으로 썸네일 폴더(thumbs/ + manifest.csv)를 찾는다.
"""
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAX_EPISODE = 40
MAX_ROOT_PATH = 180          # 안쪽에 만들 파일 경로까지 Windows 경로 한도(260)를 넘지 않도록 여유를 둔다
_ALLOWED = re.compile(r"[A-Za-z0-9가-힣_\-]")
_RESERVED = {"CON", "PRN", "AUX", "NUL", *{f"COM{i}" for i in range(1, 10)}, *{f"LPT{i}" for i in range(1, 10)}}


@dataclass(frozen=True)
class Problem:
    field: str      # "output_folder" | "episode"
    message: str    # 사용자에게 그대로 보여 줄 문구


class InputError(ValueError):
    def __init__(self, problems: list[Problem]):
        self.problems = problems
        super().__init__("\n".join(p.message for p in problems))


@dataclass(frozen=True)
class EpisodeFolder:
    root: Path
    episode: str

    @property
    def folder(self) -> Path:
        return self.root / self.episode

    @property
    def xlsx(self) -> Path:
        return self.folder / f"{self.episode}_샷리스트.xlsx"

    @property
    def thumbs(self) -> Path:
        return self.folder / "thumbs"


def _writable(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def check_episode(name: str) -> list[Problem]:
    text = name.strip()
    if not text:
        return [Problem("episode", "에피소드 이름을 입력해 주세요. (예: EP001)")]
    problems = []
    bad = sorted({c for c in text if not _ALLOWED.fullmatch(c)})
    if bad:
        shown = " ".join("(공백)" if c == " " else c for c in bad)
        problems.append(Problem("episode", f"에피소드 이름에 쓸 수 없는 문자가 있습니다: {shown}\n글자, 숫자, 밑줄(_), 하이픈(-)만 사용할 수 있어요."))
    if len(text) > MAX_EPISODE:
        problems.append(Problem("episode", f"에피소드 이름이 너무 깁니다({len(text)}자). {MAX_EPISODE}자 이하로 줄여 주세요."))
    if text.upper() in _RESERVED:
        problems.append(Problem("episode", f"'{text}'는 Windows가 예약한 이름이라 폴더 이름으로 쓸 수 없습니다."))
    return problems


def check_output_target(root, episode: str) -> list[Problem]:
    """출력 폴더와 에피소드 이름을 검사해 문제 목록을 돌려준다(없으면 빈 목록). 아무것도 만들지 않는다."""
    problems: list[Problem] = []
    raw = str(root).strip() if root is not None else ""
    base = Path(raw) if raw else None
    if base is None:
        problems.append(Problem("output_folder", "출력 폴더를 지정해 주세요."))
    elif not base.exists():
        problems.append(Problem("output_folder", f"출력 폴더를 찾을 수 없습니다:\n{base}\n폴더를 먼저 만들거나 다른 폴더를 선택해 주세요."))
    elif not base.is_dir():
        problems.append(Problem("output_folder", f"출력 위치가 폴더가 아닙니다:\n{base}"))
    elif not _writable(base):
        problems.append(Problem("output_folder", f"이 폴더에 파일을 저장할 수 없습니다(권한 또는 읽기 전용):\n{base}\n다른 폴더를 선택해 주세요."))
    elif len(str(base.resolve())) > MAX_ROOT_PATH:
        problems.append(Problem("output_folder", f"출력 폴더 경로가 너무 깁니다({len(str(base.resolve()))}자). Windows 경로 한도 때문에 더 짧은 위치를 골라 주세요."))
    problems += check_episode(episode)
    if not problems and (base / episode.strip()).exists():
        problems.append(Problem("episode", f"'{episode.strip()}' 폴더가 이미 있습니다. 기존 결과를 덮어쓰지 않으니 다른 이름을 쓰거나 기존 폴더를 옮겨 주세요."))
    return problems


def episode_folder(root, episode: str) -> EpisodeFolder:
    """검사를 통과하면 경로를 정한다. 문제가 있으면 InputError(problems)."""
    problems = check_output_target(root, episode)
    if problems:
        raise InputError(problems)
    return EpisodeFolder(Path(root).resolve(), episode.strip())
