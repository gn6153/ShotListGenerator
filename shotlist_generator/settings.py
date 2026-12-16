"""사용자 설정(로컬 JSON). 대사·시나리오 내용은 저장하지 않는다. 손상되면 기본값으로 시작하고 원본은 .bak으로 보존한다."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path


@dataclass
class Settings:
    video_dir: str = ""        # 마지막으로 연 폴더(파일 선택 대화상자 시작 위치)
    scenario_dir: str = ""
    out_root: str = ""
    start_frame: int = 101
    fps: float = 24.0
    label_color: str = ""      # 빈 문자열 = 자동 검출, 아니면 "#rrggbb"
    window: str = ""           # "WxH+X+Y"


def default_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "ShotListGenerator" / "settings.json"


def load(path: Path | None = None) -> Settings:
    path = path or default_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError):
        try:
            path.replace(path.with_suffix(".bak"))  # 손상 파일 보존
        except OSError:
            pass
        return Settings()
    result = Settings()
    for f in fields(Settings):
        if f.name in data and isinstance(data[f.name], type(getattr(result, f.name))):
            setattr(result, f.name, data[f.name])
        elif f.name == "fps" and isinstance(data.get("fps"), int):
            result.fps = float(data["fps"])
    return result


def save(settings: Settings, path: Path | None = None) -> bool:
    """저장 실패(읽기 전용 등)는 조용히 False. 설정이 없어도 앱은 동작한다."""
    path = path or default_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=1), encoding="utf-8")
        temp.replace(path)
        return True
    except OSError:
        return False
