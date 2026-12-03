"""Renders audio/race.mp3: the whole ~11 s race on the same timeline as the picture (race.json).
Original, synthesised V10 (no recordings).  Run: LIB=~/lemo-opuscar python3 tools/race_sound.py"""
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import race
from sound import v10_source, save, SR, lp, hp, bp, noise, brown, env_exp, C   # noqa  (sound.py re-renders its files on import)

R = race.R; END = R["end"]; n = int(END * SR); tt = np.arange(n) / SR

def rpm_curve(keys, shift=0.0, scale=1.0):
    k = np.array(keys, float); return np.interp(tt - shift, k[:, 0], k[:, 1]) * scale

ME = [(0, 5800), (2.2, 6000), (2.6, 8500), (2.9, 10500), (3.2, 12000), (3.5, 13200), (3.8, 14300), (4.25, 14600),
      (4.32, 12300), (4.45, 12800), (5.35, 18000), (5.42, 13800), (6.6, 17600), (7.2, 18100), (7.25, 15000), (7.45, 13200),
      (7.5, 14800), (7.7, 12000), (7.75, 13800), (8.0, 11000), (8.6, 16800), (8.68, 13800), (9.6, 17800), (11, 18200)]
rpm_me = rpm_curve(ME)
hold = (tt > 3.8) & (tt < 4.25); rpm_me[hold] += 500 * np.sin(2 * np.pi * 3.2 * (tt[hold] - 3.8))   # revs held under five lights
rpm_rv = rpm_curve(ME, shift=0.09, scale=0.985)
src_me, src_rv = v10_source(rpm_me), v10_source(rpm_rv)

def heard(src, pos, ear, right, k=1.0):
    """Doppler + distance + pan for a listener at `ear` (2D) whose right-hand direction is `right`."""
    rel = pos - ear; d = np.hypot(rel[:, 0], rel[:, 1]) + 0.6
    y = np.interp(tt - d / C, tt, src, left=0.0) / d ** k
    w = np.clip((d - 4) / 80, 0, 1); y = lp(y, 9000) * (1 - w) + lp(y, 2000) * w
    pan = np.clip((rel @ right) / (np.abs(rel @ right) + 5), -1, 1)
    return np.stack([y * np.sqrt((1 - pan) / 2), y * np.sqrt((1 + pan) / 2)], 1)

me_pos, _ = race.car("me", tt); rv_pos, _ = race.car("rival", tt)
out = np.zeros((n, 2))

# 1) on the grid and onboard (0 -> corner cut): my engine close and centred, the rival quieter on the left
onb = tt < R["cornerCut"]
g_me = np.interp(tt, [0, 2.2, 3.8, 4.3, 4.4], [0.30, 0.38, 0.8, 0.85, 1.0])
mono = src_me * g_me
out[:, 0] += mono * 0.707 * onb; out[:, 1] += mono * 0.707 * onb
rv_onb = heard(src_rv, rv_pos, me_pos, np.array([-1.0, 0.0]), k=0.5) * 0.55
out += rv_onb * onb[:, None]
# titles: a distant car passes on the far straight, left to right
fly_rpm = np.full(n, 16900.0); fly_src = v10_source(fly_rpm)
fly_pos = np.stack([(tt - 1.1) * -80.0 + 0, np.full(n, 46.0)], 1)       # crosses in front of the grid, far away
fly = heard(fly_src, fly_pos, np.array([0.0, 0.0]), np.array([-1.0, 0.0])) * 9.0
fly *= np.clip(1 - (tt - 2.0) / 0.4, 0, 1)[:, None] * (tt < 2.4)[:, None]
out += fly

# 2) trackside at Turn 1 (corner cut -> exit cut): both cars approach, brake, the lead changes, they leave
cc = (tt >= R["cornerCut"]) & (tt < R["exitCut"])
ear = race.cam_point("corner"); look = np.array([-2.0, 66.0]); f = (look - ear) / np.linalg.norm(look - ear)
right = np.array([-f[1], f[0]])
side = heard(src_me, me_pos, ear, right) + heard(src_rv, rv_pos, ear, right) * 0.8
ref = np.abs(out[onb]).max()
side *= 0.8 * ref / (np.abs(side[cc]).max() + 1e-9)          # trackside sits a little under the onboard level
out += side * cc[:, None]

# 3) exit: the navy sidepod passes the lens, the sound sweeps across and recedes into the garage
ex = tt >= R["exitCut"]
ear2 = race.cam_point("exit")
side2 = (heard(src_me, me_pos, ear2, np.array([-1.0, 0.0])) + heard(src_rv, rv_pos, ear2, np.array([-1.0, 0.0])) * 0.8) * 3.0
side2 *= 0.95 * ref / (np.abs(side2[ex & (tt < 10.2)]).max() + 1e-9)
side2 *= np.clip(1 - (tt - 9.9) / 1.0, 0, 1)[:, None]
out += side2 * ex[:, None]

# short crossfades at the two cuts (one continuous bed, no clicks)
for tc in (R["cornerCut"], R["exitCut"]):
    i = int(tc * SR); w = int(0.025 * SR); out[i - w:i + w] *= np.hanning(2 * w)[:, None] * 0.5 + 0.5
# launch: rear tyres bite
chirp = hp(noise(.45), 900) * env_exp(.45, .12) * 0.08; i = int(R["lightsOut"] * SR); out[i:i + len(chirp)] += chirp[:, None]
out[:int(0.15 * SR)] *= np.linspace(0, 1, int(0.15 * SR))[:, None]
save("race", out, br="192k")
