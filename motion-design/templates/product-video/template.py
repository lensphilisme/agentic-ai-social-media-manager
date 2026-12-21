#!/usr/bin/env python3
"""product-video template engine (Shotcraft grammar on HyperFrames+GSAP).

Cinematic product promos built from the product's REAL screenshots —
never a redrawn mockup (skill rule 1). The visual language grows from
the product's own design spec (rule 2): fonts, sizes, grid, colors
extracted from the screenshots first; every title and effect reuses
those tokens. Cinematic feel comes from camera, light, rhythm, sound
(rule 3) — not flashy animation. One shot = one effect, then HOLD
(rule 4): brand lockup >=1s, opening hero action a full 3s, never a
technique or tagline twice in one video.

Seek-safety (HyperFrames captures by seeking): every initial hidden
state is baked as an attribute at creation; camera moves are plain GSAP
transform tweens (scale / x / y) on wrapper divs — no onUpdate, no
tl.call for visual state, no Math.random in JS; all repeats bounded.

Usage:
    from template import Film
    film = Film("Domino Table Club — lobby promo", 16.0,
                spec=SPEC)  # design spec from the screenshots
    film.hero("s1", "full-page.png", t0=0.0, t1=4.0)
    film.closeup("s2", "cut-hero-title.png", t0=4.0, t1=8.0)
    film.feature("s3", "cut-join-title.png", "RANTRE NAN YON TAB",
                 t0=8.0, t1=12.0)
    film.lockup("s4", "DOMINO", "TAB LA AP TANN OU.",
                t0=12.0, t1=16.0)
    film.build("index.html")
"""
import json
import os

W, H = 1080, 1920

# Design spec measured from the real screenshots
# (motion-design/templates/product-video/assets/layout.json + pixel
# samples of hero-viewport.png). Every title/effect reuses these.
SPEC_DEFAULT = {
    "felt": "#0D2117",    # dark green felt (page background)
    "card": "#0A1B14",    # card background
    "brass": "#EDBF3F",   # CTA gold
    "gold": "#F4D375",    # headline gold
    "cream": "#F4F0E5",   # headline cream / body text
    "ink": "#0E150F",
}

TITLE_FS = 76
SUB_FS = 44
LOCKUP_FS = 110
FADE = 0.5


