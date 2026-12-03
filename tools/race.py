"""The race in numbers, shared by tools/sound.py and (in JS) index.html: car positions from race.json."""
import json, os, numpy as np
R = json.load(open(os.path.join(os.path.dirname(__file__), "..", "race.json")))
TR = R["track"]

def hermite(keys, t):
    """keys: [t, s, v]; cubic Hermite through positions with given speeds."""
    t = np.asarray(t, float); out = np.empty_like(t)
    k = np.array(keys, float)
    for i in range(len(k) - 1):
        t0, s0, v0 = k[i]; t1, s1, v1 = k[i + 1]; h = t1 - t0
        m = (t >= t0) & (t <= t1); u = (t[m] - t0) / h
        h00 = 2*u**3 - 3*u**2 + 1; h10 = u**3 - 2*u**2 + u; h01 = -2*u**3 + 3*u**2; h11 = u**3 - u**2
        out[m] = h00*s0 + h10*h*v0 + h01*s1 + h11*h*v1
    out[t < k[0, 0]] = k[0, 1]; out[t > k[-1, 0]] = k[-1, 1]
    return out

def eased(keys, t):
    """keys: [t, value]; smoothstep between neighbours."""
    t = np.asarray(t, float); k = np.array(keys, float); out = np.full_like(t, k[-1, 1])
    out[t <= k[0, 0]] = k[0, 1]
    for i in range(len(k) - 1):
        t0, a = k[i]; t1, b = k[i + 1]; m = (t > t0) & (t <= t1); u = (t[m] - t0) / (t1 - t0)
        out[m] = a + (b - a) * u * u * (3 - 2 * u)
    return out

def centre(s):
    """Centreline point (x, z) and left normal for distance s: straight along +z, then a right-hand 90° arc, then -x."""
    s = np.asarray(s, float); L, Rr = TR["straight"], TR["radius"]; arc = Rr * np.pi / 2
    x = np.zeros_like(s); z = np.zeros_like(s); nx = np.ones_like(s); nz = np.zeros_like(s)
    a = s <= L; z[a] = s[a]
    b = (s > L) & (s <= L + arc); th = (s[b] - L) / Rr
    x[b] = -Rr + Rr * np.cos(th); z[b] = L + Rr * np.sin(th); nx[b] = np.cos(th); nz[b] = np.sin(th)
    c = s > L + arc; x[c] = -Rr - (s[c] - L - arc); z[c] = L + Rr; nx[c] = 0; nz[c] = 1
    return x, z, nx, nz

def car(who, t):
    if who == "me": s = hermite(R["me"]["s"], t); d = eased(R["me"]["d"], t)
    else: s = hermite(R["me"]["s"], t) + eased(R["rival"]["gap"], t); d = eased(R["rival"]["d"], t)
    x, z, nx, nz = centre(s)
    return np.stack([x + nx * d, z + nz * d], 1), s

def cam_point(name):
    c = R["cams"][name]
    if name == "corner":
        Rr, L = TR["radius"], TR["straight"]; th = c["theta"]
        x, z = -Rr + Rr*np.cos(th), L + Rr*np.sin(th); nx, nz = np.cos(th), np.sin(th)
    else:
        x, z, nx, nz = [v[0] for v in centre(np.array([c["s"]]))]
    return np.array([x + nx * c["d"], z + nz * c["d"]])
