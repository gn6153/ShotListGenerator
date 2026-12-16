"""시나리오(DOCX) 파서: 씬 제목/장소/시간대, 지문, 대사, 등장 캐릭터 후보.

규칙 기반이며 외부 모델을 쓰지 않는다. 결과는 어디까지나 **후보**이다.
- 시간대(time)와 장소(bg)는 씬 제목 값을 그대로 보존한다(변환하지 않는다).
- 화자는 화면에 등장하는 캐릭터와 같지 않다(V.O/E 등 태그를 보존한다).
- 모든 줄은 원문 문단 번호(`index`)를 가진다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

ROSTER_TITLE = "등장 캐릭터"

_HEADING = re.compile(r"^\s*S\s*#\s*(\d+)\s*[.．]?\s*(.*?)\s*$")
_GROUP = re.compile(r"\(([^()]*)\)")
_SETTING = re.compile(r"^\s*(실외|실내)\s*/\s*([^\s–—~:\-]+)\s*(?:[–—~:\-]+\s*(.*))?$")
_MARKER = re.compile(r"^\s*소제목\s*[:：]")
_SPEAKER = re.compile(
    r"^([가-힣A-Za-z0-9][가-힣A-Za-z0-9 ]{0,11}?)\s*"
    r"(?:\(\s*(V\.?\s?O|O\.?\s?S|OFF|E|N|NA)\s*\.?\s*\))?$",
    re.IGNORECASE,
)
_FLASH = re.compile(r"^\s*\(\s*(FLASH|플래시)\s*\)", re.IGNORECASE)


@dataclass(frozen=True)
class Line:
    index: int  # 원문 문단 번호
    kind: str  # action | speaker | dialogue | marker | flash
    text: str
    speaker: str = ""  # dialogue 줄의 화자(태그 제거)
    tag: str = ""  # V.O / E / N ... (정규화, 없으면 "")


@dataclass
class Scene:
    number: int
    heading: str  # 원문 제목 줄
    index: int  # 제목 문단 번호
    place: str = ""
    setting: str = ""  # 실외 / 실내 / ""
    time: str = ""  # 시나리오 표기 그대로 (새벽, 낮 ...)
    notes: list[str] = field(default_factory=list)  # 그 밖의 괄호 주석
    lines: list[Line] = field(default_factory=list)

    @property
    def speakers(self) -> list[str]:
        return _unique(l.speaker for l in self.lines if l.kind == "dialogue")

    @property
    def has_time(self) -> bool:
        return bool(self.time)

    def unlisted_speakers(self, roster: list[str]) -> list[str]:
        """로스터에 없는 화자(변형 이름·기계음 등). 캐릭터 후보로 확정하지 않고 검수에 넘긴다."""
        return [n for n in self.speakers if n not in roster]

    def review_notes(self, roster: list[str]) -> list[str]:
        """사람이 볼 검수 문구. 컷에 이 씬을 매핑하면 비고(P열)에 덧붙인다."""
        notes = []
        extra = self.unlisted_speakers(roster)
        if extra:
            notes.append("로스터 외 화자: " + ", ".join(extra))
        return notes

    def characters(self, roster: list[str]) -> list["CharacterHit"]:
        """씬 안에서 로스터 이름이 쓰인 곳. 화면 등장 여부는 판단하지 않는다."""
        found: dict[str, set[str]] = {}
        for l in self.lines:
            if l.kind == "dialogue":
                for n in mentions(l.speaker, roster):
                    found.setdefault(n, set()).add("speaker")
            elif l.kind in ("action", "flash"):
                for n in mentions(l.text, roster):
                    found.setdefault(n, set()).add("action")
        return [CharacterHit(n, tuple(sorted(s))) for n, s in found.items()]


@dataclass(frozen=True)
class CharacterHit:
    name: str
    sources: tuple[str, ...]  # speaker / action


@dataclass
class Scenario:
    roster: list[str]
    scenes: list[Scene]
    warnings: list[str] = field(default_factory=list)

    def scene(self, number: int) -> Scene | None:
        return next((s for s in self.scenes if s.number == number), None)


def _unique(items) -> list[str]:
    seen: dict[str, None] = {}
    for x in items:
        if x:
            seen.setdefault(x, None)
    return list(seen)


def mentions(text: str, names: list[str]) -> list[str]:
    """text 안에 나타난 이름을 처음 등장한 순서로(중복 없이). 긴 이름 우선."""
    if not names:
        return []
    pattern = "|".join(re.escape(n) for n in sorted(set(names), key=len, reverse=True))
    return _unique(m.group(0) for m in re.finditer(pattern, text))


def _clean(text: str) -> str:
    return text.replace("\t", " ").strip()


def _normalize_tag(tag: str | None) -> str:
    if not tag:
        return ""
    t = re.sub(r"[\s.]", "", tag).upper()
    return {"VO": "V.O", "OS": "O.S"}.get(t, t)


def parse_heading(text: str) -> Scene | None:
    m = _HEADING.match(text)
    if not m:
        return None
    number, rest = int(m.group(1)), m.group(2)
    scene = Scene(number=number, heading=_clean(text), index=-1)
    first = rest.find("(")
    scene.place = (rest if first < 0 else rest[:first]).strip()
    for g in _GROUP.finditer(rest):
        body = g.group(1).strip()
        sm = _SETTING.match(body)
        if sm and not scene.setting:
            scene.setting, scene.time = sm.group(1), sm.group(2).strip()
            if sm.group(3):
                scene.notes.append(sm.group(3).strip())
        elif body:
            scene.notes.append(body)
    return scene


def _read_roster(texts: list[str]) -> tuple[list[str], int]:
    """'등장 캐릭터' 제목 아래 첫 빈 줄까지. (이름들, 다음 문단 번호)"""
    for i, t in enumerate(texts):
        if _clean(t) == ROSTER_TITLE:
            names: list[str] = []
            j = i + 1
            while j < len(texts) and _clean(texts[j]):
                if _HEADING.match(texts[j]):
                    break
                names += [n.strip() for n in re.split(r"[,，、/]", texts[j]) if n.strip()]
                j += 1
            return _unique(names), j
    return [], 0


def parse(paragraphs: list[str]) -> Scenario:
    roster, start = _read_roster(paragraphs)
    scenario = Scenario(roster=roster, scenes=[])
    current: Scene | None = None
    pending: str | None = None  # 화자 줄 다음 대사를 기다리는 중
    pending_tag = ""

    n = len(paragraphs)
    for i in range(start, n):
        raw = paragraphs[i]
        text = _clean(raw)
        if not text:
            continue
        head = parse_heading(raw)
        if head:
            head.index = i
            current, pending = head, None
            scenario.scenes.append(head)
            continue
        if current is None:
            continue
        if pending is not None:
            current.lines.append(Line(i, "dialogue", text, pending, pending_tag))
            pending = None
            continue
        if _MARKER.match(text):
            current.lines.append(Line(i, "marker", text))
            continue
        if _FLASH.match(text):
            current.lines.append(Line(i, "flash", text))
            continue
        sm = _SPEAKER.match(text)
        if sm and _next_is_body(paragraphs, i + 1):
            pending, pending_tag = sm.group(1).strip(), _normalize_tag(sm.group(2))
            current.lines.append(Line(i, "speaker", text, pending, pending_tag))
            continue
        current.lines.append(Line(i, "action", text))

    numbers = [s.number for s in scenario.scenes]
    dup = sorted({x for x in numbers if numbers.count(x) > 1})
    if dup:
        scenario.warnings.append("씬 번호 중복: " + ", ".join(f"S#{x}" for x in dup))
    if not scenario.scenes:
        scenario.warnings.append("씬 제목(S#N.)을 찾지 못했습니다.")
    for s in scenario.scenes:
        if not s.time:
            scenario.warnings.append(f"S#{s.number}: 시간대를 읽지 못했습니다(실외/실내 + 시간대 표기 없음).")
    return scenario


def _next_is_body(paragraphs: list[str], start: int) -> bool:
    """화자 줄 뒤에 (제목이 아닌) 본문 문단이 있는가."""
    for j in range(start, len(paragraphs)):
        t = _clean(paragraphs[j])
        if t:
            return not _HEADING.match(paragraphs[j])
    return False


def load(path) -> Scenario:
    """DOCX 파일을 읽는다. 표는 읽지 않는다(샘플에 없음)."""
    import docx  # python-docx

    document = docx.Document(str(path))
    return parse([p.text for p in document.paragraphs])
