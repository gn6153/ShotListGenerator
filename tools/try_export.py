"""프로토타입 실행: python tools/try_export.py <영상> <출력 루트> <에피소드> [제목]
<출력 루트>/<에피소드>/ 에 thumbs/ 와 <에피소드>_샷리스트.xlsx 를 만든다(이미 있으면 중단)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shotlist_generator.ocr import Reader  # noqa: E402
from shotlist_generator.scan import scan  # noqa: E402
from shotlist_generator.shots import rows_from  # noqa: E402
from shotlist_generator.thumbs import export_thumbnails  # noqa: E402
from shotlist_generator.workspace import episode_folder  # noqa: E402
from shotlist_generator.xlsx_export import export  # noqa: E402

if __name__ == "__main__":
    video, root, episode = sys.argv[1:4]
    title = sys.argv[4] if len(sys.argv) > 4 else episode
    from shotlist_generator.workspace import InputError
    try:
        target = episode_folder(root, episode)
    except InputError as error:
        raise SystemExit(str(error))
    if target.folder.exists():
        raise SystemExit(f"이미 있는 폴더입니다(덮어쓰지 않음): {target.folder}")
    t = time.time()
    total, fps, segments, calls, color = scan(video, Reader())
    target.folder.mkdir()
    records = export_thumbnails(video, segments, target.thumbs, fps)
    rows = rows_from(segments, records, target.thumbs, episode)
    import json, os
    docx_path = os.environ.get("SHOTLIST_DOCX")  # 선택: 시나리오
    if docx_path:
        from shotlist_generator import draft, scenario, speech
        cache = os.environ.get("SHOTLIST_ASR")  # 선택: 전사 결과 캐시(json)
        if cache and Path(cache).is_file():
            utts = [speech.Utterance(**u) for u in json.loads(Path(cache).read_text(encoding="utf-8"))]
        else:
            utts = speech.transcribe(speech.load_audio(video))
        from shotlist_generator import subtitle
        subs_cache = os.environ.get("SHOTLIST_SUBS")  # 선택: 자막 스캔 결과 캐시(json)
        try:
            if subs_cache and Path(subs_cache).is_file():
                events = [subtitle.Event(**e) for e in json.loads(Path(subs_cache).read_text(encoding="utf-8"))]
            else:
                events, _, _ = subtitle.scan_subtitles(video, Reader())
            subs = subtitle.texts_for_cuts(events, segments)
        except subtitle.SubtitleNotFound:
            subs = None  # 자막 없는 영상: 음성 인식으로
        draft.fill(rows, segments, scenario.load(docx_path), utts, fps, subtitles=subs)
    out = export(rows, title, target.xlsx)
    print(f"frames={total} cuts={len(rows)} flagged={sum(1 for r in rows if r.note)} seconds={time.time() - t:.1f}\n{out}")
