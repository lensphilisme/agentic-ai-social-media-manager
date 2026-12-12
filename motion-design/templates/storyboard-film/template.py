"""storyboard-film / template.py

Composition engine: shot list -> HyperFrames HTML -> timeline.

Usage:
    from template import Film, Shot
    film = Film(title="circle-of-life", duration=30.0,
                audio="../audio/bed.wav")
    film.add_shot(Shot(
        start=0.0, dur=5.0,
        art={"bg": "art/s1-bg.png", "mid": "art/s1-mid.png",
             "fg": "art/s1-fg.png"},
        camera=("zoom_in", {"mag": 1.35}),
        cam_init={"scale": 1.0},          # baked at creation (seek-safe)
        why="intimacy: the seed in dark soil",
    ))
    film.write("build/index.html")       # then render per checklist

Shot transitions: each shot's art layers are staged with baked
initial opacity 0 except the FIRST shot; the engine cross-dissolves
(0.4s) at boundaries unless the camera verb is push_through (which
handles its own transition).

Render checklist (run in build/):
  export TMPDIR=$HOME/workspace/motion-reels/.tmp
  rm -rf renders/work-*
  npx --yes hyperframes@0.8.217 validate --no-contrast .
  npx --yes hyperframes@0.8.217 render -f 30 --format mp4 \\
      -c index.html -o renders/work-render.mp4
  npx --yes hyperframes@0.8.217 snapshot --at <times> --no-end \\
      -o /tmp/verify          # 8+ frames, check AGAINST STORYBOARD.md
  ffprobe -v error -show_entries format=duration \\
      -of csv=p=0 renders/work-render.mp4   # must equal duration
  # mux mastered audio (-16 LUFS / <=-1.5 dBTP, two-pass loudnorm),
  # ffmpeg -t <duration>, never -shortest blindly.
"""

from dataclasses import dataclass, field

W, H, FPS = 1080, 1920, 30
GSAP_CDN_FALLBACK = "../_shared/gsap.min.js"  # repo-local copy


@dataclass
class Shot:
    start: float                      # seconds
    dur: float                        # seconds
    art: dict                         # {"bg": path, "mid": path, "fg": path}
    camera: tuple                     # ("zoom_in", {"mag": 1.35})
    cam_init: dict = field(default_factory=dict)   # baked initial #camera state
    layer_init: dict = field(default_factory=dict) # baked per-layer state
    why: str = ""                     # story meaning (for the storyboard)


class Film:
    def __init__(self, title, duration, audio=None, bg="#000000"):
        self.title = title
        self.duration = duration
        self.audio = audio
        self.bg = bg
        self.shots = []

    def add_shot(self, shot: Shot):
        self.shots.append(shot)
        return self

    # ---- HTML -----------------------------------------------------
    def _layer_div(self, name, src, visible):
        op = 1 if visible else 0
        # baked hidden state: opacity 0 inline for non-first shots
        return (
            f'<div class="layer-{name}" data-layer="{name}" '
            f'style="position:absolute;inset:0;opacity:{op};">'
            + (f'<img src="{src}" style="width:100%;height:100%;'
               f'object-fit:cover;"/>' if src else '')
            + "</div>"
        )

    def _shot_block(self, i, shot: Shot):
        vis = i == 0
        layers = "".join(
            self._layer_div(n, shot.art.get(n), vis)
            for n in ("bg", "mid", "fg")
        )
        # one #camera rig PER SHOT: no cross-shot transform leakage,
        # settle() becomes unnecessary, seeks stay correct.
        return (
            f'<div class="shot" id="shot-{i}" '
            f'style="position:absolute;inset:0;opacity:{1 if vis else 0};">'
            f'<div id="camera-{i}" style="position:absolute;inset:0;">'
            f"{layers}</div></div>"
        )

    def write(self, path):
        shots_html = "".join(
            self._shot_block(i, s) for i, s in enumerate(self.shots)
        )
        # Timeline: per-shot camera verbs + cross-dissolves.
        # NOTE: camera.py verbs address "#camera"; this engine scopes
        # them per shot by string-replacing "#camera" with "#camera-{i}".
        tl_lines = []
        for i, s in enumerate(self.shots):
            verb, kw = s.camera
            kw_str = ", ".join(
                f"{k}={repr(v)}" for k, v in kw.items())
            tl_lines.append(
                f"    // shot {i}: {s.why}")
            tl_lines.append(
                f"    cam_{verb}(tl, {s.start}, {s.dur}, "
                f"scope='#camera-{i}', {kw_str})")
            if i > 0:
                # 0.4s cross-dissolve at the boundary
                tl_lines.append(
                    f"    tl.to('#shot-{i-1}', {{opacity: 0, "
                    f"duration: 0.4, ease: 'sine.inOut'}}, {s.start});")
                tl_lines.append(
                    f"    tl.to('#shot-{i}', {{opacity: 1, "
                    f"duration: 0.4, ease: 'sine.inOut'}}, {s.start});")
        tl_body = "\n".join(tl_lines)

        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html,body {{ margin:0; padding:0; background:{self.bg}; }}
  #stage {{ position:relative; width:{W}px; height:{H}px;
            overflow:hidden; background:{self.bg}; }}
