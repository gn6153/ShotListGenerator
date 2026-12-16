import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook
from PIL import Image as PILImage

from shotlist_generator.cutindex import build_segments
from shotlist_generator.shots import ShotRow, rows_from
from shotlist_generator.thumbs import ThumbRecord
from shotlist_generator.workspace import InputError, check_output_target, episode_folder
from shotlist_generator.xlsx_export import ExportError, export, verify


def make_rows(tmp_path, n=3, thumbs=True):
    rows = []
    for i in range(n):
        path = ""
        if thumbs:
            p = tmp_path / f"{i}.jpg"
            PILImage.new("RGB", (320, 180), (i * 30, 80, 80)).save(p)
            path = str(p)
        rows.append(ShotRow(i + 1, f"{110 + i * 10:04d}", 101, 40 + i, path, f"EP1_{110 + i * 10:04d}.mp4"))
    return rows


def test_export_matches_contract(tmp_path):
    rows = make_rows(tmp_path)
    out = export(rows, "EP1_제목", tmp_path / "a.xlsx")
    wb = load_workbook(out)
    assert wb.sheetnames == ["샷리스트"]
    ws = wb["샷리스트"]
    assert ws["A1"].value == "EP1_제목"
    assert [ws.cell(5, c).value for c in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 15, 16)] == [
        "순서", "컷넘버", "시작 프레임", "끝 프레임", "길이(프레임)", "썸네일", "영상 파일명", "디렉션노트", "time", "bg", "chr", "prp / ui", "대사(화면 자막)", "비고"]
    assert ws["B6"].value == "0110" and ws["B6"].number_format == "@"      # 선행 0 보존, 문자열
    assert (ws["C6"].value, ws["D6"].value, ws["E6"].value) == (101, 140, 40)  # D=C+E-1, 숫자 저장
    assert ws["G7"].value == "EP1_0120.mp4"
    assert len(ws._images) == 3
    assert ws.freeze_panes == "G6" and ws.column_dimensions["F"].width == 24.5 and ws.row_dimensions[6].height == 84.75
    assert "K4:M4" in {str(r) for r in ws.merged_cells.ranges}


def test_no_formulas_no_external_links_no_other_tabs(tmp_path):
    out = export(make_rows(tmp_path), "t", tmp_path / "a.xlsx")
    with zipfile.ZipFile(out) as z:
        assert not any("externalLink" in n for n in z.namelist())
        assert len([n for n in z.namelist() if n.startswith("xl/worksheets/sheet")]) == 1


def test_existing_file_is_not_overwritten_and_no_partial_left(tmp_path):
    (tmp_path / "a.xlsx").write_text("x")
    with pytest.raises(FileExistsError):
        export(make_rows(tmp_path), "t", tmp_path / "a.xlsx")
    assert (tmp_path / "a.xlsx").read_text() == "x" and not list(tmp_path.glob("*.partial*"))


def test_missing_thumbnail_file_fails_without_leaving_output(tmp_path):
    rows = make_rows(tmp_path)
    rows[1].thumbnail = str(tmp_path / "nope.jpg")
    with pytest.raises(Exception):
        export(rows, "t", tmp_path / "a.xlsx")
    assert not (tmp_path / "a.xlsx").exists() and not list(tmp_path.glob("*.partial*"))


def test_verify_detects_image_count_mismatch(tmp_path):
    rows = make_rows(tmp_path)
    out = export(rows, "t", tmp_path / "a.xlsx")
    rows[0].thumbnail = ""   # 기대 이미지 수를 틀리게 만든다
    with pytest.raises(ExportError):
        verify(out, rows)


def test_rows_without_thumbnails_and_optional_fields(tmp_path):
    rows = make_rows(tmp_path, thumbs=False)
    rows[0].chr, rows[0].time, rows[0].reasons = ["가", "나"], "낮", ["페이드 경계"]
    ws = load_workbook(export(rows, "t", tmp_path / "a.xlsx"))["샷리스트"]
    assert ws["L6"].value == "가\n나" and ws["J6"].value == "낮" and ws["P6"].value == "검수 필요: 페이드 경계"
    assert len(ws._images) == 0


def test_rows_from_fills_filename_only_for_unique_normal_numbers(tmp_path):
    segs = build_segments([(0, "0110"), (10, "0120"), (20, "0110"), (30, "bank"), (40, "0130(회상)"), (50, "0140")], 60)
    recs = [ThumbRecord(i, f"{i:03d}.jpg", s.label.raw, s.start, s.length, s.review_note) for i, s in enumerate(segs, 1)]
    rows = rows_from(segs, recs, Path("t"), "EP1", 101)
    assert [r.video_name for r in rows] == ["", "EP1_0120.mp4", "", "", "", "EP1_0140.mp4"]   # 반복·기타 형식은 비움
    assert rows[2].note == "검수 필요: 번호 반복"
    assert rows[1].end_frame == 101 + 10 - 1


def test_episode_folder_layout(tmp_path):
    ef = episode_folder(tmp_path, "EP001")
    assert ef.xlsx == tmp_path.resolve() / "EP001" / "EP001_샷리스트.xlsx" and ef.thumbs == tmp_path.resolve() / "EP001" / "thumbs"


def test_empty_cut_label_is_allowed(tmp_path):
    rows = make_rows(tmp_path, thumbs=False)
    rows[1].cut_label = ""
    ws = load_workbook(export(rows, "t", tmp_path / "a.xlsx"))["샷리스트"]
    assert ws["B7"].value in (None, "")


@pytest.mark.parametrize("bad", ["..", "a/b", "a\\b", "x" * 41, "EP 180", "EP:1", "NUL"])
def test_bad_episode_names_give_user_messages(tmp_path, bad):
    problems = check_output_target(tmp_path, bad)
    assert problems and all(p.field == "episode" and p.message for p in problems)
    with pytest.raises(InputError):
        episode_folder(tmp_path, bad)


def test_empty_episode_and_missing_folder_messages(tmp_path):
    assert "입력해 주세요" in check_output_target(tmp_path, "")[0].message
    missing = check_output_target(tmp_path / "nope", "EP1")
    assert missing[0].field == "output_folder" and "찾을 수 없습니다" in missing[0].message
    assert check_output_target("", "EP1")[0].message == "출력 폴더를 지정해 주세요."


def test_output_path_is_a_file_and_existing_episode_folder(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("a")
    assert "폴더가 아닙니다" in check_output_target(f, "EP1")[0].message
    (tmp_path / "EP1").mkdir()
    problems = check_output_target(tmp_path, "EP1")
    assert len(problems) == 1 and "이미 있습니다" in problems[0].message


def test_forbidden_characters_are_listed(tmp_path):
    msg = check_output_target(tmp_path, "a/b:c")[0].message
    assert "/" in msg and ":" in msg


def test_valid_input_has_no_problems(tmp_path):
    assert check_output_target(tmp_path, "EP001") == []
    assert check_output_target(tmp_path, "180화") == []
