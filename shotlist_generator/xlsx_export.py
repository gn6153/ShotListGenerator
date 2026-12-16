"""기본 샷리스트 양식을 코드로 만들고 컷 행과 썸네일을 넣어 XLSX로 저장한다(샷리스트 탭 하나만, 외부 참조·과거 데이터 없음).

서식 값(열 너비, 행 높이, 헤더 색, 테두리, 병합, 틀 고정)은 사용자가 제공한 샘플 양식에서 읽어 옮겼다.
저장은 임시 파일에 한 뒤 검증하고 성공했을 때만 최종 이름으로 바꾼다. 이미 있는 파일은 덮어쓰지 않는다.
"""
import os
import zipfile
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils.units import pixels_to_EMU

from .shots import ShotRow

SHEET = "샷리스트"
HEADER_ROW, FIRST_ROW = 5, 6
HEADERS = ["순서", "컷넘버", "시작 프레임", "끝 프레임", "길이(프레임)", "썸네일", "영상 파일명", "디렉션노트", None,
           "time", "bg", "chr", "prp / ui", None, "대사(화면 자막)", "비고"]
WIDTHS = {"A": 3.9, "B": 6.2, "C": 5.2, "D": 5.2, "E": 5.2, "F": 24.5, "G": 41.6, "H": 42.4, "I": 0.5, "J": 6.6,
          "K": 25.0, "L": 30.5, "M": 36.0, "N": 1.1, "O": 41.6, "P": 61.4}
ROW_HEIGHT = 84.75
THUMB_PX = (160, 90)
_THIN = Side(style="thin")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_LEFT = Alignment(vertical="center", wrap_text=True)


class ExportError(RuntimeError):
    pass


def _header(ws):
    for col, text in enumerate(HEADERS, 1):
        cell = ws.cell(HEADER_ROW, col, text)
        cell.font = Font(name="맑은 고딕", bold=True, color="FFFFFFFF")
        cell.fill = PatternFill("solid", fgColor="FF2F3437")
        cell.alignment = _CENTER
        cell.border = _BOX
    ws["K4"] = "어셋리스트"
    ws["K4"].font = Font(name="Arial", bold=True)
    ws["K4"].fill = PatternFill("solid", fgColor="FFFFF2CC")
    ws["K4"].alignment = Alignment(horizontal="center", vertical="center")
    ws.merge_cells("K4:M4")


def _put_row(ws, r: int, row: ShotRow):
    values = {1: row.order, 2: row.cut_label, 3: row.start_frame, 4: row.end_frame, 5: row.length, 7: row.video_name or None,
              10: row.time or None, 11: row.bg or None, 12: "\n".join(row.chr) or None, 13: "\n".join(row.prp) or None,
              15: row.dialogue or None, 16: row.note or None}
    for col, value in values.items():
        ws.cell(r, col, value)
    boxed = {1, 2, 3, 4, 5, 7}
    for col in range(1, 17):
        cell = ws.cell(r, col)
        cell.alignment = _CENTER if col in (1, 2, 3, 4, 5, 7, 10, 11, 12, 13) else _LEFT
        if col in boxed:
            cell.border = _BOX
        cell.font = Font(name="맑은 고딕", color="FF666666" if col in (3, 4, 5) else "FF000000") if col in boxed else Font(name="Calibri", size=11)
    ws.cell(r, 2).number_format = "@"          # 컷 번호는 문자열(선행 0 보존)
    ws.row_dimensions[r].height = ROW_HEIGHT


def _add_thumbnail(ws, r: int, path: str):
    image = Image(path)
    width, height = THUMB_PX
    image.width, image.height = width, height
    marker = AnchorMarker(col=5, row=r - 1, colOff=pixels_to_EMU(4), rowOff=pixels_to_EMU(4))
    image.anchor = OneCellAnchor(_from=marker, ext=XDRPositiveSize2D(pixels_to_EMU(width), pixels_to_EMU(height)))
    ws.add_image(image)


def build_workbook(rows: list[ShotRow], title: str) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for letter, width in WIDTHS.items():
        ws.column_dimensions[letter].width = width
    ws["A1"] = title
    ws["A1"].font = Font(name="Arial", size=15, bold=True)
    ws["A1"].alignment = Alignment(vertical="center")
    _header(ws)
    for index, row in enumerate(rows):
        r = FIRST_ROW + index
        _put_row(ws, r, row)
        if row.thumbnail:
            _add_thumbnail(ws, r, row.thumbnail)
    ws.freeze_panes = "G6"
    return wb


def verify(path, rows: list[ShotRow]) -> None:
    """저장한 파일이 계약(02_OUTPUT_SPEC)을 지키는지 확인한다. 어긋나면 ExportError."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if any(n.startswith("xl/externalLinks") for n in names):
            raise ExportError("외부 링크가 남아 있습니다")
        images = [n for n in names if n.startswith("xl/media/")]
    wb = load_workbook(path)
    if wb.sheetnames != [SHEET]:
        raise ExportError(f"탭이 샷리스트 하나가 아닙니다: {wb.sheetnames}")
    ws = wb[SHEET]
    expected_images = sum(1 for r in rows if r.thumbnail)
    if len(images) != expected_images or len(ws._images) != expected_images:
        raise ExportError(f"이미지 수가 다릅니다: 기대 {expected_images}, 파일 {len(images)}, 읽음 {len(ws._images)}")
    for index, row in enumerate(rows):
        r = FIRST_ROW + index
        for col in range(1, 17):
            value = ws.cell(r, col).value
            if isinstance(value, str) and value.startswith("="):
                raise ExportError(f"수식이 있습니다: 행 {r}")
        if (ws.cell(r, 2).value or "") != row.cut_label:
            raise ExportError(f"컷 번호가 다릅니다: 행 {r}")
        c, d, e = (ws.cell(r, k).value for k in (3, 4, 5))
        if d != c + e - 1 or e != row.length:
            raise ExportError(f"프레임 값이 다릅니다: 행 {r}")


def export(rows: list[ShotRow], title: str, out_path) -> Path:
    out = Path(out_path)
    if out.exists():
        raise FileExistsError(f"이미 있는 파일입니다(덮어쓰지 않음): {out}")
    temp = out.with_name(out.stem + ".partial.xlsx")
    try:
        build_workbook(rows, title).save(temp)
        verify(temp, rows)
        os.replace(temp, out)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return out
