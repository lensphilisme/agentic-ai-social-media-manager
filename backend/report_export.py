"""Wave 8: email-ready weekly report export (download only, no SMTP).

Renders the existing measured-only ``wave4.weekly_report`` dict as a
self-contained HTML file (inline styles, no external assets, no scripts
— safe to attach or paste into an email client) and a plain-text
version with a Subject line. Unmeasured data stays labelled as
unmeasured; nothing is zero-filled or invented here either.
"""
from __future__ import annotations

import html


def report_subject(report: dict) -> str:
    return (f"Weekly report — {report['week_start']} to {report['week_end']} "
            f"({report['timezone']})")


def report_filename(report: dict, extension: str) -> str:
    return f"weekly-report-{report['week_start']}.{extension}"


def render_text_email(report: dict) -> str:
    """Plain-text email-ready version: Subject header + copy text."""
    return f"Subject: {report_subject(report)}\n\n{report['copy_text']}\n"


def _esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def render_html_email(report: dict) -> str:
    eng = report["engagement"]
    measured = report["posts_measured"]
    if measured:
        engagement_line = (
            f"{eng['likes']} likes · {eng['comments']} comments · "
            f"{eng['shares']} shares · {eng['impressions']} impressions · "
            f"{eng['engagement_points']} engagement points "
            f"(measured posts only)")
    else:
        engagement_line = ("Not measured yet for this week's posts — "
                           "no engagement numbers to report.")
    avg = report.get("avg_engagement_points")
    avg_line = (f"{avg:.1f} average engagement points per measured post"
                if avg is not None else "Average: not measured yet")
    top = report.get("top_post")
    if top:
        top_html = (
            f"<p>{_esc(top['snippet'] or '(no text)')}</p>"
            f"<p>{_esc(top.get('agent_name') or '')}"
            f"{' · ' if top.get('agent_name') and top.get('page_name') else ''}"
            f"{_esc(top.get('page_name') or '')}</p>"
            f"<p>{top['engagement_points']} points · {top['likes']} likes · "
            f"{top['comments']} comments · {top['shares']} shares · "
            f"{top['impressions']} impressions</p>")
    elif report["posts_published"]:
        top_html = "<p>None of this week's posts are measured yet, so no top post is claimed.</p>"
    else:
        top_html = "<p>Nothing published this week.</p>"
    delta = report["followers"]["total_delta"]
    followers_line = (
        f"{'+' if delta and delta > 0 else ''}{delta} this week "
        f"(across {report['followers'].get('pages_measured', 0)} measured Page(s))"
        if delta is not None
        else "No baseline sample yet, so no follower delta to report.")
    ig = report.get("instagram") or {}
    ig_html = ""
    if ig.get("posts_crossposted"):
        if ig.get("measured") and ig.get("totals"):
            totals = ig["totals"]
            parts = " · ".join(
                f"{totals[m]} {m}" for m in ("reach", "likes", "comments", "shares", "saved")
                if totals.get(m) is not None)
            ig_html = (f"<h2>Instagram</h2><p>{ig['posts_crossposted']} post(s) "
                       f"cross-posted, {ig.get('posts_measured', 0)} measured"
                       f"{' — ' + _esc(parts) + ' (measured posts only)' if parts else ''}.</p>")
        else:
            ig_html = (f"<h2>Instagram</h2><p>{ig['posts_crossposted']} post(s) "
                       "cross-posted; Instagram engagement is not measured yet, "
                       "so no Instagram numbers are reported.</p>")
    queue_items = "".join(
        f"<li>{_esc((item['scheduled_time'] or '')[:16].replace('T', ' '))} UTC · "
        f"{_esc(item['snippet'])}</li>"
        for item in report.get("next_week_queue", [])[:10])
    truncated = ""
    if report.get("posts_truncated") or report.get("pages_truncated"):
        truncated = ("<p><strong>Note:</strong> this workspace published more "
                     "than the report cap this week; totals cover the first "
                     "1,000 published posts / 50 Pages only.</p>")
    if report.get("queue_truncated"):
        truncated += (f"<p><strong>Note:</strong> only the first "
                      f"{len(report.get('next_week_queue', []))} of "
                      f"{report['next_week_scheduled']} scheduled post(s) "
                      "are listed above.</p>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{_esc(report_subject(report))}</title></head>
<body style="margin:0;padding:24px;background:#f6f7f9;font-family:Arial,Helvetica,sans-serif;color:#17202a">
<div style="max-width:640px;margin:0 auto;background:#ffffff;border:1px solid #dfe3e8;border-radius:12px;padding:28px">
<h1 style="font-size:22px;margin:0 0 4px">Weekly report</h1>
<p style="margin:0 0 20px;color:#5b6770">{_esc(report['week_start'])} to {_esc(report['week_end'])} ({_esc(report['timezone'])})</p>
<table role="presentation" cellpadding="0" cellspacing="0" style="width:100%;border-collapse:collapse">
<tr><td style="padding:8px 0;border-bottom:1px solid #eef1f4">Posts published</td>
<td style="padding:8px 0;border-bottom:1px solid #eef1f4;text-align:right"><strong>{report['posts_published']}</strong> ({measured} measured)</td></tr>
<tr><td style="padding:8px 0;border-bottom:1px solid #eef1f4">Engagement</td>
<td style="padding:8px 0;border-bottom:1px solid #eef1f4;text-align:right">{_esc(engagement_line)}</td></tr>
<tr><td style="padding:8px 0;border-bottom:1px solid #eef1f4">Average</td>
<td style="padding:8px 0;border-bottom:1px solid #eef1f4;text-align:right">{_esc(avg_line)}</td></tr>
<tr><td style="padding:8px 0">Follower change</td>
<td style="padding:8px 0;text-align:right">{_esc(followers_line)}</td></tr>
</table>
<h2 style="font-size:17px;margin:24px 0 8px">Top post</h2>
{top_html}
{ig_html}
<h2 style="font-size:17px;margin:24px 0 8px">Next week</h2>
<p>{report['next_week_scheduled']} scheduled · {report['drafts_waiting']} draft(s) waiting</p>
{'<ul>' + queue_items + '</ul>' if queue_items else ''}
{truncated}
<p style="margin-top:24px;color:#5b6770;font-size:13px">Measured data only — posts without an analytics snapshot are labelled unmeasured, never counted as zero. Exported from Agentic AI Social Media Manager; no email was sent by the app.</p>
</div></body></html>
"""
