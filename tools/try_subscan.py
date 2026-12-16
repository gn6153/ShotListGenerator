"""전체 자막 스캔: python tools/try_subscan.py <video> <out.json>"""
import json, sys, time
sys.path.insert(0, '.')
from shotlist_generator import subtitle as sb
from shotlist_generator.ocr import Reader
t = time.time()
events, color, calls = sb.scan_subtitles(sys.argv[1], Reader())
print('events', len(events), 'color', color, 'ocr calls', calls, 'sec', round(time.time() - t, 1))
json.dump([dict(start=e.start, end=e.end, text=e.text) for e in events], open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
