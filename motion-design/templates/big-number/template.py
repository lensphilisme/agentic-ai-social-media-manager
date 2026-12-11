#!/usr/bin/env python3
"""big-number template engine.

The data punch: white canvas, one GIANT count-up number, a minimal graph
drawing on beneath it, one-line label. HyperFrames + GSAP, 1080x1920, 30fps.

This module is the ENGINE (scene + timeline + audio + build infrastructure).
The visual vocabulary lives in motifs.py as side-effect-free pure functions
returning (svg, js) — importable by any other video (see README "Stacking").

Usage:
    from template import Film
    from motifs import label, giant_numeral, count_up, line_graph
    film = Film("followers", 10.0)
    svg, js = label("a", "FOLLOWERS", 540, 600, t_in=0.3)
    s2, j2 = giant_numeral("a", 100000, 540, 1050, t_in=0.3)
    s3, j3, (ex, ey) = line_graph("a", [12, 18, 26, 34, 45, 57, 70, 84, 100],
                                  t0=1.2, dur=6.0, months=["JAN", "SEP"])
    film.close_scene("s1", svg + s2 + s3)
    film.fade("s1", 0.0, 0.4, 1)
    for stmt in js + j2 + j3:
        film.js(stmt)
    cjs, times, vals = count_up("anum", 100000, t0=1.2, dur=6.0)
    for stmt in cjs:
        film.js(stmt)
    film.build("index.html")
"""
import json
import os
import subprocess
try:
    from motifs import BG
except ImportError:  # imported as templates.big_number.template
    from templates.big_number.motifs import BG

W, H = 1080, 1920


class Film:
    def __init__(self, title, duration):
        self.title = title
        self.duration = duration
        self._js = []
        self._html = []
        self._sfx = []  # (time, wav_path, peak_dbfs)

    # ---------- low-level ----------
    def js(self, s):
        self._js.append(s)

    # ---------- scenes ----------
    def close_scene(self, sid, inner_svg):
        self._html.append(
            f'<div class="scene" id="{sid}" style="opacity:0">'
            f'<svg width="1080" height="1920" viewBox="0 0 1080 1920">'
            f'{inner_svg}</svg></div>')

    def fade(self, sid, t0, t1, to):
        self.js(f'tl.to("#{sid}", {{opacity: {to}, duration: {t1-t0:.2f}, '
                f'ease: "sine.inOut"}}, {t0});')

    # ---------- audio (sparse, subtle, real recordings only) ----------
    def sfx_at(self, time, wav_path, peak_dbfs):
        """Place a real SFX recording at `time`, calibrated so its true
        peak hits peak_dbfs (absolute calibration — see mix_audio)."""
        self._sfx.append((time, wav_path, peak_dbfs))

    def write_sfx_plan(self, path):
        json.dump([{"t": t, "wav": w, "peak_dbfs": p}
                   for t, w, p in sorted(self._sfx)],
                  open(path, "w"), indent=1)
        print(f"{path}: {len(self._sfx)} sfx events")

    @staticmethod
    def mix_audio(plan_path, silent_mp4, out_mp4, duration,
                 file_peaks_db=None):
        """Mux the SFX plan onto a silent render.

        Each event is delayed to its film time and gain-staged so its peak
        hits the planned peak_dbfs (ABSOLUTE levels, not loudnorm: on a
        near-silent bed, loudnorm to -16 LUFS would apply ~+18 dB of gain
        and destroy the subtlety — ticks would stop being ticks). The mix
        is verified true-peak <= -1.5 dBTP. file_peaks_db maps wav basenames
        to measured true peaks (dBTP); defaults come from the sfx-kit
        metadata when available.
        """
        plan = json.load(open(plan_path))
        if file_peaks_db is None:
            file_peaks_db = {}
            try:
                with open("/home/hatch/workspace/studio-assets/sfx-kit/"
                          "metadata.jsonl") as f:
                    for line in f:
                        r = json.loads(line)
                        file_peaks_db[r["file_name"].split("/")[-1]] = \
                            r["true_peak_dbtp"]
            except OSError:
                pass
        inputs, filt, amix = [], [], []
        for i, ev in enumerate(plan):
            peak = file_peaks_db.get(
                os.path.basename(ev["wav"]), -6.0)
            gain = 10 ** ((ev["peak_dbfs"] - peak) / 20)
            inputs += ["-i", ev["wav"]]
            ms = int(round(ev["t"] * 1000))
            filt.append(f"[{i+1}:a]aresample=48000,adelay={ms}|{ms},"
                        f"volume={gain:.4f}[s{i}]")
            amix.append(f"[s{i}]")
        n = len(plan)
        filt.append(f"[0:a]{''.join(amix)}amix=inputs={n+1}:normalize=0:"
                    f"duration=first[mix]")
        mix = silent_mp4 + ".mix.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error",
             "-f", "lavfi", "-i", f"aevalsrc=0:d={duration}:s=48000",
             *inputs, "-filter_complex", ";".join(filt), "-map", "[mix]",
             "-c:a", "pcm_s16le", "-ar", "48000", mix],
            check=True)
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", mix,
             "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
            capture_output=True, text=True, check=True)
        tps = [float(l.split("Peak:")[1].split()[0])
               for l in (r.stderr + r.stdout).splitlines()
               if "Peak:" in l and "TARGET" not in l]
        tp = max(tps) if tps else -99.0
        print(f"mix true peak: {tp:.1f} dBTP")
        assert tp <= -1.5, f"true peak {tp} exceeds -1.5 dBTP"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", silent_mp4, "-i", mix,
             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
             "-shortest", out_mp4],
            check=True)
        os.remove(mix)
        print(f"{out_mp4}: muxed ({n} sfx, peak {tp:.1f} dBTP)")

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
        print(f"{out_html}: {len(self._js)} timeline statements")
