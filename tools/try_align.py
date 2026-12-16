"""정렬 시험: python tools/try_align.py <docx> <asr.json> <xlsx(컷 경계용)>"""
import json, sys, openpyxl
from shotlist_generator import scenario, align, speech
from shotlist_generator.cutindex import Segment

docx, asr, xlsx = sys.argv[1:4]
sc = scenario.load(docx)
utts = [speech.Utterance(**u) for u in json.load(open(asr, encoding="utf-8"))]
ws = openpyxl.load_workbook(xlsx, data_only=True)["샷리스트"]
segs, pos = [], 0
for r in range(6, ws.max_row + 1):
    b, c, e = ws.cell(r, 2).value, ws.cell(r, 3).value, ws.cell(r, 5).value
    if isinstance(c, int) and isinstance(e, int):
        segs.append(Segment(pos, pos + e, str(b), [])); pos += e
res, chain = align.align(sc, utts, segs, 24)
sys.stdout.reconfigure(encoding="utf-8")
print("anchors", len(chain))
for a in chain: print(f"  {a.time:6.1f}s S#{a.scene} {a.score:.2f} {a.text[:40]}")
from collections import Counter
print(Counter(r.basis for r in res))
prev = None
for s, r in zip(segs, res):
    key = (r.scene, r.basis, r.candidates)
    if key != prev: print(s.label, s.start, r.scene, r.basis, r.candidates, r.flags)
    prev = key
