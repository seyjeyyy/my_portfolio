"""Pre-renders the portfolio's sound files (original, synthesised; no recordings).
Uses the procedural helpers from Lemo-Opuscar's core/audio/sfx.py (MIT).
Run:  LIB=~/lemo-opuscar python3 tools/sound.py   ->  audio/*.mp3
"""
import os, sys, subprocess, numpy as np
sys.path.insert(0, os.path.join(os.environ.get("LIB", os.path.expanduser("~/lemo-opuscar")), "core/audio"))
from sfx import SR, t_, env_exp, bp, lp, hp, noise, norm, brown, clack, thump, whoosh, compress, limit, add  # noqa

OUT = os.path.join(os.path.dirname(__file__), "..", "audio")
rng = np.random.default_rng(10)
C = 343.0

def v10_source(rpm):
    """A ten-cylinder exhaust note from an rpm curve (one value per sample)."""
    f = rpm / 12.0                                   # V10 four-stroke firing frequency
    ph = np.cumsum(f) / SR; cyc = np.floor(ph).astype(np.int64); frac = ph - cyc
    cyl = 1 + 0.14 * rng.standard_normal(10)          # each cylinder fires a little differently
    pulse = np.exp(-frac * 7.0) * cyl[cyc % 10] - 0.16
    x = 0.55 * pulse
    x += 0.35 * bp(pulse, 700, 1500) + 0.3 * bp(pulse, 1800, 3200) + 0.18 * bp(pulse, 3600, 6500)
    rasp = bp(noise(len(x) / SR), 1500, 6000) * (0.25 + 0.75 * (rpm / 18500) ** 2) * 0.22
    x = np.tanh(2.4 * (x + rasp))
    return hp(lp(x, 9000), 45)

def moving(src, pos, ear=np.array([0.0, 0.0]), k=1.0):
    """Doppler + distance: the source's (x, y) position per sample, heard at `ear`, rendered stereo."""
    d = np.hypot(pos[:, 0] - ear[0], pos[:, 1] - ear[1]) + 0.5
    tt = np.arange(len(src)) / SR
    emit = tt - d / C                                  # when the sound now arriving left the car
    y = np.interp(emit, tt, src, left=0.0) / d ** k        # k < 1 keeps a fast car audible longer
    near = lp(y, 9000); far = lp(y, 1800)               # the air takes the highs off far away
    w = np.clip((d - 4) / (60 if k else 140), 0, 1)
    y = near * (1 - w) + far * w
    pan = np.clip((pos[:, 0] - ear[0]) / (np.abs(pos[:, 0] - ear[0]) + 6), -1, 1)
    return np.stack([y * np.sqrt((1 - pan) / 2), y * np.sqrt((1 + pan) / 2)], 1)

def save(name, x, br="160k"):
    x = np.atleast_2d(x.T).T if x.ndim == 1 else x
    x = x / (np.abs(x).max() + 1e-9) * 0.89
    raw = os.path.join(OUT, name + ".f32")
    x.astype(np.float32).tofile(raw)
    ch = 1 if x.ndim == 1 or x.shape[1] == 1 else 2
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(ch), "-i", raw,
                    "-c:a", "libmp3lame", "-b:a", br, os.path.join(OUT, name + ".mp3")], check=True)
    os.remove(raw); print("wrote", name + ".mp3", f"{len(x)/SR:.1f}s")

os.makedirs(OUT, exist_ok=True)
if __name__ == "__main__":   # imported by race_sound.py for its helpers only

    # 1. Title flyby: a distant car at speed passes once, then the straight goes quiet (8 s, loops)
    dur = 8.0; n = int(dur * SR); tt = np.arange(n) / SR
    rpm = 16800 + 600 * np.sin(2 * np.pi * tt / 3.1)
    src = v10_source(rpm)
    pos = np.stack([(tt - 3.4) * 85.0, np.full(n, 26.0)], 1)       # 85 m/s, 26 m from the lens
    fly = moving(src, pos)
    fly += np.stack([brown(dur), brown(dur)], 1) * 0.004           # air
    save("flyby", fly)

    # 2. Launch: clutch bite, howl, one upshift, then it pulls away and recedes (6 s)
    dur = 6.0; n = int(dur * SR); tt = np.arange(n) / SR
    rpm = np.interp(tt, [0, .18, .3, 1.55, 1.68, 1.78, 3.0, 4.2, 6.0],
                        [16200, 12600, 12800, 17900, 13700, 14100, 18300, 18500, 18500])
    src = v10_source(rpm)
    xcar = 0.5 * 13.0 * tt ** 2                                     # ~1.3 g off the line
    pos = np.stack([np.full(n, -1.2), 1.0 + xcar], 1)               # the camera sits beside the front wheel
    la = moving(src, pos, k=0.0)
    env = np.where(tt < 2.2, 1.0, np.exp(-(tt - 2.2) * 1.15))      # held while it fills the frame, then it recedes
    la *= env[:, None]
    chirp = hp(noise(.5), 900) * env_exp(.5, .12) * 0.05            # rear tyres bite
    la[:len(chirp)] += np.stack([chirp, chirp], 1)
    save("launch", la)

    # 3. Seating: carbon on metal, a latch, a short ring that decays into the room
    x = np.zeros((int(1.6 * SR), 2))
    add(x, thump(.9, f=58), .0); add(x, clack(.7, .8), .005); add(x, clack(1.25, .35), .05)
    d = .9; tp = t_(d); ring = sum(a * np.sin(2 * np.pi * f * tp) * env_exp(d, tau) for f, a, tau in [(1870, .14, .35), (3110, .07, .2), (5200, .03, .12)])
    add(x, ring, .02)
    add(x, lp(noise(1.2), 260) * env_exp(1.2, .35) * .12, .0)        # room tail
    save("seat", np.stack([compress(x[:, 0], .3, 3), compress(x[:, 1], .3, 3)], 1))

    # 4. Garage room tone: low air, a faint lamp hum (12 s, loops)
    dur = 12.0; tt = t_(dur)
    hum = (np.sin(2 * np.pi * 100 * tt) * .5 + np.sin(2 * np.pi * 200 * tt) * .2 + np.sin(2 * np.pi * 300 * tt) * .08) * .05
    room = lp(brown(dur), 300) * .6 + hp(noise(dur), 3000) * .006 + hum
    fade = int(.5 * SR); room[:fade] *= np.linspace(0, 1, fade); room[-fade:] *= np.linspace(1, 0, fade)
    save("garage", np.stack([room, np.roll(room, 2400)], 1), br="96k")

    # 5. A part arrives: air, then a soft carbon set-down
    x = np.zeros((int(1.0 * SR), 2))
    add(x, whoosh(.55, .55), 0.0); add(x, clack(.9, .35), .52); add(x, thump(.35, f=80), .52)
    save("arrive", x, br="96k")
