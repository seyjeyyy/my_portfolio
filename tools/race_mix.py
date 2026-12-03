"""Builds audio/race.mp3 from the user's V10 recordings (rec/), cut to the race timeline in race.json.
Slices (source seconds) were chosen from each file's pitch track:
  r25.mp3    9.9-11.5 revs rising (grid)  ·  10.6-12.9 acceleration with one upshift at 11.7 (launch -> onboard)
  scream.mp3 sustained high revs (held under five lights; the rival, quieter, on the left)
  v10.mp3    0-2.2 approach (distant title flyby)  ·  11.85-14.25 trackside, the pass at ~13.75  ·  13.3-16.5 exit and recede
Run: python3 tools/race_mix.py"""
import os, json, subprocess, numpy as np
from scipy.signal import butter, sosfilt
HERE = os.path.dirname(__file__); SITE = os.path.join(HERE, "..")
R = json.load(open(os.path.join(SITE, "race.json"))); SR = 44100; END = R["end"]; N = int(END * SR)
def load(f):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", os.path.join(SITE, "rec", f), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
def lp(x, f): return sosfilt(butter(2, f, 'low', fs=SR, output='sos'), x, axis=0)
def rms(x): return np.sqrt((x ** 2).mean()) + 1e-9
r25, scream, v10 = load("r25.mp3"), load("scream.mp3"), load("v10.mp3")
out = np.zeros((N, 2))
def place(src, s0, s1, t0, gain=1.0, fade=0.06, pan=None, level=None):
    seg = src[int(s0 * SR):int(s1 * SR)].copy()
    if level is not None: seg *= level / rms(seg)
    seg *= gain; n = len(seg); f = int(fade * SR)
    env = np.ones(n); env[:f] = np.linspace(0, 1, f); env[-f:] = np.linspace(1, 0, f); seg *= env[:, None]
    if pan is not None:                              # pan: array or float, -1 left .. +1 right
        p = np.broadcast_to(np.asarray(pan, float), (n,)); mono = seg.mean(1)
        seg = np.stack([mono * np.sqrt((1 - p) / 2), mono * np.sqrt((1 + p) / 2)], 1) * 1.3
    i = int(t0 * SR); j = min(N, i + n); out[i:j] += seg[:j - i]
L = 0.12   # reference loudness (RMS)
# titles: a distant car approaches and passes on the far side, filtered by distance, left to right
fly = lp(v10[0:int(2.4 * SR)], 1400)
place(fly, 0, 2.4, 0.0, level=L * 0.35, fade=0.25, pan=np.linspace(-0.8, 0.8, int(2.4 * SR)))
# grid: revs rise with each light, then are held under all five
place(r25, 9.9, 11.55, 2.2, level=L * 0.8, fade=0.15)
place(scream, 3.0, 3.75, 3.68, level=L * 0.95, fade=0.1)
# lights out: launch with one upshift (source 11.7 -> timeline 5.4), onboard until the corner cut
place(r25, 10.6, 12.95, R["lightsOut"] - 0.02, level=L * 1.05, fade=0.05)
place(scream, 6.0, 8.3, R["lightsOut"] + 0.05, level=L * 0.3, fade=0.3, pan=-0.75)      # rival, quieter, to the left
# Turn 1, trackside: approach, the pass, exit -- panned with the cars (camera inside the apex)
n = int((R["exitCut"] - R["cornerCut"]) * SR)
place(v10, 11.85, 11.85 + n / SR + 0.05, R["cornerCut"], level=L * 0.95, fade=0.04, pan=np.linspace(0.7, -0.6, n + int(0.05 * SR)))
# exit: the sidepod passes the lens, the sound sweeps across and recedes into the garage
n2 = int((END - R["exitCut"]) * SR)
seg = v10[int(13.3 * SR):int(13.3 * SR) + n2].copy()
tt = np.arange(len(seg)) / SR; rec = np.clip(1 - (tt - 0.85) / 1.05, 0, 1) ** 1.8                # recede after the pass
seg *= rec[:, None]
place(seg, 0, len(seg) / SR, R["exitCut"], level=L * 1.0, fade=0.04, pan=np.clip((tt - 0.7) * 1.6 - 0.8, -0.8, 0.8))
out[:int(0.1 * SR)] *= np.linspace(0, 1, int(0.1 * SR))[:, None]
out = np.tanh(out / (np.abs(out).max() + 1e-9) * 1.2) / np.tanh(1.2) * 0.9
raw = os.path.join(SITE, "audio", "race.f32"); out.astype(np.float32).tofile(raw)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw, "-c:a", "libmp3lame", "-b:a", "192k", os.path.join(SITE, "audio", "race.mp3")], check=True)
os.remove(raw)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", os.path.join(SITE, "rec", "radio.mp3"), "-c:a", "libmp3lame", "-b:a", "128k", os.path.join(SITE, "audio", "radio.mp3")], check=True)
print("wrote audio/race.mp3 and audio/radio.mp3")
