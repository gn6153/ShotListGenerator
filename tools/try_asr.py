"""샘플 영상 전사 시험: python tools/try_asr.py <video> <out.json>"""
import json, sys, time
from shotlist_generator import speech

video, out = sys.argv[1], sys.argv[2]
t = time.time()
audio = speech.load_audio(video)
print("audio", len(audio) / 16000, "s", round(time.time() - t, 1))
last = [0]
def prog(f):
    if f - last[0] >= 0.1:
        last[0] = f; print(f"{f:.0%}", round(time.time() - t, 1), flush=True)
u = speech.transcribe(audio, prog)
print("utterances", len(u), "elapsed", round(time.time() - t, 1))
json.dump([vars(x) for x in u], open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
