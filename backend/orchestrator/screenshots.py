"""Phase 2 — screenshot posts (first-class viral pattern).

People screenshot a comment, repost it with their own caption, and it goes
viral. This module captures the snapshot; the caption is the influencer's
own words and is judged by the normal judge gate before anything is posted.

Safety rules (enforced here, not just documented):
- Only capture a URL the user supplied (the API endpoint is user-initiated)
  or content from the influencer's own connected pages.
- Only http(s) URLs. ``file://`` is allowed ONLY for local fixtures in
  tests/dev (a local HTML file rendered for a test) — the API endpoint
  rejects it.
- Private-network hosts are rejected (no localhost / RFC1918 / link-local
  capture from the API): a screenshot URL must point at the public internet.
  SSRF (WAVE 2A): the URL is validated with
  ``backend.security.http.public_destination`` (DNS-aware, standard ports
  only) and Chromium never fetches directly — every document, redirect
  and subresource is routed through the DNS-pinned ``safe_get`` transport
  (same interception as ``backend/browser_automation``), JavaScript is
  disabled, and websockets are closed. Redirect-to-private and private
  subresources are aborted by that transport.
- Login walls are refused, never screenshotted around: if the page clearly
  demands sign-in, capture raises RuntimeError. Never a fake image.

Capture honesty (P2): element-aware capture tries to screenshot the post
element itself (``article`` / tweet / post selectors) so the handle +
timestamp stay in the frame; it falls back to a viewport screenshot when
no post element is found. Whether the handle/timestamp are actually
visible is BEST-EFFORT — there is no OCR check here; the UI shows the
preview so the user confirms handle + timestamp are visible before
posting. ``capture_post_screenshot`` reports which method was used.
"""
from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from urllib.parse import urlparse

from backend.security.http import public_destination, safe_get

# Selectors for "the post itself" on the platforms we capture from, most
# specific first. The first visible match wins; anything else falls back
# to a viewport screenshot. These are best-effort: platform markup drifts,
# so a miss degrades to the viewport path, never to a fabricated image.
POST_ELEMENT_SELECTORS = (
    '[data-testid="tweet"]',  # X post
    'article[data-testid="tweet"]',
    'article[role="article"]',  # Facebook / generic post
    "article",
    '[data-testid="post"]',
    ".userContent",  # Facebook classic post body
    '[role="main"] article',
)

# Strong login-wall signals (page text, lowercased). Only the explicit
# "sign in to continue / log in to view" family counts — a page that
# merely contains the words "log in" in a header link is NOT a wall.
LOGIN_WALL_PATTERNS = (
    "log in to continue",
    "log in to view",
    "sign in to continue",
    "sign in to view",
    "log in to see",
    "sign in to see",
    "you must log in",
    "you must sign in",
    "login to continue",
    "this content isn't available",
    "this content is not available",
    "this page isn't available",
)


def looks_login_walled(page_text: str, title: str = "") -> bool:
    """Best-effort login-wall detector over fetched page text (pure function).

    True when the page text carries an explicit sign-in-to-continue
    message. Deliberately narrow: a nav "Log in" link alone does not
    count, so public posts on pages with a login link are not refused.
    """
    text = f"{title or ''}\n{page_text or ''}".lower()
    return any(p in text for p in LOGIN_WALL_PATTERNS)

_BLOCKED_HOST_RE = re.compile(r"^(localhost|.*\.local|.*\.localhost)$", re.IGNORECASE)


def _is_private_host(host: str) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host or _BLOCKED_HOST_RE.match(host):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return False  # a DNS name: only the literal-IP case is checked here