</style></head>
<body>
<div id="stage"
     data-composition-id="main" data-width="{W}" data-height="{H}"
     data-duration="{self.duration}">
{shots_html}
</div>
<script src="{GSAP_CDN_FALLBACK}"></script>
<script>
// Scoped camera verbs: same math as camera.py, #camera -> scope.
function _tween(tl, scope, vars, at) {{
  tl.to(scope, Object.assign({{}}, vars, {{duration: vars._dur}}), at);
}}
function cam_zoom_in(tl, at, dur, scope, mag) {{
  tl.to(scope, {{scale: mag || 1.35, transformOrigin: "50% 50%",
    duration: dur, ease: "sine.inOut"}}, at);
}}
function cam_zoom_out(tl, at, dur, scope) {{
  tl.to(scope, {{scale: 1.0, transformOrigin: "50% 50%",
    duration: dur, ease: "sine.inOut"}}, at);
}}
function cam_pan(tl, at, dur, scope, dx, dy) {{
  tl.to(scope, {{x: dx || 120, y: dy || 0,
    duration: dur, ease: "sine.inOut"}}, at);
}}
function cam_parallax(tl, at, dur, scope, dx) {{
  dx = dx || 120;
  [[".layer-bg",0.3],[".layer-mid",0.6],[".layer-fg",1.0]].forEach(function(p) {{
    tl.to(scope + " " + p[0], {{x: -dx*p[1],
      duration: dur, ease: "sine.inOut"}}, at);
  }});
}}
function cam_push_through(tl, at, dur, scope) {{
  var half = dur/2, fg = scope + " .layer-fg";
  tl.to(fg, {{scale: 3.2, transformOrigin: "50% 50%",
    duration: half, ease: "power2.in"}}, at);
  tl.to(fg, {{opacity: 0, duration: half, ease: "sine.out"}}, at+half);
}}
function cam_hold(tl, at, dur, scope, drift) {{
  drift = drift || 8;
  tl.to(scope, {{x: "+="+drift, y: "+="+(-drift),
    duration: dur, ease: "sine.inOut"}}, at);
}}
(function() {{
  var tl = gsap.timeline();
  // Baked initial states (seek-safe): first shot visible, rest hidden
  // (already inline in HTML); per-shot cam_init applied here at t=0.
{self._init_states()}
{tl_body}
  window.__timelines = {{main: tl}};
}})();
</script>
</body></html>"""
        with open(path, "w") as f:
            f.write(html)
        return path

    def _init_states(self):
        lines = []
        for i, s in enumerate(self.shots):
            for k, v in s.cam_init.items():
                lines.append(
                    f'  tl.set("#camera-{i}", {{{k}: {repr(v)}}}, 0);')
            for layer, st in s.layer_init.items():
                kv = ", ".join(f"{k}: {repr(v)}" for k, v in st.items())
                lines.append(
                    f'  tl.set("#camera-{i} .layer-{layer}", '
                    f"{{{kv}}}, 0);")
        return "\n".join(lines) if lines else "  // no custom initial states"
