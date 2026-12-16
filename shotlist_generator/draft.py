"""분석 결과(시나리오·음성·컷↔씬 정렬)를 샷 행에 채운다. 모두 **후보**이며 사람이 검수한다.

- time/bg: 정해진 씬의 제목 값 그대로(변환 없음). 씬이 불확실해도 후보 씬들의 값이 같으면 채운다.
- chr: 그 컷에서 인식된 발화가 시나리오의 어느 대사와 맞는지로 화자를 찾는다. 씬 전체 인물을 복제하지 않는다.
  V.O/E 등 화면 밖 표시가 붙은 화자는 chr에 넣지 않고 비고에만 적는다. 로스터 밖 화자도 비고에만 적는다.
- prp: 규칙으로 뽑을 근거가 없어 비워 둔다.
- O열(대사): 신뢰할 수 있는 음성 인식 결과만. 애매한 것은 비고에 적고 비운다.
"""
from __future__ import annotations

import re

from . import align as _align
from .scenario import Scenario, Scene
from .shots import ShotRow
from .speech import Utterance, assign_to_cuts

LINE_COVERAGE = 0.6  # 시나리오 대사의 낱말쌍 중 발화에 들어 있는 비율
UTT_COVERAGE = 0.7   # 발화의 낱말쌍 중 대사에 들어 있는 비율
MIN_LINE_GRAMS = 3


def matching_lines(scene: Scene, text: str):
    """발화와 맞는 시나리오 대사 줄들(합쳐진 발화는 여러 줄)."""
    u = _align._grams(text)
    if not u:
        return []
    found = []
    for line in scene.lines:
        if line.kind != "dialogue":
            continue
        g = _align._grams(line.text)
        if len(g) < MIN_LINE_GRAMS:
            continue
        common = len(u & g)
        if common / len(g) >= LINE_COVERAGE or common / len(u) >= UTT_COVERAGE:
            found.append(line)
    return found


def _same(values: list[str]) -> str:
    vs = {v for v in values if v}
    return vs.pop() if len(vs) == 1 and all(values) else ""


_LABEL = re.compile(r"^[^:：]{1,14}[:：]\s*")


def _strip_label(text: str) -> str:
    """`이름 : 대사` 자막에서 이름 부분을 뗀 대사."""
    return _LABEL.sub("", text, count=1)


_OFF = re.compile(r"^\s*(?:off|OFF|Off)\b")
_VO = re.compile(r"^\s*\(\s*(?:V\.?\s?O|Ⅵ\s?0|VO)\s*\.?\s*\)", re.IGNORECASE)


def speaker_label(text: str, roster: list[str]):
    """자막 맨 앞 `이름 [off|(V.O)] :` 이름표에서 (이름, 태그). 로스터 이름으로 시작하지 않으면 None.
    콜론은 OCR이 `.`·`•`로 읽거나 빠뜨리기도 해서 요구하지 않는다."""
    t = text.strip()
    for name in sorted(roster, key=len, reverse=True):
        if not t.startswith(name):
            continue
        rest = t[len(name):]
        if rest and not re.match(r"[\s:：.•·,(（]", rest):
            continue  # 이름이 더 긴 낱말의 일부(예: 은하수)
        tag = "off" if _OFF.match(rest.lstrip(" ,")) else ("V.O" if _VO.match(rest) else "")
        return name, tag
    return None


