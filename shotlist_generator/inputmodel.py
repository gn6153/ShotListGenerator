"""입력 화면의 판정 로직(화면과 무관). 시작 가능 여부와 안내 문구를 한곳에서 정한다."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv")


@dataclass(frozen=True)
class VideoInfo:
    fps: float
    frames: int
    seconds: float
    has_audio: bool

    def describe(self) -> str:
        m, s = divmod(int(round(self.seconds)), 60)
        return f"{self.fps:g}fps · {self.frames:,}프레임 · {m}:{s:02d}"


@dataclass(frozen=True)
class Environment:
    ocr: bool
    speech_model: bool


@dataclass
class InputState:
    can_start: bool = False
    errors: list[str] = field(default_factory=list)      # 시작을 막는 문제(빨강/호박 배너)
    warnings: list[str] = field(default_factory=list)    # 계속할 수 있는 주의
    ok_line: str = ""                                    # 모두 괜찮을 때의 확인 문구
    video: VideoInfo | None = None
    hint: str = ""                                       # "영상에서 읽은 값: …"
    episode_error: str = ""                              # 에피소드 칸 아래 한 줄
    missing: list[str] = field(default_factory=list)     # 아직 고르지 않은 필수 항목 이름


def probe_video(path) -> VideoInfo | None:
    import av

    try:
        with av.open(str(path)) as c:
            v = c.streams.video[0]
            fps = float(v.average_rate)
            frames = int(v.frames or 0)
            seconds = float(c.duration) / 1e6 if c.duration else (frames / fps if fps else 0.0)
            if not frames:
                frames = int(round(seconds * fps))
            return VideoInfo(fps, frames, seconds, len(c.streams.audio) > 0)
    except Exception:  # noqa: BLE001 - 열 수 없는 파일은 모두 같은 안내
        return None


def environment() -> Environment:
    from . import speech
    from .ocr import OcrUnavailable, Reader

    try:
        Reader()
        ocr = True
    except (OcrUnavailable, Exception):  # noqa: BLE001 - winrt 미설치 등도 '사용 불가'
        ocr = False
    try:
        speech.model_folder()
        model = True
    except speech.ModelMissing:
        model = False
    return Environment(ocr, model)


def parse_color(text: str):
    """"#rrggbb" 또는 "r,g,b" → (r,g,b). 빈 문자열은 None(자동). 잘못된 값은 ValueError."""
    t = text.strip()
    if not t or t in ("자동", "자동 검출"):
        return None
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", t)
    if m:
        h = m.group(1)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    parts = [p.strip() for p in t.split(",")]
    if len(parts) == 3 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        return tuple(int(p) for p in parts)
    raise ValueError("글자색은 #rrggbb 또는 r,g,b로 입력해 주세요.")


def evaluate(video: str, scenario: str, out_root: str, episode: str, start_frame: str, fps: str,
             color: str, env: Environment, info: VideoInfo | None = None) -> InputState:
    from .workspace import check_episode

    st = InputState()
    vpath = Path(video) if video.strip() else None
    if vpath is None:
        st.missing.append("편집 영상")
    elif not vpath.is_file():
        st.errors.append(f"영상 파일을 찾을 수 없습니다: {vpath.name}")
    elif vpath.suffix.lower() not in VIDEO_SUFFIXES:
        st.errors.append("영상은 mp4, mov, mkv 파일을 선택해 주세요.")
    else:
        st.video = info if info is not None else probe_video(vpath)
        if st.video is None:
            st.errors.append(f"영상을 열 수 없습니다: {vpath.name}")
        else:
            st.hint = "영상에서 읽은 값: " + st.video.describe()

    if scenario.strip():
        spath = Path(scenario)
        if not spath.is_file():
            st.errors.append(f"시나리오 파일을 찾을 수 없습니다: {spath.name}")
        elif spath.suffix.lower() != ".docx":
            st.errors.append("시나리오는 .docx 파일을 선택해 주세요.")

    if not out_root.strip():
        st.missing.append("출력 폴더")
    if not episode.strip():
        st.missing.append("에피소드")
    else:
        problems = check_episode(episode)
        if problems:
            st.episode_error = problems[0].message.split("\n")[0]

    try:
        sf = int(start_frame)
        if sf < 0:
            raise ValueError
    except ValueError:
        st.errors.append("시작 프레임은 0 이상의 정수로 입력해 주세요.")
    try:
        fps_value = float(fps)
        if not 1 <= fps_value <= 240:
            raise ValueError
    except ValueError:
        fps_value = None
        st.errors.append("fps는 숫자로 입력해 주세요(예: 24).")
    try:
        parse_color(color)
    except ValueError as error:
        st.errors.append(str(error))

    if st.video and fps_value is not None and abs(st.video.fps - fps_value) > 0.01:
        st.errors.append(f"영상 fps({st.video.fps:g})가 설정({fps_value:g})과 달라 분석할 수 없습니다. 설정을 확인해 주세요.")
    if not env.ocr:
        st.errors.append("Windows 한국어 OCR을 사용할 수 없어 컷 번호를 읽을 수 없습니다. 한국어 언어 팩을 설치해 주세요.")
    if not env.speech_model:
        st.warnings.append("음성 인식 모델이 없어 음성 인식은 건너뜁니다(자막과 시나리오만 사용).")
    if st.video and not st.video.has_audio and env.speech_model:
        st.warnings.append("영상에 음성 트랙이 없어 음성 인식 결과가 비어 있을 수 있습니다.")

    st.can_start = not (st.missing or st.errors or st.episode_error)
    if st.can_start and not st.warnings:
        parts = [f"{st.video.fps:g}fps", "음성 있음" if st.video.has_audio else "음성 없음", "한국어 OCR 사용 가능",
                 "음성 인식 모델 있음" if env.speech_model else ""]
        st.ok_line = "입력 확인 완료: " + " · ".join(p for p in parts if p)
    return st
