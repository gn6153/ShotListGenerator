"""분석 프로세스가 Session을 큐로 넘기므로 pickle이 되어야 한다."""
import pickle

from test_pipeline import FakeReader, opts, quiet_transcribe, video  # noqa: F401  (fixture 재사용)

from shotlist_generator import pipeline


def test_session_is_picklable(video, tmp_path):  # noqa: F811
    session = pipeline.prepare(opts(video, tmp_path), reader=FakeReader(), transcribe=quiet_transcribe)
    clone = pickle.loads(pickle.dumps(session))
    assert [r.cut_label for r in clone.rows] == [r.cut_label for r in session.rows]
    clone.review.set_cell(0, "dialogue", "수정")
    assert clone.review.modified_count == 1