def fill(rows: list[ShotRow], segments, scenario: Scenario, utts: list[Utterance], fps: float,
         min_probability: float | None = None, subtitles=None) -> list[_align.CutScene]:
    """rows를 제자리에서 채우고 컷별 정렬 결과를 돌려준다.

    subtitles: subtitle.texts_for_cuts() 결과(컷마다 하나). 있으면 O열은 자막 > 음성 인식 > 빈칸.
    """
    from .speech import MIN_PROBABILITY

    mp = MIN_PROBABILITY if min_probability is None else min_probability
    # 자막은 음성 인식보다 정확해 씬 정렬의 앵커로도 쓴다(컷 시작 시각의 가상 발화)
    pseudo = []
    if subtitles is not None:
        for seg, sub in zip(segments, subtitles):
            for t in sub.texts:
                pseudo.append(Utterance(seg.start / fps, seg.end / fps, _strip_label(t), 1.0))
    cuts, _ = _align.align(scenario, list(utts) + pseudo, segments, fps, mp)
    speech = assign_to_cuts(utts, segments, fps, mp)
    subs = subtitles if subtitles is not None else [None] * len(rows)
    for row, seg, cut, sp, sub in zip(rows, segments, cuts, speech, subs):
        flags = list(seg.flags)
        scenes = [scenario.scene(n) for n in (cut.candidates or ())]
        scenes = [s for s in scenes if s]
        label = seg.label
        if getattr(label, "kind", "") == "annotated":
            # 번호에 붙은 주석(예: 회상)은 서사 구분이므로 씬 값으로 덮지 않고 사람이 정한다
            flags.append(f"컷 번호 주석 '{label.note}': time/bg 비움" if label.note else "컷 번호 주석: time/bg 비움")
        elif cut.scene is not None:
            scene = scenario.scene(cut.scene)
            row.time, row.bg = scene.time, scene.place
            if scene.notes:
                flags.append("씬 주석: " + ", ".join(scene.notes))
        elif scenes:
            row.time = _same([s.time for s in scenes])
            row.bg = _same([s.place for s in scenes])
        flags += cut.flags
        if cut.scene is None and cut.candidates:
            flags.append("씬 후보 " + "/".join(f"S#{n}" for n in cut.candidates))

        heard = list(sp.heard)
        labels = []
        if sub is not None and sub.texts:
            row.dialogue = "\n".join(sub.texts)  # 번인 자막이 1순위
            heard = [_strip_label(t) for t in sub.texts]
            labels = [speaker_label(t, scenario.roster) for t in sub.texts]
        else:
            row.dialogue = sp.text
            if sp.doubtful:
                flags.append(sp.review_note)
            if sub is not None and sub.unread:
                flags.append("자막 있음(읽지 못함)")

        if cut.scene is not None:
            chars, offscreen, unlisted = _speakers(scenario, scenario.scene(cut.scene), heard, labels)
            row.chr = chars
            if chars:
                flags.append("어셋 미확인")
            if offscreen:
                flags.append("화면 밖 화자 후보: " + ", ".join(offscreen))
            if unlisted:
                flags.append("로스터 외 화자: " + ", ".join(unlisted))
        row.reasons = list(dict.fromkeys(flags))
    return cuts


def _speakers(scenario: Scenario, scene: Scene, heard: list[str], labels=()):
    chars: list[str] = []
    offscreen: list[str] = []
    unlisted: list[str] = []
    labeled: set[str] = set()
    for lab in labels:  # 자막 이름표가 가장 직접적인 화자 근거(영상의 표기가 시나리오 태그보다 우선)
        if lab is None:
            continue
        name, tag = lab
        labeled.add(name)
        (offscreen if tag else chars).append(f"{name}({tag})" if tag else name)
    for text in heard:
        for line in matching_lines(scene, text):
            who = line.speaker
            if who in labeled:
                continue
            if who not in scenario.roster:
                unlisted.append(f"{who}({line.tag})" if line.tag else who)
            elif line.tag:
                offscreen.append(f"{who}({line.tag})")
            else:
                chars.append(who)
    uniq = lambda xs: list(dict.fromkeys(xs))
    chars, offscreen, unlisted = uniq(chars), uniq(offscreen), uniq(unlisted)
    # 화면에 있다고 본 인물이 같은 컷에서 V.O로도 나오면 중복 표기하지 않는다
    offscreen = [o for o in offscreen if re.sub(r"\(.*\)", "", o) not in chars]
    return chars, offscreen, unlisted


def fill_dialogue(rows: list[ShotRow], segments, utts: list[Utterance], fps: float, subtitles=None,
                  min_probability: float | None = None) -> None:
    """시나리오 없이 O열만 채운다: 자막 > 음성 인식 > 빈칸. 비고에는 기존 검수 사유를 유지한다."""
    from .speech import MIN_PROBABILITY

    mp = MIN_PROBABILITY if min_probability is None else min_probability
    speech = assign_to_cuts(utts, segments, fps, mp)
    subs = subtitles if subtitles is not None else [None] * len(rows)
    for row, seg, sp, sub in zip(rows, segments, speech, subs):
        flags = list(seg.flags)
        if sub is not None and sub.texts:
            row.dialogue = "\n".join(sub.texts)
        else:
            row.dialogue = sp.text
            if sp.doubtful:
                flags.append(sp.review_note)
            if sub is not None and sub.unread:
                flags.append("자막 있음(읽지 못함)")
        row.reasons = list(dict.fromkeys(flags))
