import sys, glob, av, numpy as np
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8')
from PIL import Image
from shotlist_generator import subtitle as sb
from shotlist_generator.ocr import Reader
r = Reader()
p = glob.glob('data/for_test/*.mp4')[0]
c = av.open(p); s = c.streams.video[0]
def grab(t):
    c.seek(int(t / s.time_base), stream=s)
    for f in c.decode(s):
        if f.time >= t: return f.to_ndarray(format='rgb24')
def variants(rgb, box):
    inner = rgb[box.y0+2:box.y1-2, box.x0+3:box.x1-3]
    gray = inner.mean(axis=2)
    light = gray >= 160
    ys, xs = np.where(light)
    y0, y1, x0, x1 = ys.min(), ys.max()+1, xs.min(), xs.max()+1
    out = {}
    for name, mode in (('mask', 0), ('inv', 1), ('inv_soft', 2)):
        if mode == 0: base = np.where(light[y0:y1, x0:x1], 0, 255).astype(np.uint8)
        else:
            g = gray[y0:y1, x0:x1]
            base = (255 - np.clip((g - 71) * (255 / (255 - 71)), 0, 255)).astype(np.uint8)
            if mode == 2: base = np.where(base < 128, 0, 255).astype(np.uint8) if False else base
        for h, m in ((60, 25), (90, 30), (40, 20)):
            im = Image.fromarray(base).resize((max(1, int(base.shape[1]*h/base.shape[0])), h), Image.LANCZOS)
            out[f'{name}{h}'] = np.pad(np.array(im), m, constant_values=255)
    return out
color = (71, 71, 71)
for t in (41.6, 53.5, 65.4, 77.3, 89.2, 124.8, 457.7, 220.0):
    rgb = grab(t); box = sb.find_box(rgb, color)
    if not box: print(t, 'nobox'); continue
    print(t, {k: ' '.join(r.text(v).split()) for k, v in variants(rgb, box).items() if k.startswith(('mask','inv'))})