class Film:
    def __init__(self, title, duration, spec=None, assets_dir=None):
        self.title = title
        self.duration = duration
        self.spec = dict(SPEC_DEFAULT, **(spec or {}))
        self.assets_dir = assets_dir or os.path.dirname(
            os.path.abspath(__file__))
        self._js = []
        self._html = []
        self._used_fx = set()   # one technique used once (rule 4)

    # ---------- low-level ----------
    def js(self, s):
        for ln in s.splitlines():
            self._js.append(ln)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    def _claim_fx(self, fx, sid):
        assert fx not in self._used_fx, \
            f"{sid}: technique {fx!r} already used — one technique, once"
        self._used_fx.add(fx)

    def _scene(self, sid, inner, t_in, t_out):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">{inner}</div>')
        self.js(f'tl.to("#{sid}", {{opacity: 1, duration: {FADE}}}, '
                f'{t_in});')
        self.js(f'tl.to("#{sid}", {{opacity: 0, duration: {FADE}}}, '
                f'{t_out - FADE:.2f});')

    def _title(self, sid, text, y, size=TITLE_FS, color=None):
        color = color or self.spec["cream"]
        return (f'<div class="ptitle" id="{sid}t" '
                f'style="top:{y}px;font-size:{size}px;color:{color}">'
                f'{self.esc(text)}</div>')

    def _caption(self, sid, title, sub=None, color=None):
        """Wave 16 caption-overlap fix. Titles used to sit at fixed
        y over the full-bleed screenshot — straight on top of the
        product's own UI boxes, and a wrapping headline collided
        with the fixed-y sub. Now: a bottom scrim band (screenshot
        stays visible above it) and title+sub in normal flow inside
        safe margins, bottom-anchored, long titles shrink."""
        if not title and not sub:
            return ""
        color = color or self.spec["cream"]
        size = TITLE_FS
        if title and len(title) > 24:
            size = 62
        if title and len(title) > 34:
            size = 52
        inner = ""
        if title:
            inner += (f'<div class="ptitle" style="font-size:{size}px;'
                      f'color:{color}">{self.esc(title)}</div>')
        if sub:
            inner += (f'<div class="psub" style="color:'
                      f'{self.spec["gold"]}">{self.esc(sub)}</div>')
        return (f'<div class="scrim"></div>'
                f'<div class="caption" id="{sid}cap">{inner}</div>')

    # ---------- shots ----------
    def hero(self, sid, img, t0, t1, title=None, sub=None):
        """Opening hero: ONE complete action arc — spotlight -> push in
        -> float -> return — then rest. The opening hero action runs a
        full 3s before anything else moves (rule 3/4)."""
        self._claim_fx("hero-arc", sid)
        assert t1 - t0 >= 3.0, f"{sid}: opening hero needs >= 3s"
        inner = (f'<div class="shot" id="{sid}cam">'
                 f'<img src="{img}" alt=""></div>'
                 f'<div class="spot" id="{sid}spot"></div>')
        inner += self._caption(sid, title, sub)
        self._scene(sid, inner, t0, t1)
        # spotlight: bright center that opens over the first second
        self.js(f'tl.fromTo("#{sid}spot", {{opacity: 0.85}}, '
                f'{{opacity: 0.0, duration: 1.0, ease: "sine.out"}}, '
                f'{t0});')
        # push in (physics easing, never linear), float, return
        self.js(f'tl.fromTo("#{sid}cam", {{scale: 1.0}}, '
                f'{{scale: 1.08, duration: 1.6, ease: "power3.inOut"}}, '
                f'{t0});')
        self.js(f'tl.to("#{sid}cam", {{y: -18, duration: 0.7, '
                f'ease: "sine.inOut"}}, {t0 + 1.6:.2f});')
        self.js(f'tl.to("#{sid}cam", {{scale: 1.0, y: 0, duration: 0.7, '
                f'ease: "sine.inOut"}}, {t1 - 0.7:.2f});')

    def closeup(self, sid, img, t0, t1, title=None):
        """Side-angle orbit close-up for the money detail: slow pan
        across the cutout at large scale, one move only."""
        self._claim_fx("orbit-closeup", sid)
        inner = (f'<div class="shot" id="{sid}cam">'
                 f'<img src="{img}" class="cut" alt=""></div>')
        inner += self._caption(sid, title)
        self._scene(sid, inner, t0, t1)
        self.js(f'tl.fromTo("#{sid}cam", {{scale: 1.35, x: -60}}, '
                f'{{scale: 1.35, x: 60, duration: {t1 - t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    def feature(self, sid, img, headline, t0, t1, sub=None):
        """Feature callout: the element cutout settles center-frame,
        headline lands in the product's own type, then HOLD — the key
        information lands, then nothing moves for the tail."""
        self._claim_fx("feature-settle", sid)
        inner = (f'<div class="shot" id="{sid}cam">'
                 f'<img src="{img}" class="cut" alt=""></div>'
                 + self._caption(sid, headline, sub,
                                 color=self.spec["gold"]))
        self._scene(sid, inner, t0, t1)
        # settle: drop 40px and stop — tail 0.5s still by construction
        self.js(f'tl.fromTo("#{sid}cam", {{y: -40, opacity: 0}}, '
                f'{{y: 0, opacity: 1, duration: 0.6, ease: "power3.out"}}, '
                f'{t0});')

    def lockup(self, sid, brand, tagline, t0, t1):
        """Outro brand lockup: brand + tagline, held >= 1s, nothing else
        moves. The last thing the viewer sees is the name."""
        self._claim_fx("brand-lockup", sid)
        assert t1 - t0 >= 1.0, f"{sid}: brand lockup needs >= 1s hold"
        inner = (f'<div class="lockup" id="{sid}lock">'
                 f'<div class="brand" style="color:{self.spec["brass"]}">'
                 f'{self.esc(brand)}</div>'
                 f'<div class="tag" style="color:{self.spec["cream"]}">'
                 f'{self.esc(tagline)}</div></div>')
        self._scene(sid, inner, t0, t1)

    # ---------- design spec ----------
    def write_spec(self, path):
        """The extracted design spec, for the next video of this product."""
        json.dump(self.spec, open(path, "w"), indent=1)
        print(f"{path}: design spec ({len(self.spec)} tokens)")

    # ---------- build ----------
    def build(self, out_html):
        self.js('tl.to("#stage", {opacity: 1, duration: 0.01}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        s = self.spec
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Poppins; src: url(Poppins-Regular.ttf); font-weight: 400; }}
@font-face {{ font-family: Poppins; src: url(Poppins-Bold.ttf); font-weight: 700; }}
html,body {{ margin: 0; padding: 0; background: {s["felt"]}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {s["felt"]}; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
.shot {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; overflow: hidden; }}
.shot img {{ width: 100%; height: 100%; object-fit: cover; }}
.shot img.cut {{ object-fit: contain; background: {s["card"]}; }}
.spot {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px;
  background: radial-gradient(ellipse 62% 42% at 50% 38%, rgba(0,0,0,0) 30%, rgba(0,0,0,0.85) 78%); }}
.ptitle {{ text-align: center; font-family: Poppins, sans-serif;
  font-weight: 700; line-height: 1.15; text-shadow: 0 3px 18px rgba(0,0,0,0.55); }}
.scrim {{ position: absolute; left: 0; bottom: 0; width: 1080px; height: 560px;
  background: linear-gradient(to bottom, rgba(5,10,8,0) 0%, rgba(5,10,8,0.72) 45%, rgba(5,10,8,0.92) 100%); }}
.caption {{ position: absolute; left: 70px; right: 70px; bottom: 130px;
  text-align: center; }}
.psub {{ font-family: Poppins, sans-serif; font-weight: 700;
  font-size: {SUB_FS}px; line-height: 1.25; margin-top: 18px;
  text-shadow: 0 2px 14px rgba(0,0,0,0.6); }}
.lockup {{ position: absolute; left: 0; top: 760px; width: 1080px; text-align: center; padding: 0 70px; box-sizing: border-box; }}
.brand {{ font-family: Poppins, sans-serif; font-weight: 700; font-size: {LOCKUP_FS}px; letter-spacing: 6px; overflow-wrap: break-word; }}
.tag {{ font-family: Poppins, sans-serif; font-weight: 400; font-size: {SUB_FS}px; margin-top: 24px; overflow-wrap: break-word; }}
</style></head>
<body>
<div id="stage" data-composition-id="main" data-width="1080" data-height="1920" data-duration="{self.duration}">
{body}
</div>
<script src="gsap.min.js"></script>
<script>
const tl = gsap.timeline();
{timeline}
window.__timelines = {{main: tl}};
</script>
</body></html>"""
        open(out_html, "w").write(html)
        print(f"{out_html}: {len(self._js)} timeline statements, "
              f"techniques: {sorted(self._used_fx)}")
