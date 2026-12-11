#!/usr/bin/env python3
"""explode-view template engine.

Builds dark-premium exploded-view product videos (see README.md):
assembled product center-frame -> layers separate vertically on the beat
(machined precision, expo.out, tiny stagger) -> numbered callouts fade in
with thin leader lines -> layers re-stack bottom-up with metallic clicks.

Everything is declarative GSAP, seek-safe for HyperFrames capture:
- initial hidden states are baked at creation (opacity="0", etc.)
- no onUpdate, no tl.call for visual state, no Math.random in JS
  (randomness is seeded here in Python; the timeline is deterministic)
- layer separation uses GSAP x/y on groups that carry NO transform
  attribute in the markup (avoids the <g> translate trap), tweening to
  FINAL scene coordinates
- leader-line draws are baked per-frame tl.set attr stroke-dashoffset
  steps (CSS strokeDashoffset does not interpolate under seek capture)

Usage:
    from template import Film
    import motifs
    film = Film("Brake Caliper", 16.0, assets_dir="../_shared", seed=7)
    layers = [
        film.add_layer(1, "CALIPER BODY", exploded_y=600,  assembled_y=822,
                       side="right", anchor=(170, 0)),
        ...
    ]
    svg = film.layer_svg("body", film.m_body("body"))
    film.close_scene("s1", svg)
    film.title_block("BRAKE CALIPER", "EXPLODED VIEW · 5 COMPONENTS")
    film.assemble(cx=540, t=0)
    film.fade("s1", 0.0, 0.5, 1)
    film.explode(t0=2.5)
    film.callouts(t0=4.4)
    docks = film.implode(t0=11.2)
    film.restack_flash(540, 950, t=12.6)
    film.build("index.html")
"""
import random
import motifs

W, H = 1080, 1920
BG = "#0B0D10"        # near-black canvas
AMBER = "#F5A524"     # the one accent color — committed, no second hue
WHITE = "#FFFFFF"
LTXT = "#E8E4DA"      # primary label text
DTXT = "#8B9096"      # dim secondary text
LEAD = "#C9CDD3"      # leader lines (thin, neutral)
PANEL = "#12151A"     # chip backing / depth

CX = 540              # frame center x


