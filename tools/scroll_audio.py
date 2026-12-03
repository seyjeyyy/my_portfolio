"""Cuts the owner's recordings (rec/) into the layers the scroll-driven race uses (audio/*.mp3).
One-shots fire once on a forward crossing; loops follow the scroll.  Run: python3 tools/scroll_audio.py"""
import os, subprocess, numpy as np
from scipy.signal import butter, sosfilt
SITE = os.path.join(os.path.dirname(__file__), ".."); SR = 44100
def load(f):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", os.path.join(SITE, "rec", f), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
def lp(x, f): return sosfilt(butter(2, f, 'low', fs=SR, output='sos'), x, axis=0)
def cut(x, a, b): return x[int(a * SR):int(b * SR)].copy()
def fades(x, fi=0.02, fo=0.05):
    n = len(x); a, b = int(fi * SR), int(fo * SR)
    if a: x[:a] *= np.linspace(0, 1, a)[:, None]
    if b: x[-b:] *= np.linspace(1, 0, b)[:, None]
    return x
def loopable(x, xf=0.25):
    """Crossfade the tail into the head so the clip loops without a click."""
    n = int(xf * SR); head, tail = x[:n].copy(), x[-n:].copy(); w = np.linspace(0, 1, n)[:, None]
    body = x[n:-n].copy() if len(x) > 2 * n else x[n:].copy()
    return np.concatenate([tail * (1 - w) + head * w, body])
def norm(x, r=0.12): return x * (r / (np.sqrt((x ** 2).mean()) + 1e-9))
def save(name, x):
    x = np.clip(x, -0.98, 0.98); raw = os.path.join(SITE, "audio", name + ".f32"); x.astype(np.float32).tofile(raw)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw, "-c:a", "libmp3lame", "-b:a", "160k", os.path.join(SITE, "audio", name + ".mp3")], check=True)
    os.remove(raw); print("wrote", name, f"{len(x)/SR:.2f}s")
r25, scream, v10 = load("r25.mp3"), load("scream.mp3"), load("v10.mp3")
pan = lambda x, p: np.stack([x.mean(1) * np.sqrt((1 - p) / 2), x.mean(1) * np.sqrt((1 + p) / 2)], 1) * 1.4
fly = norm(lp(cut(v10, 0, 2.6), 1500), 0.05); n = len(fly)
fly = np.stack([fly.mean(1) * np.sqrt((1 - np.linspace(-.8, .8, n)) / 2), fly.mean(1) * np.sqrt((1 + np.linspace(-.8, .8, n)) / 2)], 1) * 1.4
save("flyby", fades(fly, .3, .5))
save("revloop", norm(loopable(cut(scream, 2.9, 4.6)), 0.12))                 # held revs; pitch follows the lights
save("launch", fades(norm(cut(r25, 10.6, 13.2), 0.14), .01, .25))          # bite, howl, one upshift at +1.1 s
save("pursuit", norm(loopable(cut(scream, 12.4, 14.9)), 0.13))             # flat out, onboard
save("pass", fades(norm(cut(v10, 11.85, 14.6), 0.13), .02, .3))            # Turn 1 from the apex: approach, pass
x = cut(v10, 13.3, 16.8); t = np.arange(len(x)) / SR
x *= (np.clip(1 - (t - 1.1) / 2.2, 0, 1) ** 1.5)[:, None]
save("exit", fades(norm(x, 0.13), .02, .2))                                 # corner exit: sweeps past and recedes
save("idle", norm(loopable(cut(r25, 6.3, 7.4), 0.2), 0.08))                # pit lane: low revs as it rolls in
print("ok")