def validate_screenshot_url(url: str, *, allow_file: bool = False) -> str:
    """Validate a screenshot URL. Returns the cleaned URL or raises ValueError."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("Screenshot URL is required")
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme == "file":
        if not allow_file:
            raise ValueError("file:// URLs are only allowed in local tests, not via the API")
        return cleaned
    if scheme not in {"http", "https"}:
        raise ValueError("Screenshot URL must be http(s)")
    host = parsed.hostname or ""
    if _is_private_host(host):
        raise ValueError("Screenshot URL must point at a public host (no localhost/private networks)")
    # Fragments never reach the server; drop before destination checks
    # (public_destination rejects them).
    cleaned = cleaned.split("#", 1)[0]
    try:
        public_destination(cleaned)
    except RuntimeError as exc:
        raise ValueError(
            "Screenshot URL must point at a public host "
            f"(no localhost/private networks): {exc}"
        ) from exc
    return cleaned


def _new_capture_page(browser, *, url: str, width: int, height: int,
                      allow_file: bool):
    """Page in a JS-off context whose HTTP traffic is SSRF-intercepted.

    Mirrors backend.browser_automation.playwright_capture: Chromium must
    not resolve untrusted hosts itself, so every GET (document, redirect
    hop, subresource) is fetched via safe_get — which re-validates each
    destination as public and pins DNS — and fulfilled back. Anything
    safe_get rejects (private, redirect-to-private, oversize) is aborted.
    JavaScript stays off (also blocks WebRTC-style side channels);
    captures show the server-rendered page. Local file:// fixtures
    (explicit allow_file opt-in, tests only) skip interception.
    """
    context = browser.new_context(
        viewport={"width": width, "height": height},
        service_workers="block", java_script_enabled=False)
    if not (allow_file and url.lower().startswith("file:")):
        def fetch_public(route):
            try:
                if route.request.method != "GET":
                    route.abort()
                    return
                response = safe_get(route.request.url, timeout=10,
                                    max_bytes=8 * 1024 * 1024)
                headers = {k: v for k, v in response.headers.items()
                           if k.lower() not in {"content-encoding",
                                                "content-length",
                                                "transfer-encoding",
                                                "connection"}}
                route.fulfill(status=response.status_code, headers=headers,
                              body=response.content)
            except Exception:
                route.abort()

        # Context routing also covers popups and frames.
        context.route("**/*", fetch_public)
        context.route_web_socket("**/*", lambda ws: ws.close())
    return context.new_page()


def capture_screenshot(
    *,
    url: str,
    output_path: str | Path,
    width: int = 1080,
    height: int = 1350,
    timeout_ms: int = 30_000,
    allow_file: bool = False,
) -> Path:
    """Capture a full-page screenshot of ``url`` to ``output_path`` (PNG).

    Uses Playwright Chromium (headless). Raises RuntimeError with a clear
    message if Playwright/Chromium is unavailable — never a fake image.
    """
    url = validate_screenshot_url(url, allow_file=allow_file)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Screenshot capture needs Playwright (pip install playwright + "
            "playwright install chromium); it is not installed"
        ) from exc
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = _new_capture_page(browser, url=url, width=width, height=height,
                                 allow_file=allow_file)
                page.goto(url, timeout=timeout_ms, wait_until="networkidle")
                page.screenshot(path=str(out), full_page=True)
            finally:
                browser.close()
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Screenshot capture failed for {url}: {exc}") from exc
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"Screenshot capture produced no file for {url}")
    return out


def capture_post_screenshot(
    *,
    url: str,
    output_path: str | Path,
    width: int = 1080,
    height: int = 1350,
    timeout_ms: int = 30_000,
    allow_file: bool = False,
) -> tuple[Path, dict]:
    """Element-aware capture of a public post for a screenshot-repost.

    Tries to screenshot the post element itself (see
    ``POST_ELEMENT_SELECTORS``) so the handle + timestamp stay in the
    frame and browser chrome / sidebars / unrelated feed items are cut
    out. Falls back to a viewport screenshot when no post element is
    found. Raises RuntimeError (never a fake image) when the URL is
    unreachable, requires login, or Playwright/Chromium is unavailable.

    Returns ``(path, report)`` where report records ``method``
    ("element" | "viewport"), the ``selector`` used (if any), and the
    honesty note that handle/timestamp visibility is best-effort with
    no OCR guarantee — the UI preview is where the user confirms it.
    """
    url = validate_screenshot_url(url, allow_file=allow_file)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Screenshot capture needs Playwright (pip install playwright + "
            "playwright install chromium); it is not installed"
        ) from exc
    report: dict = {
        "url": url,
        "method": "viewport",
        "selector": None,
        "handle_timestamp_visible": "best-effort — no OCR check; confirm in the preview",
    }
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = _new_capture_page(browser, url=url, width=width, height=height,
                                 allow_file=allow_file)
                page.goto(url, timeout=timeout_ms, wait_until="networkidle")
                try:
                    body_text = page.content()
                except Exception:
                    body_text = ""
                try:
                    title = page.title()
                except Exception:
                    title = ""
                if looks_login_walled(body_text, title):
                    raise RuntimeError(
                        f"Screenshot capture refused for {url}: the page "
                        "requires login — only public posts can be reposted"
                    )
                captured = False
                for selector in POST_ELEMENT_SELECTORS:
                    try:
                        locator = page.locator(selector).first
                        if locator.is_visible(timeout=2000):
                            locator.screenshot(path=str(out))
                            report["method"] = "element"
                            report["selector"] = selector
                            captured = True
                            break
                    except Exception:
                        continue
                if not captured:
                    page.screenshot(path=str(out), full_page=False)
            finally:
                browser.close()
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Screenshot capture failed for {url}: {exc}") from exc
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"Screenshot capture produced no file for {url}")
    return out, report
