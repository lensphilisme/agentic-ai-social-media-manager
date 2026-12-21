"""Unified free TTS for video templates: Kokoro -> edge-tts -> honest error.

Why this exists: Kokoro is a separate microservice
(``services/kokoro-tts/``) and ``KOKORO_BASE_URL`` is unset in prod, so
every narration path used to fail there. edge-tts is free, in-process,
and needs no key (it calls Microsoft's Edge read-aloud endpoint), so it
is the fallback that makes video templates work with zero extra
services and zero paid providers.

Provider selection (``TTS_PROVIDER`` / ``settings.tts_provider``):

- ``auto`` (default): Kokoro when ``KOKORO_BASE_URL`` is set (or an
  explicit ``kokoro_base_url`` is passed); if Kokoro is unset or fails,
  fall back to edge-tts when the package is installed.
- ``kokoro``: Kokoro only — never silently switch voices.
- ``edge``: edge-tts only.
- ``none``: narration disabled — a clear error, never silence.

Output format: callers pass ``narration.wav`` and downstream ffmpeg /
Whisper steps expect WAV, so edge-tts MP3 is converted to 24 kHz mono
PCM WAV via ffmpeg. If the caller asks for ``.mp3``, MP3 is written
directly. Kokoro is asked for the matching ``response_format``.

Every failure is a :class:`TTSError` (a ``RuntimeError``, matching the
old ``_kokoro_speak`` contract) naming each provider tried and why it
failed. Nothing here ever returns silent or placeholder audio, and no
secret is ever logged (the Kokoro URL is operator config, as before).
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from config.settings import settings

log = logging.getLogger(__name__)

PROVIDERS = ("auto", "kokoro", "edge", "none")

#: Attempts per provider before falling through / giving up. Bounded so
#: a dead service cannot hang a render; backoff between attempts.
MAX_ATTEMPTS = 2
_RETRY_BACKOFF_S = 1.0

#: Kokoro voice id -> closest free edge-tts voice. Unknown Kokoro ids
#: fall back by prefix (af_/am_/bf_/bm_); an id that already looks like
#: an edge voice (``en-US-AriaNeural``) passes through unchanged.
EDGE_VOICE_MAP: dict[str, str] = {
    "af_heart": "en-US-AriaNeural",
    "af_bella": "en-US-JennyNeural",
    "af_nicole": "en-US-AnaNeural",
    "af_sarah": "en-US-AriaNeural",
    "af_sky": "en-US-JennyNeural",
    "am_adam": "en-US-ChristopherNeural",
    "am_michael": "en-US-EricNeural",
    "am_eric": "en-US-EricNeural",
    "am_liam": "en-US-GuyNeural",
    "bf_emma": "en-GB-SoniaNeural",
    "bf_isabella": "en-GB-LibbyNeural",
    "bm_george": "en-GB-RyanNeural",
    "bm_lewis": "en-GB-ThomasNeural",
}
_EDGE_PREFIX_FALLBACK = {
    "af_": "en-US-AriaNeural",
    "am_": "en-US-ChristopherNeural",
    "bf_": "en-GB-SoniaNeural",
    "bm_": "en-GB-RyanNeural",
}
DEFAULT_EDGE_VOICE = "en-US-AriaNeural"


class TTSError(RuntimeError):
    """Narration could not be synthesised by any allowed provider."""


def edge_voice_for(voice: str | None) -> str:
    """Map a Kokoro voice id to an edge-tts voice (pass-through if edge)."""
    v = (voice or "").strip()
    if not v:
        return DEFAULT_EDGE_VOICE
    if v in EDGE_VOICE_MAP:
        return EDGE_VOICE_MAP[v]
    if "Neural" in v:  # already an edge-tts voice id
        return v
    for prefix, edge_voice in _EDGE_PREFIX_FALLBACK.items():
        if v.startswith(prefix):
            return edge_voice
    return DEFAULT_EDGE_VOICE


def configured_provider(provider: str | None = None) -> str:
    """Resolve + validate the provider setting (honest error on typos)."""
    raw = provider if provider is not None else getattr(settings, "tts_provider", "auto")
    value = str(raw or "auto").strip().lower()
    if value not in PROVIDERS:
        raise TTSError(
            f"Unknown TTS_PROVIDER {raw!r}. Valid values: "
            f"{', '.join(PROVIDERS)}. No narration was generated."
        )
    return value


def edge_available() -> bool:
    """True when the free edge-tts package is importable."""
    return importlib.util.find_spec("edge_tts") is not None


def _kokoro_base(kokoro_base_url: str | None = None) -> str:
    return (kokoro_base_url or settings.kokoro_base_url or "").strip().rstrip("/")


def tts_available(kokoro_base_url: str | None = None,
                  provider: str | None = None) -> bool:
    """Cheap pre-flight: could narration plausibly succeed right now?

    Used by render gates so they fail fast with a setup message instead
    of after script/visual work. ``auto`` is available when Kokoro is
    configured OR edge-tts is installed.
    """
    try:
        mode = configured_provider(provider)
    except TTSError:
        return False
    if mode == "none":
        return False
    if mode == "kokoro":
        return bool(_kokoro_base(kokoro_base_url))
    if mode == "edge":
        return edge_available()
    return bool(_kokoro_base(kokoro_base_url)) or edge_available()


def _timeout(timeout_s: float | None) -> float:
    if timeout_s is not None:
        return max(1.0, float(timeout_s))
    return max(1.0, float(getattr(settings, "tts_timeout_s", 120) or 120))


# ---------------------------------------------------------------------------
# Provider implementations (one attempt each; retries live in speak())
# ---------------------------------------------------------------------------

def _kokoro_once(text: str, out_path: Path, *, voice: str, base: str,
                 timeout_s: float) -> Path:
    fmt = "mp3" if out_path.suffix.lower() == ".mp3" else "wav"
    payload = json.dumps(
        {"model": "kokoro", "input": text, "voice": voice,
         "response_format": fmt}
    ).encode()
    req = urllib.request.Request(
        f"{base}/v1/audio/speech", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            audio = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode(errors="replace")
        raise TTSError(f"Kokoro TTS failed (HTTP {exc.code}): {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise TTSError(f"Could not reach Kokoro TTS at {base}: {reason}") from exc
    if not audio:
        raise TTSError("Kokoro TTS returned empty audio.")
    out_path.write_bytes(audio)
    return out_path


def _convert_mp3_to_wav(mp3_path: Path, out_path: Path) -> Path:
    """Normalise edge-tts MP3 to the WAV every caller expects."""
    if shutil.which("ffmpeg") is None:
        raise TTSError(
            "edge-tts produced MP3 but ffmpeg is not installed to convert "
            "it to the WAV the video pipeline expects."
        )
    result = subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp3_path),
         "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(out_path)],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0 or not out_path.exists() \
            or out_path.stat().st_size == 0:
        raise TTSError(
            "ffmpeg failed converting edge-tts MP3 to WAV: "
            f"{(result.stderr or '').strip()[-500:]}"
        )
    return out_path


def _trust_operator_ca() -> None:
    """Add SSL_CERT_FILE's CA bundle to edge-tts' TLS context.

    edge-tts hardcodes ``ssl=SSL_CTX`` (certifi) in ws_connect, which
    overrides any connector, and aiohttp ignores SSL_CERT_FILE — so
    behind a TLS-intercepting egress proxy (operator CA bundle in
    SSL_CERT_FILE) narration failed CERTIFICATE_VERIFY_FAILED while
    every other client worked (Wave 106 local render). Additive only:
    certifi roots stay trusted; no SSL_CERT_FILE (prod) -> no-op.
    """
    ca_bundle = (os.environ.get("SSL_CERT_FILE") or "").strip()
    if not ca_bundle or not Path(ca_bundle).is_file():
        return
    try:
        from edge_tts import network
    except ImportError:
        return
    context = getattr(network, "SSL_CTX", None)
    if context is not None:
        context.load_verify_locations(cafile=ca_bundle)


async def _edge_synthesise(text: str, edge_voice: str, mp3_path: Path,
                           timeout_s: float) -> None:
    import edge_tts  # local import: optional dependency, checked by caller

    # Honour a standard egress proxy when the operator configured one
    # (aiohttp ignores env proxies by default). No proxy in prod.
    proxy = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
             or None)
    _trust_operator_ca()
    communicate = edge_tts.Communicate(
        text, edge_voice, proxy=proxy,
        connect_timeout=min(15, int(timeout_s)),
        receive_timeout=min(60, int(timeout_s)),
        max_retries=1,  # outer speak() owns the bounded retry policy
    )
    await asyncio.wait_for(communicate.save(str(mp3_path)), timeout=timeout_s)


def _edge_once(text: str, out_path: Path, *, voice: str,
               timeout_s: float) -> Path:
    if not edge_available():
        raise TTSError(
            "edge-tts is not installed (pip install edge-tts) — the free "
            "fallback voice is unavailable."
        )
    edge_voice = edge_voice_for(voice)
    with tempfile.TemporaryDirectory(prefix="edge-tts-") as tmp:
        mp3_path = Path(tmp) / "narration.mp3"
        coro = _edge_synthesise(text, edge_voice, mp3_path, timeout_s)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(coro)
        else:
            # Called from async code: run the synthesis on its own loop
            # in a thread instead of nesting asyncio.run.
            error: list[BaseException] = []

            def _run() -> None:
                try:
                    asyncio.run(coro)
                except BaseException as exc:  # noqa: BLE001 - re-raised below
                    error.append(exc)

            thread = threading.Thread(target=_run, daemon=True)
            thread.start()
            thread.join(timeout=timeout_s + 30)
            if thread.is_alive():
                raise TTSError(
                    f"edge-tts timed out after {timeout_s:.0f}s "
                    f"(voice {edge_voice})."
                )
            if error:
                raise error[0]
        if not mp3_path.exists() or mp3_path.stat().st_size == 0:
            raise TTSError(
                f"edge-tts returned empty audio (voice {edge_voice})."
            )
        if out_path.suffix.lower() == ".mp3":
            shutil.copyfile(mp3_path, out_path)
            return out_path
        return _convert_mp3_to_wav(mp3_path, out_path)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def speak(text: str, out_path: str | Path, *, voice: str = "af_heart",
          kokoro_base_url: str | None = None,
          provider: str | None = None,
          timeout_s: float | None = None) -> Path:
    """Synthesise narration for ``text`` into ``out_path`` (WAV or MP3).

    Provider chain per ``TTS_PROVIDER`` (see module docstring). Raises
    :class:`TTSError` naming every provider tried when none succeeds —
    never silent/placeholder audio.
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("TTS needs non-empty narration text.")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mode = configured_provider(provider)
    timeout = _timeout(timeout_s)
    base = _kokoro_base(kokoro_base_url)

    if mode == "none":
        raise TTSError(
            "Narration is disabled (TTS_PROVIDER=none). Set "
            "TTS_PROVIDER=auto for the free Kokoro/edge-tts chain. "
            "No narration was generated."
        )

    # Ordered (name, callable) chain for this mode.
    chain: list[tuple[str, object]] = []
    if mode in ("auto", "kokoro"):
        if base:
            chain.append(("kokoro", lambda: _kokoro_once(
                text, out_path, voice=voice, base=base, timeout_s=timeout)))
        elif mode == "kokoro":
            raise TTSError(
                "TTS_PROVIDER=kokoro but Kokoro TTS is not configured. "
                "Start the kokoro-tts microservice (services/kokoro-tts/) "
                "and set KOKORO_BASE_URL, e.g. http://127.0.0.1:8880, or "
                "set TTS_PROVIDER=auto to use the free edge-tts fallback. "
                "No narration was generated."
            )
    if mode in ("auto", "edge"):
        chain.append(("edge", lambda: _edge_once(
            text, out_path, voice=voice, timeout_s=timeout)))
    if not chain:  # auto with no Kokoro and (edge always appended) — defensive
        raise TTSError(
            "No voice service available: Kokoro TTS is not configured "
            "(set KOKORO_BASE_URL) and edge-tts is not installed. "
            "No narration was generated."
        )

    failures: list[str] = []
    for name, attempt_fn in chain:
        last_exc: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                result = attempt_fn()  # type: ignore[operator]
                if not out_path.exists() or out_path.stat().st_size == 0:
                    raise TTSError(f"{name} TTS produced no audio file.")
                if failures:
                    log.warning(
                        "TTS provider %s succeeded after fallback (%s)",
                        name, "; ".join(failures))
                return result
            except Exception as exc:  # noqa: BLE001 - chain must fall through
                last_exc = exc
                log.warning("TTS provider %s attempt %d/%d failed: %s: %s",
                            name, attempt, MAX_ATTEMPTS,
                            type(exc).__name__, exc)
                if attempt < MAX_ATTEMPTS:
                    time.sleep(_RETRY_BACKOFF_S)
        # Some exceptions (e.g. asyncio.TimeoutError) stringify empty —
        # always name the type so the error is never blank.
        failures.append(
            f"{name}: {type(last_exc).__name__}: {last_exc}".rstrip(": "))
    # No partial file may masquerade as narration downstream.
    if out_path.exists() and out_path.stat().st_size == 0:
        out_path.unlink(missing_ok=True)
    raise TTSError(
        "Narration failed on every allowed voice provider — "
        + "; ".join(failures)
        + ". Kokoro needs KOKORO_BASE_URL pointing at services/kokoro-tts/; "
          "edge-tts is free and needs only outbound HTTPS. "
          "No narration was generated."
    )


