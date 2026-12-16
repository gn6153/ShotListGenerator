"""분석 파이프라인: 입력 검사 → (영상 1회 디코딩: 컷 번호 + 자막) ∥ 음성 인식 → 시나리오 정렬 → 썸네일 → XLSX.

- 영상은 한 번만 디코딩한다. 컷 번호 스캐너와 자막 스캐너가 같은 프레임을 받는다.
- 음성 인식은 별도 스레드에서 동시에 돌린다(모델이 없으면 건너뛰고 경고).
- 자막 박스를 못 찾으면 자막 없는 영상으로 보고 음성 인식 결과를 쓴다(경고).
- 취소하면 이번 실행이 만든 폴더만 지운다(기존 폴더는 덮어쓰지 않고 시작 전에 거절).
- 로그·경고에 대사·시나리오 원문을 넣지 않는다.
"""
from __future__ import annotations

import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .cancel import Cancelled

STAGES = ("setup", "video", "speech", "thumbs", "export")


class AnalysisError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 한국어 메시지."""


@dataclass
class Options:
    video: Path
    out_root: Path
    episode: str
    scenario: Path | None = None
    start_frame: int = 101
    expected_fps: float | None = None   # 설정 fps. 영상과 다르면 경고가 아니라 중단한다(자동 변환 없음)
    use_subtitles: bool = True
    use_speech: bool = True
    label_color: tuple[int, int, int] | None = None     # None이면 자동 검출
    subtitle_color: tuple[int, int, int] | None = None  # None이면 자동 검출
    title: str | None = None


@dataclass
class Analysis:
    total_frames: int
    fps: float
    segments: list
    scenario: object | None = None
    utterances: list | None = None        # None이면 음성 인식을 하지 않았다
    subtitles: list | None = None         # texts_for_cuts 결과. None이면 자막 없음/미사용
    warnings: list[str] = field(default_factory=list)
    label_color: tuple | None = None
    subtitle_color: tuple | None = None
    ocr_calls: int = 0


@dataclass
class Session:
    """분석이 끝나 검수 중인 결과. 폴더와 썸네일은 이미 있고 XLSX는 아직 없다."""
    options: Options
    analysis: Analysis
    rows: list
    review: object          # review.ReviewSession
    folder: Path
    xlsx: Path              # 기본 저장 위치
    saved: bool = False


class SaveError(AnalysisError):
    pass


def _probe_fps(video: Path) -> float:
    import av

    try:
        with av.open(str(video)) as c:
            return float(c.streams.video[0].average_rate)
    except Exception as error:  # noqa: BLE001 - 어떤 디코더 오류든 같은 안내
        raise AnalysisError(f"영상을 열 수 없습니다: {video.name} ({type(error).__name__})") from error


class _SpeechWorker(threading.Thread):
    def __init__(self, transcribe, video, progress, should_cancel):
        super().__init__(daemon=True)
        self.transcribe, self.video, self.progress, self.should_cancel = transcribe, video, progress, should_cancel
        self.result = None
        self.error: BaseException | None = None

    def run(self):
        try:
            self.result = self.transcribe(self.video, self.progress, self.should_cancel)
        except BaseException as error:  # noqa: BLE001 - 메인 스레드에서 판단한다
            self.error = error


def default_transcribe(video, progress, should_cancel):
    from . import speech

    return speech.transcribe(speech.load_audio(video), progress, should_cancel)


def analyze(options: Options, reader=None, subtitle_reader=None, transcribe=default_transcribe,
            progress=lambda stage, fraction: None, should_cancel=lambda: False) -> Analysis:
    from . import scenario as scenario_module
    from . import scan as scan_module
    from . import subtitle as subtitle_module
    from .colordetect import ColorNotFound
    from .ocr import OcrUnavailable, Reader
    from .speech import ModelMissing

    video = Path(options.video)
    if not video.is_file():
        raise AnalysisError(f"영상 파일을 찾을 수 없습니다: {video.name}")
    warnings: list[str] = []
    progress("setup", 0.0)

    fps = _probe_fps(video)
    if options.expected_fps is not None and abs(fps - options.expected_fps) > 0.01:
        raise AnalysisError(
            f"영상 fps({fps:g})가 설정 fps({options.expected_fps:g})와 다릅니다. "
            "자동으로 변환하지 않으니 설정을 확인하거나 영상을 맞춰 주세요.")

    scenario = None
    if options.scenario is not None:
        path = Path(options.scenario)
        if not path.is_file():
            raise AnalysisError(f"시나리오 파일을 찾을 수 없습니다: {path.name}")
        try:
            scenario = scenario_module.load(path)
        except Exception as error:  # noqa: BLE001
            raise AnalysisError(f"시나리오를 읽을 수 없습니다: {path.name} ({type(error).__name__})") from error
        warnings += [f"시나리오: {w}" for w in scenario.warnings]

    try:
        reader = reader or Reader()
    except OcrUnavailable as error:
        raise AnalysisError(str(error)) from error
    subtitle_reader = subtitle_reader or reader

    config = scan_module.ScanConfig(text_color=options.label_color)
    try:
        config = scan_module.prepare_config(video, config)
    except ColorNotFound as error:
        raise AnalysisError("컷 번호 글자색을 자동으로 찾지 못했습니다. 설정에서 글자색을 지정해 주세요.") from error

    label_scanner = scan_module.LabelScanner(reader, config)
    scanners = [label_scanner]
    subtitle_scanner = None
    box_color = None
    if options.use_subtitles:
        try:
            box_color = options.subtitle_color or subtitle_module.detect_box_color(subtitle_module.sample_frames(video))
            subtitle_scanner = subtitle_module.SubtitleScanner(subtitle_reader, box_color)
            scanners.append(subtitle_scanner)
        except subtitle_module.SubtitleNotFound:
            warnings.append("자막 박스를 찾지 못해 자막 인식을 건너뛰었습니다(음성 인식 결과를 사용).")

    stop = threading.Event()
    cancelled = lambda: stop.is_set() or should_cancel()  # noqa: E731
    worker = None
    if options.use_speech:
        worker = _SpeechWorker(transcribe, video, lambda f: progress("speech", f), cancelled)
        worker.start()

    try:
        total, fps_decoded = scan_module.decode_pass(
            video, scanners, lambda i, n: progress("video", min(1.0, i / n) if n else 0.0), cancelled)
    except BaseException:
        stop.set()
        if worker:
            worker.join()
        raise
    progress("video", 1.0)

    utterances = None
    if worker:
        worker.join()
        if isinstance(worker.error, Cancelled):
            raise worker.error
        if isinstance(worker.error, ModelMissing):
            warnings.append("음성 인식 모델이 없어 음성 인식을 건너뛰었습니다.")
        elif worker.error is not None:
            warnings.append(f"음성 인식에 실패해 건너뛰었습니다({type(worker.error).__name__}).")
        else:
            utterances = worker.result
            progress("speech", 1.0)

    segments = label_scanner.finish(total)
    if not segments:
        raise AnalysisError("컷을 하나도 찾지 못했습니다. 컷 번호 표기 위치와 글자색을 확인해 주세요.")
    subtitles = None
    if subtitle_scanner is not None:
        subtitles = subtitle_module.texts_for_cuts(subtitle_scanner.finish(), segments)
    return Analysis(total, fps_decoded, segments, scenario, utterances, subtitles, warnings,
                    config.text_color, box_color, label_scanner.calls + (subtitle_scanner.calls if subtitle_scanner else 0))


def prepare(options: Options, reader=None, subtitle_reader=None, transcribe=default_transcribe,
            progress=lambda stage, fraction: None, should_cancel=lambda: False) -> Session:
    """분석 + 썸네일 + 행 생성. 에피소드 폴더와 thumbs/까지 만들고 XLSX는 쓰지 않는다.
    실패·취소하면 이번 실행이 만든 폴더를 지운다."""
    from . import draft, thumbs
    from .review import ReviewSession
    from .shots import rows_from
    from .workspace import InputError, episode_folder

    try:
        target = episode_folder(options.out_root, options.episode)
    except InputError as error:
        raise AnalysisError(str(error)) from error
    if target.folder.exists():  # check_output_target도 거절하지만 직접 호출에도 덮어쓰지 않는다
        raise AnalysisError(f"이미 있는 폴더입니다(덮어쓰지 않음): {target.folder.name}")

    analysis = analyze(options, reader, subtitle_reader, transcribe, progress, should_cancel)
    target.folder.mkdir()
    try:
        records = thumbs.export_thumbnails(
            options.video, analysis.segments, target.thumbs, analysis.fps,
            progress=lambda done, total: progress("thumbs", done / total), should_cancel=should_cancel)
        rows = rows_from(analysis.segments, records, target.thumbs, options.episode, options.start_frame)
        if analysis.scenario is not None:
            draft.fill(rows, analysis.segments, analysis.scenario, analysis.utterances or [], analysis.fps,
                       subtitles=analysis.subtitles)
        else:
            draft.fill_dialogue(rows, analysis.segments, analysis.utterances or [], analysis.fps, analysis.subtitles)
        progress("export", 1.0)
    except BaseException:
        shutil.rmtree(target.folder, ignore_errors=True)  # 이번 실행이 방금 만든 폴더만
        raise
    return Session(options, analysis, rows, ReviewSession(rows, analysis.total_frames), target.folder, target.xlsx)


def save(session: Session, filename: str | None = None, should_cancel=lambda: False) -> Path:
    """검증 → (경계를 옮긴 컷의) 썸네일 갱신 → XLSX 저장. 기존 파일은 덮어쓰지 않는다."""
    from . import thumbs, xlsx_export

    if session.saved:
        raise SaveError("이미 저장한 결과입니다. 다시 저장하려면 새 분석을 시작해 주세요.")
    problems = session.review.check()
    if problems:
        raise SaveError("\n".join(problems))
    path = session.folder / filename if filename else session.xlsx
    if path.parent != session.folder or path.suffix.lower() != ".xlsx":
        raise SaveError("저장 파일은 결과 폴더 안의 .xlsx 이름이어야 합니다.")
    if path.exists():
        raise SaveError(f"같은 이름의 파일이 이미 있습니다(덮어쓰지 않음): {path.name}")
    dirty = session.review.thumbnail_dirty()
    if dirty:
        thumbs.rewrite_thumbnails(session.options.video, session.folder / "thumbs", session.rows, dirty,
                                  session.analysis.fps, should_cancel=should_cancel)
    thumbs.write_manifest(session.folder / "thumbs", session.rows)
    out = xlsx_export.export(session.rows, session.options.title or session.options.episode, path)
    session.saved = True
    return out


def discard(session: Session) -> None:
    """저장하지 않은 세션의 결과 폴더를 지운다(이번 분석이 만든 폴더). 저장한 뒤에는 지우지 않는다."""
    if session.saved:
        raise SaveError("저장한 결과 폴더는 지우지 않습니다.")
    shutil.rmtree(session.folder, ignore_errors=True)


@dataclass
class Result:
    analysis: Analysis
    rows: list
    xlsx: Path
    folder: Path


def run(options: Options, reader=None, subtitle_reader=None, transcribe=default_transcribe,
        progress=lambda stage, fraction: None, should_cancel=lambda: False) -> Result:
    """분석 + 썸네일 + XLSX를 한 번에(검수 없이). 시험·도구용. 저장 실패 시 폴더를 지운다."""
    session = prepare(options, reader, subtitle_reader, transcribe, progress, should_cancel)
    try:
        progress("export", 0.0)
        out = save(session, should_cancel=should_cancel)
        progress("export", 1.0)
    except BaseException:
        discard(session)
        raise
    return Result(session.analysis, session.rows, out, session.folder)
