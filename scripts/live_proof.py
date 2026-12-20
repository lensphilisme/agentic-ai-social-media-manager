#!/usr/bin/env python3
"""Live-proof helper for the waves 4-10 snapshot push. Dry-run safe.

Default mode is READ-ONLY (GETs only): backend health, gateway pending
count, and the public legal pages. It never posts, retries, or publishes
anything unless you pass the explicit mutating flags below, and even then
only the single Instagram retry you name.

No secrets are embedded or printed. Auth, if needed for post checks, comes
from the environment only:
  LIVE_PROOF_COOKIE   session cookie header value for the app/backend
  LIVE_PROOF_BEARER   bearer token (alternative to the cookie)
Never paste either into chat, a commit, or a shell history you share.

Usage:
  python3 scripts/live_proof.py --dry-run          # print the plan, no network
  python3 scripts/live_proof.py                    # read-only live checks
  python3 scripts/live_proof.py --post-id 4        # + inspect post #4 (read-only)
  python3 scripts/live_proof.py --carousel-post-id 6
  # Mutating, only on the owner's push word and after checking Instagram
  # itself does not already show the post:
  LIVE_PROOF_CONFIRM=retry-post-4 python3 scripts/live_proof.py \
      --retry-post-id 4 --i-understand-this-posts-to-instagram

What this script cannot prove (do these by eye, see
docs/PRE_PUSH_CHECKLIST.md): that the What-If video actually shows a real
visual with audible narration on Sofia's Page/Instagram, and that every
carousel slide carries real body text. Publishing proof / HTTP 200 alone
is NOT a pass.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BACKEND = os.environ.get(
    "LIVE_PROOF_BACKEND", "https://agentic-ai-backend-nffo.onrender.com"
).rstrip("/")
FRONTEND = os.environ.get(
    "LIVE_PROOF_FRONTEND",
    "https://agentic-ai-social-media-manager.vercel.app",
).rstrip("/")


def request(method: str, url: str, *, auth: bool = False, timeout: int = 90):
    headers = {"Accept": "application/json", "User-Agent": "live-proof/1"}
    if auth:
        cookie = os.environ.get("LIVE_PROOF_COOKIE")
        bearer = os.environ.get("LIVE_PROOF_BEARER")
        if cookie:
            headers["Cookie"] = cookie
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, body
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # network, DNS, cold-start timeout, ...
        return None, f"{type(exc).__name__}: {exc}"


def check(label: str, method: str, url: str, *, auth: bool = False) -> bool:
    status, body = request(method, url, auth=auth)
    ok = status is not None and 200 <= status < 300
    print(f"[{'PASS' if ok else 'FAIL'}] {label}: {method} {url} -> {status}")
    if body:
        snippet = body.strip().replace("\n", " ")[:400]
        print(f"       {snippet}")
    return ok


def inspect_post(post_id: str, *, carousel: bool = False) -> bool:
    """Read-only: fetch a post and report status fields / slide body lengths."""
    status, body = request("GET", f"{BACKEND}/posts/{post_id}", auth=True)
    print(f"[{'PASS' if status == 200 else 'FAIL'}] post {post_id}: GET -> {status}")
    if status != 200:
        print("       (401/403 usually means LIVE_PROOF_COOKIE/BEARER is unset "
              "or the session expired; check the post in the app UI instead)")
        print(f"       {body.strip()[:300]}")
        return False
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        print("       non-JSON response; inspect in the app UI")
        return False
    post = data.get("post", data) if isinstance(data, dict) else {}
    for key in ("id", "status", "platform", "platform_post_id",
                "instagram_status", "instagram_post_id", "error",
                "instagram_error", "published_at"):
        if isinstance(post, dict) and key in post:
            print(f"       {key}: {post[key]}")
    if carousel:
        lengths: list[int] = []

        def walk(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    if k in ("body", "text", "caption") and isinstance(v, str):
                        lengths.append(len(v.strip()))
                    else:
                        walk(v)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(post)
        print(f"       slide/body text lengths found: {lengths}")
        print("       PASS only if every slide (cover + end included) has a "
              "real body, not just a title — verify the slide images by eye.")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan only; make no network requests")
    ap.add_argument("--post-id", help="read-only inspect this post (e.g. 4)")
    ap.add_argument("--carousel-post-id",
                    help="read-only inspect this carousel post's slide bodies")
    ap.add_argument("--retry-post-id",
                    help="MUTATING: POST /posts/<id>/retry-instagram")
    ap.add_argument("--i-understand-this-posts-to-instagram",
                    action="store_true",
                    help="required together with --retry-post-id")
    args = ap.parse_args()

    plan = [
        f"GET {BACKEND}/health  (expect status ok, db_ok true, warnings [])",
        f"GET {BACKEND}/internal/gateway/pending-count  (expect {{\"pending\": n}})",
        f"GET {FRONTEND}/privacy, /terms, /data-deletion  (expect 200, logged out)",
        "MANUAL: one What-If video to Sofia — watch it: real visual layer "
        "(not captions-only) + audible edge-tts narration, on Facebook and "
        "Instagram where the owner can see it.",
        "MANUAL: carousel — open every slide image; each slide incl. cover/end "
        "carries real body text, not title-only.",
        "MANUAL: gateway — trigger one generation; pending-count rises then "
        "drains to 0 and the result lands (no stuck pending).",
    ]
    if args.post_id:
        plan.append(f"GET {BACKEND}/posts/{args.post_id}  (read-only status)")
    if args.carousel_post_id:
        plan.append(f"GET {BACKEND}/posts/{args.carousel_post_id}  (slide bodies)")
    if args.retry_post_id:
        plan.append(
            f"MUTATING POST {BACKEND}/posts/{args.retry_post_id}/retry-instagram "
            "(Instagram only; Facebook is never re-sent)")

    print("Live-proof plan:")
    for step in plan:
        print(f"  - {step}")
    if args.dry_run:
        print("\nDry run: no requests made.")
        return 0

    if args.retry_post_id:
        if not args.i_understand_this_posts_to_instagram:
            print("\nRefusing retry: pass "
                  "--i-understand-this-posts-to-instagram as well.")
            return 2
        expected = f"retry-post-{args.retry_post_id}"
        if os.environ.get("LIVE_PROOF_CONFIRM") != expected:
            print(f"\nRefusing retry: set LIVE_PROOF_CONFIRM={expected} "
                  "in the environment (after checking Instagram itself "
                  "does not already show this post).")
            return 2

    results = [
        check("backend health", "GET", f"{BACKEND}/health"),
        check("gateway pending", "GET",
              f"{BACKEND}/internal/gateway/pending-count"),
        check("privacy page", "GET", f"{FRONTEND}/privacy"),
        check("terms page", "GET", f"{FRONTEND}/terms"),
        check("data-deletion page", "GET", f"{FRONTEND}/data-deletion"),
    ]
    if args.post_id:
        results.append(inspect_post(args.post_id))
    if args.carousel_post_id:
        results.append(inspect_post(args.carousel_post_id, carousel=True))
    if args.retry_post_id:
        results.append(check(
            "instagram retry (mutating)", "POST",
            f"{BACKEND}/posts/{args.retry_post_id}/retry-instagram",
            auth=True))
        results.append(inspect_post(args.retry_post_id))

    print("\nRead-only checks:", "all passed" if all(results) else "FAILURES above")
    print("Reminder: health/200s do not prove content. The What-If visual + "
          "narration and the carousel slide bodies must be seen to count.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
