"""좌상단 컷 표기(OCR 원문)를 종류별로 분류한다. 원문은 바꾸지 않고, 번호를 지어내지 않는다 (docs/02 컷 번호 표기)."""
import re
from dataclasses import dataclass

_NORMAL = re.compile(r"^(\d{4})$")
_ANNOTATED = re.compile(r"^(\d{4})\s*[(（]\s*(.+?)\s*[)）]?$")
_MERGED = re.compile(r"^(\d{4})\s*/\s*(\d{4})$")


@dataclass(frozen=True)
class Label:
    raw: str
    kind: str          # normal | annotated | merged | other | none
    number: str = ""   # normal일 때만 채운다(선행 0 보존, 문자열)
    note: str = ""     # annotated의 괄호 안 주석

    @property
    def needs_review(self) -> bool:
        return self.kind != "normal"


def classify(raw: str) -> Label:
    text = " ".join(raw.split())
    if not text:
        return Label("", "none")
    if m := _NORMAL.match(text):
        return Label(text, "normal", number=m[1])
    if m := _MERGED.match(text):
        return Label(text, "merged")
    if m := _ANNOTATED.match(text):
        return Label(text, "annotated", note=m[2])
    return Label(text, "other")
