"""음성 인식(대사 후보·시나리오 정렬용). 로컬에 받아 둔 모델만 쓰고 네트워크에 접속하지 않는다.

SubtitleTool의 draft/speech.py를 참고해 이식했다(원본은 수정하지 않음).
모델: Systran/faster-whisper-small (MIT, models/small/LICENSE.txt 참고).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .cancel import Cancelled  # noqa: F401  (공용 취소 예외를 다시 내보냄)

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

MODEL = "small"
# 음성이 없거나 음악만 있을 때 Whisper가 지어내는 문구
_HALLUCINATIONS = re.compile(r"시청해\s*주셔서|구독|좋아요와|다음 영상에서|MBC 뉴스|한글자막")




class ModelMissing(RuntimeError):
    pass


@dataclass
class Utterance:
    start: float  # 초
    end: float
    text: str
    probability: float = 1.0


def model_folder() -> Path:
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    folder = base / "models" / MODEL
    if not (folder / "model.bin").is_file():
        raise ModelMissing(f"음성 인식 모델이 없습니다: {folder}")
    return folder


def clean(text: str) -> str:
    """울음소리 등에 섞이는 다른 언어 문자와 끝없는 반복을 정리한다."""
    text = re.sub(r"[^\x20-\x7e가-힣ㄱ-ㅣ…‘’“”]", "", text)
    return " ".join(re.sub(r"(.)\1{5,}", r"\1\1\1", text).split())


def utterances(words: list[tuple], gap: float = 0.5, limit: int = 45) -> list[Utterance]:
    """(시작, 끝, 낱말, 확률) 목록을 발화 단위로 묶는다."""
    groups: list[list[tuple]] = []
    for word in words:
        previous = groups[-1][-1] if groups else None
        if previous is not None:
            pause = word[0] - previous[1]
            sentence_end = re.search(r"(?<!\.)[.!?]$|[…~]$", previous[2].strip())
            length = sum(len(w[2]) for w in groups[-1])
            if pause <= gap and not (sentence_end and pause > 0.02) and length < limit:
                groups[-1].append(word)
                continue
        groups.append([word])
    result: list[Utterance] = []
    for group in groups:
        text = clean("".join(w[2] for w in group))
        if not text:
            continue
        new = Utterance(group[0][0], group[-1][1], text, sum(w[3] for w in group) / len(group))
        last = result[-1] if result else None
        # 연달아 외치는 같은 말은 한 행으로 둔다
        if last and last.text.split()[-1] == new.text and new.start - last.end <= 1.0 and len(last.text) < limit:
            last.text, last.end = f"{last.text} {new.text}", new.end
        else:
            result.append(new)
    return result


def load_audio(video):
    from faster_whisper.audio import decode_audio

    return decode_audio(str(video), sampling_rate=16000)


def transcribe_words(audio, progress=lambda fraction: None, should_cancel=lambda: False) -> list[tuple]:
    """(시작, 끝, 낱말, 확률) 목록. 취소하면 지금까지의 결과 없이 Cancelled를 낸다."""
    import ctranslate2
    from faster_whisper import WhisperModel

    ctranslate2.set_random_seed(0)  # 재시도가 실행할 때마다 달라지지 않게 한다
    threads = max(2, min(8, (os.cpu_count() or 4) // 2))
    model = WhisperModel(str(model_folder()), device="cpu", compute_type="int8", cpu_threads=threads,
                         local_files_only=True)
    segments, info = model.transcribe(audio, language="ko", word_timestamps=True, vad_filter=False,
                                      condition_on_previous_text=False, beam_size=5)
    words: list[tuple] = []
    for segment in segments:
        if should_cancel():
            raise Cancelled()
        progress(min(1.0, segment.end / info.duration))
        if (segment.no_speech_prob > 0.6 and segment.avg_logprob < -1) or _HALLUCINATIONS.search(segment.text):
            continue
        words.extend((w.start, w.end, w.word, w.probability) for w in (segment.words or []))
    return words




def transcribe(audio, progress=lambda fraction: None, should_cancel=lambda: False) -> list[Utterance]:
    return utterances(transcribe_words(audio, progress, should_cancel))


def frame_of(seconds: float, fps: float) -> int:
    """초 → 프레임 번호(0부터, 프레임 시작 시각 기준 내림)."""
    return int(seconds * fps + 1e-6)


MIN_PROBABILITY = 0.5  # 실험: 이보다 낮은 발화는 대부분 기합·환청(샘플 median 0.70)


def is_reliable(u: Utterance, min_probability: float = MIN_PROBABILITY) -> bool:
    """O열에 넣어도 되는 발화인가. 애매하면 False(빈칸 + 검수 표시)."""
    hangul = len(re.findall(r"[가-힣]", u.text))
    latin = len(re.findall(r"[A-Za-z]", u.text))
    return u.probability >= min_probability and hangul >= 2 and latin <= hangul


@dataclass
class CutSpeech:
    text: str = ""  # 신뢰할 수 있는 발화만 이어 붙인 것 (O열 후보)
    doubtful: list[str] = field(default_factory=list)  # 애매해서 O열에 넣지 않은 발화
    heard: list[str] = field(default_factory=list)  # O열에 쓴 발화를 나눠 둔 것(시나리오 대사 대조용)

    @property
    def review_note(self) -> str:
        return "음성 인식 애매(O열 비움): " + " / ".join(self.doubtful) if self.doubtful else ""


def assign_to_cuts(utts: list[Utterance], segments, fps: float,
                   min_probability: float = MIN_PROBABILITY) -> list[CutSpeech]:
    """발화를 시작 프레임이 속한 컷에 배정한다([start,end) 반열림). 컷 밖 발화는 버린다."""
    from bisect import bisect_right

    starts = [s.start for s in segments]
    result = [CutSpeech() for _ in segments]
    for u in utts:
        i = bisect_right(starts, frame_of(u.start, fps)) - 1
        if i < 0 or frame_of(u.start, fps) >= segments[i].end:
            continue
        cut = result[i]
        if is_reliable(u, min_probability):
            cut.text = f"{cut.text} {u.text}".strip()
            cut.heard.append(u.text)
        else:
            cut.doubtful.append(u.text)
    return result
