import sys, glob, av, numpy as np
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8')
from shotlist_generator import subtitle as sb
from shotlist_generator.ocr import Reader
p = glob.glob('data/for_test/*.mp4')[0]
c = av.open(p); s = c.streams.video[0]
dur = float(s.duration * s.time_base)
frames = {}
for k in range(40):
    t = dur * (k + 0.5) / 40
    c.seek(int(t / s.time_base), stream=s)
    for f in c.decode(s):
        if f.time >= t:
            frames[t] = f.to_ndarray(format='rgb24'); break
color = sb.detect_box_color(list(frames.values()))
print('color', color)
r = Reader()
found = 0
for t, rgb in frames.items():
    box = sb.find_box(rgb, color)
    txt = sb.read_box(r, rgb, box, 71.0) if box else ''
    found += bool(box)
    print(f'{t:6.1f}', box and (box.y0, box.y1, box.x0, box.x1), txt)
print('found', found, '/', len(frames))
