# Portfolio — Clarenz John T. Ibaya

A static, scroll-driven F1 night-race portfolio (no build step). Scroll to race, win Turn 1, pit into the garage,
then each project reveals a part of the car; the finale assembles it as the contact links appear.

- `index.html` — the site (three.js r160, GSAP + ScrollTrigger, Lenis from CDNs). `?debug` exposes a timeline seek.
- `car.glb` — the car, built by `tools/f1_exploded_build.py` (Blender). `env.glb` — the night circuit, built by `tools/blender_track.py`.
- `race.json` — the race timeline. `audio/` — sound layers. `assets/` — CVs.
- `classic/` — the previous version of the site.
- Credits and licences: `CREDITS.txt`.
- Deployed on Vercel (framework preset: Other); pushing to the default branch redeploys.