# ---------------------------------------------------------------------------
# Estimated caption timings (Whisper-unavailable fallback)
# ---------------------------------------------------------------------------

def estimated_word_timings(text: str, duration: float):
    """Proportional estimated word timings over ``duration`` seconds.

    Fallback for when faster-whisper is unavailable or returns no words:
    each word's span is proportional to its length (plus a small fixed
    per-word gap weight), so long words get more screen time than
    "a"/"the" — better than an even split. These are ESTIMATES and
    callers must label them as such (``timing_source="estimated"``);
    probability is 0.0 because nothing was measured.
    """
    from backend.captions.models import Segment, Transcript, Word

    words = (text or "").split()
    duration = max(0.0, float(duration or 0.0))
    if not words or duration <= 0:
        return Transcript(language="en", duration=duration, segments=[],
                          words=[], text=(text or "").strip())
    weights = [len(w) + 1.0 for w in words]  # +1 ≈ inter-word gap
    total = sum(weights)
    timed: list[Word] = []
    cursor = 0.0
    for word, weight in zip(words, weights):
        span = duration * weight / total
        timed.append(Word(text=word, start=round(cursor, 3),
                          end=round(min(duration, cursor + span), 3),
                          probability=0.0))
        cursor += span
    timed[-1].end = round(duration, 3)
    segment = Segment(id=0, start=0.0, end=round(duration, 3),
                      text=" ".join(words), words=timed)
    return Transcript(language="en", duration=duration, segments=[segment],
                      words=timed, text=" ".join(words))
