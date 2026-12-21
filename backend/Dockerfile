FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
# What-If 3D code renderer (backend/video_pipeline/threejs/): vendored
# Three.js text files + the Playwright Chromium installed below — no
# npm install, no extra image layer. THREEJS_VISUALS=0 disables it at
# runtime (falls back to gateway image -> local motion art).
ENV THREEJS_VISUALS=1

COPY backend/requirements.lock /app/requirements.lock
RUN --mount=type=cache,target=/root/.cache/pip pip install -r /app/requirements.lock
# fonts-noto-core: libass/Chromium fallback so Arabic/Hebrew burned
# captions and motion text shape instead of tofu (bundled caption
# faces are Latin-only; emoji are stripped before burn). Wave 11:
# the same package's Noto Sans Arabic/Hebrew faces are discovered
# at runtime by render_common for per-run RTL Pillow cards — font
# binaries are never bundled or downloaded (text-only push); if
# they are absent the cards strip RTL honestly instead of tofu.
# Motion-design render family (motion-design/): node for HyperFrames
# (HTML+GSAP -> MP4 via npx) + ffmpeg for mux/loudnorm/ffprobe. Node 22 LTS
# via NodeSource — Debian bookworm's apt nodejs is 18, too old for
# HyperFrames 0.8.217. ffmpeg is also what the video pipeline shells out
# to; it was previously only present on dev machines, not in this image.
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates ffmpeg fonts-noto-core fonts-noto-cjk \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* \
    && node --version && ffmpeg -version | head -1 \
    && (ls /usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf \
          /usr/share/fonts/truetype/noto/NotoSansHebrew-Regular.ttf \
        || echo "WARNING: Noto Arabic/Hebrew not found — RTL Pillow cards will strip RTL text (see docs/RTL-TEXT.md)")
# Pre-download the rembg u2net model (~176 MB) so the first cutout render
# online is not a runtime network fetch. Best-effort: it only runs once
# rembg is in requirements.lock (refresh the lock with the documented
# `uv pip compile` command first) — until then it prints a warning and the
# build continues; the model then downloads on first use instead.
RUN python -c "from rembg import new_session; new_session('u2net'); print('u2net model ready')" \
    || echo "WARNING: u2net pre-download skipped — rembg not in requirements.lock yet (refresh the lock, then rebuild)"
ARG INSTALL_CAPTURE_BROWSER=true
RUN if [ "$INSTALL_CAPTURE_BROWSER" = true ]; then python -m playwright install --with-deps chromium; fi \
    && rm -rf /var/lib/apt/lists/*

COPY backend /app/backend
COPY config /app/config
# data/ carries the niche bank (data/niches/bank.json) and viral bank the
# backend loads at request time — without it /niches 500s in production.
COPY data /app/data
COPY motion-design /app/motion-design
COPY facebook-mcp-server/*.py /app/facebook-mcp-server/

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home app \
    && mkdir -p /app/media /app/beat /home/app/.cache \
    && chown -R app:app /app /home/app

ENV HOME=/home/app
USER app

EXPOSE 8000

CMD ["uvicorn", "backend.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