class Film:
    def __init__(self, title, duration, assets_dir="../_shared", seed=7):
        self.title = title
        self.duration = duration
        self.assets_dir = assets_dir
        random.seed(seed)
        self.layers = []          # dicts: p,num,name,exploded_y,assembled_y,side,anchor
        self._js = []
        self._html = []

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    @staticmethod
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;")

    # ---------- layer stack model ----------
    def add_layer(self, num, name, exploded_y, assembled_y, side,
                  anchor=(0, 0), prefix=None):
        """Register one layer. exploded_y/assembled_y are the layer-center
        scene Y coords. side: 'left'|'right' for its callout. anchor: the
        (x,y) point ON the part (local coords, group origin = layer center)
        where the leader line lands."""
        p = prefix or f"l{num}"
        layer = {"p": p, "num": num, "name": name,
                 "exploded_y": exploded_y, "assembled_y": assembled_y,
                 "side": side, "anchor": anchor}
        self.layers.append(layer)
        return layer

    def layer_svg(self, p, inner_svg):
        """Wrap a part drawing in its layer group. The group carries NO
        transform attribute; GSAP x/y does all positioning."""
        return f'<g id="L{p}">{inner_svg}</g>'

    # ---------- scenes ----------
    def close_scene(self, sid, inner_svg):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner_svg}</svg></div>')

    def fade(self, sid, t0, t1, to):
        self.js(f'tl.to("#{sid}", {{opacity: {to}, duration: {t1-t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    # ---------- choreography ----------
    def assemble(self, cx=CX, t=0.0):
        """Park every layer at its assembled position (baked initial state,
        invisible scene — the reveal is the scene fade)."""
        for L in self.layers:
            self.js(f'tl.set("#L{L["p"]}", {{x: {cx}, y: {L["assembled_y"]}}}, '
                    f'{t:.2f});')

    def explode(self, t0, dur=1.4, stagger=0.09, ease="expo.out",
                axis=True, axis_id="axis"):
        """Beat 2: layers travel to their exploded positions, top-first,
        machined precision."""
        order = sorted(self.layers, key=lambda L: L["num"])
        for i, L in enumerate(order):
            self.js(f'tl.to("#L{L["p"]}", {{y: {L["exploded_y"]}, '
                    f'duration: {dur}, ease: "{ease}"}}, {t0 + i*stagger:.2f});')
        if axis:
            self.js(f'tl.to("#{axis_id}", {{opacity: 1, duration: 0.8}}, '
                    f'{t0:.2f});')

    def callouts(self, t0, leader_dur=0.5, chip_stagger=0.15):
        """Beat 2.5: numbered chips fade in with thin leader lines drawing
        to each layer's anchor point."""
        for i, L in enumerate(self.layers):
            t = t0 + i * chip_stagger
            ax = CX + L["anchor"][0]
            ay = L["exploded_y"] + L["anchor"][1]
            chip_x = 890 if L["side"] == "right" else 190
            edge_x = chip_x - 32 if L["side"] == "right" else chip_x + 32
            lid = f"lead{L['p']}"
            # baked per-frame draw (seek-safe; CSS dashoffset won't interpolate)
            n = max(6, int(leader_dur * 30))
            for f in range(n):
                tt = t + f / 30.0
                self.js(f'tl.set("#{lid}", {{attr: {{"stroke-dashoffset": '
                        f'{1 - f / (n - 1):.4f}}}}}, {tt:.3f});')
            cid = f"chip{L['p']}"
            self.js(f'tl.set("#{cid}", {{y: -14}}, 0);')
            self.js(f'tl.to("#{cid}", {{y: 0, opacity: 1, duration: 0.45, '
                    f'ease: "power2.out"}}, {t + 0.25:.2f});')

    def implode(self, t0, dur=1.0, stagger=0.06, ease="expo.inOut",
                axis=True, axis_id="axis"):
        """Beat 4: layers re-stack bottom-up (gravity order). Returns the
        dock time of each layer (for metallic-click SFX placement)."""
        order = sorted(self.layers, key=lambda L: -L["num"])  # bottom first
        docks = []
        for i, L in enumerate(order):
            ts = t0 + i * stagger
            self.js(f'tl.to("#L{L["p"]}", {{y: {L["assembled_y"]}, '
                    f'duration: {dur}, ease: "{ease}"}}, {ts:.2f});')
            docks.append(ts + dur)
        # callouts belong to the exploded state: clear them as stacking starts
        for L in self.layers:
            self.js(f'tl.to("#chip{L["p"]}", {{opacity: 0, duration: 0.4}}, '
                    f'{t0:.2f});')
            self.js(f'tl.to("#lead{L["p"]}", {{opacity: 0, duration: 0.4}}, '
                    f'{t0:.2f});')
        if axis:
            self.js(f'tl.to("#{axis_id}", {{opacity: 0, duration: 0.6}}, '
                    f'{t0:.2f});')
        return docks

    def restack_flash(self, cx, cy, t, fid="rflash"):
        """Machined confirmation pulse when the last layer docks:
        two thin amber rings expand and fade (attr r + opacity tweens,
        seek-safe)."""
        for k, (r0, r1) in enumerate(((60, 260), (40, 200))):
            rid = f"{fid}{k}"
            self.js(f'tl.set("#{rid}", {{attr: {{r: {r0}}}, opacity: 0.55}}, '
                    f'{t + k*0.12:.2f});')
            self.js(f'tl.to("#{rid}", {{attr: {{r: {r1}}}, opacity: 0, '
                    f'duration: 0.7, ease: "power2.out"}}, '
                    f'{t + k*0.12:.2f});')

    # ---------- static dressing ----------
    def axis_line(self, y0=470, y1=1430, aid="axis"):
        return motifs.axis_line(cx=CX, y0=y0, y1=y1, gid=aid, visible=False)

    def title_block(self, title, subtitle, ty=250, tid="ttl"):
        return motifs.title_block(title, subtitle, cx=CX, y=ty, gid=tid,
                                  visible=False)

    def show_title(self, t=0.6, tid="ttl"):
        self.js(f'tl.to("#{tid}", {{opacity: 1, duration: 0.8}}, {t:.2f});')

    def callout_svg(self, L):
        """Chip + label (baked hidden) and leader path (baked hidden) for one
        layer. Call film.callouts() for the motion."""
        side = L["side"]
        chip_x = 890 if side == "right" else 190
        cy = L["exploded_y"]
        ax = CX + L["anchor"][0]
        ay = cy + L["anchor"][1]
        edge_x = chip_x - 32 if side == "right" else chip_x + 32
        svg = motifs.leader_line(edge_x, cy, ax, ay, elbow=44,
                                 gid=f"lead{L['p']}", hidden=True)
        svg += motifs.callout_chip(L["num"], L["name"], chip_x, cy,
                                   gid=f"chip{L['p']}", visible=False)
        return svg

    # ---------- build ----------
    def build(self, out_html):
        self.js(f'tl.to("#stage", {{opacity: 1, duration: 0.01}}, 0);')
        self.js(f'tl.set("#stage", {{opacity: 1}}, {self.duration});')
        body = "\n".join(self._html)
        timeline = "\n".join(self._js)
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@font-face {{ font-family: Poppins; src: url(Poppins-Regular.ttf); font-weight: 400; }}
@font-face {{ font-family: Poppins; src: url(Poppins-Bold.ttf); font-weight: 700; }}
html,body {{ margin: 0; padding: 0; background: {BG}; }}
#stage {{ position: relative; width: 1080px; height: 1920px; background: {BG}; overflow: hidden; }}
.scene {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }}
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
              f"{len(self.layers)} layers")
