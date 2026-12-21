"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { fetchNotifications } from "@/lib/notifications";
import { normalizeOpsFeed } from "@/lib/ops-ux";
import { bool, droppedNote, isRec, str } from "@/lib/api-shape";

type AlertItem = {
  id: string;
  kind: string;
  status: string;
  label: string;
  detail: string;
  page_name?: string | null;
  agent_name?: string | null;
};

type AiSettings = {
  provider: string;
  saved_key_active: boolean;
  env_provider: string;
  env_keys_configured: Record<string, boolean>;
};

type AttentionRow = {
  key: string;
  tone: "danger" | "warning";
  title: string;
  detail: string;
  href: string;
  action: string;
  /** Wave 28 inline fix: alert ids behind this row (dismiss in place)
   * and/or a one-click endpoint that actually addresses it. */
  alertIds?: string[];
  fix?: { label: string; endpoint: string; done: string };
};

/** Mirror of the backend's provider_configured check, from public fields. */
function cleanAiSettings(raw: unknown): AiSettings | null {
  if (!isRec(raw)) return null;
  const envKeys: Record<string, boolean> = {};
  if (isRec(raw.env_keys_configured)) {
    for (const [k, v] of Object.entries(raw.env_keys_configured)) envKeys[k] = bool(v);
  }
  return {
    provider: str(raw.provider, "env", 50),
    saved_key_active: bool(raw.saved_key_active),
    env_provider: str(raw.env_provider, "", 50),
    env_keys_configured: envKeys,
  };
}

function aiConfigured(settings: AiSettings): boolean {
  if (settings.provider === "muse") return true;
  if (settings.provider !== "env") {
    return settings.saved_key_active || Boolean(settings.env_keys_configured[settings.provider]);
  }
  if (settings.env_provider === "muse") return true;
  return Object.values(settings.env_keys_configured).some(Boolean);
}

function plural(count: number, one: string, many: string): string {
  return count === 1 ? one : many;
}

/**
 * Dashboard "needs attention" strip. Everything here comes from data the
 * app already tracks — delivery alerts (failed/overdue posts, failed
 * replies, stuck generation, Page access rejected, stalled automation),
 * unread notifications (daily quota, Instagram cross-post failures),
 * pending approvals from the overview, and whether an AI provider is
 * actually set up. When nothing is wrong it says so calmly in one line.
 */
export function NeedsAttention({
  pendingApprovals,
  pendingComments,
  hasPagesOrAgents,
}: {
  pendingApprovals: number;
  pendingComments: number;
  hasPagesOrAgents: boolean;
}) {
  const [rows, setRows] = useState<AttentionRow[] | null>(null);
  const [dropped, setDropped] = useState(0);
  const [checkFailed, setCheckFailed] = useState(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [actionError, setActionError] = useState("");

  const load = useCallback(async () => {
    const [alerts, notifications, ai, gateway] = await Promise.allSettled([
      apiGetJson<unknown>("/operations/alerts?unacknowledged_only=true&limit=50&summary=true"),
      fetchNotifications(true, 50),
      apiGetJson<unknown>("/account/ai-settings"),
      apiGetJson<unknown>("/gateway/health"),
    ]);
    // Wave 69: a malformed alerts payload is a failed check, never
    // an "all clear"; bad rows inside a good payload drop + count.
    const alertFeed = alerts.status === "fulfilled" ? normalizeOpsFeed(alerts.value) : null;
    if ((alerts.status === "rejected" || alertFeed?.malformed)
      && notifications.status === "rejected") {
      setCheckFailed(true);
      setRows(null);
      return;
    }
    const items: AlertItem[] = alertFeed && !alertFeed.malformed ? alertFeed.items : [];
    const notes = notifications.status === "fulfilled" ? notifications.value.items : [];
    setDropped((alertFeed?.dropped ?? 0)
      + (notifications.status === "fulfilled" ? notifications.value.dropped ?? 0 : 0));
    const out: AttentionRow[] = [];
    const byKind = (kind: string, statuses?: string[]) =>
      items.filter((i) => i.kind === kind && (!statuses || statuses.includes(i.status)));
    const where = (list: AlertItem[]) => {
      const names = [...new Set(list.map((i) => i.page_name || i.agent_name).filter(Boolean))];
      return names.length ? ` (${names.slice(0, 3).join(", ")}${names.length > 3 ? "…" : ""})` : "";
    };

    const reconnect = byKind("credential");
    if (reconnect.length) {
      out.push({
        key: "reconnect", tone: "danger",
        title: `${reconnect.length} ${plural(reconnect.length, "Page needs", "Pages need")} reconnecting${where(reconnect)}`,
        detail: "Facebook rejected the access, so posting and comment sync are paused for it.",
        href: "/pages", action: "Reconnect", alertIds: reconnect.map((i) => i.id),
      });
    }
    const failedPosts = byKind("post", ["failed", "uncertain"]);
    if (failedPosts.length) {
      out.push({
        key: "failed-posts", tone: "danger",
        title: `${failedPosts.length} ${plural(failedPosts.length, "post", "posts")} did not publish${where(failedPosts)}`,
        detail: "Review what happened and retry or fix the connection.",
        href: "/studio", action: "Review posts", alertIds: failedPosts.map((i) => i.id),
      });
    }
    const overdue = byKind("post", ["overdue"]);
    if (overdue.length) {
      out.push({
        key: "overdue", tone: "warning",
        title: `${overdue.length} scheduled ${plural(overdue.length, "post is", "posts are")} overdue${where(overdue)}`,
        detail: "They should have gone out already. Check approval and the scheduler.",
        href: "/scheduler", action: "Open calendar", alertIds: overdue.map((i) => i.id),
        fix: { label: "Run scheduler now", endpoint: "/scheduler/tick", done: "Scheduler ran — overdue posts were retried." },
      });
    }
    const failedReplies = byKind("reply");
    if (failedReplies.length) {
      out.push({
        key: "failed-replies", tone: "warning",
        title: `${failedReplies.length} comment ${plural(failedReplies.length, "reply", "replies")} did not send${where(failedReplies)}`,
        detail: "Fix the draft and send again from the comments inbox.",
        href: "/comments", action: "Open comments", alertIds: failedReplies.map((i) => i.id),
      });
    }
    const generation = [...byKind("job"), ...byKind("worker")];
    if (generation.length) {
      out.push({
        key: "generation", tone: "warning",
        title: "Content generation needs attention",
        detail: generation[0].detail || "A generation job failed or is stuck.",
        href: "/activity", action: "See activity", alertIds: generation.map((i) => i.id),
      });
    }
    const aiSettings = ai.status === "fulfilled" ? cleanAiSettings(ai.value) : null;
    if (aiSettings && hasPagesOrAgents && !aiConfigured(aiSettings)) {
      out.push({
        key: "ai", tone: "warning",
        title: "No AI provider is set up",
        detail: "Agents cannot create content until a provider is connected in Account.",
        href: "/account?tab=ai", action: "Set up AI",
      });
    }
    // Generation pickup: only surface it when requests are genuinely
    // stuck (stale). Unknown/idle/waiting stay on the account page so
    // the dashboard does not cry wolf; a failed check adds no row
    // because the alerts check above already reports check failures.
    const health = gateway.status === "fulfilled" && isRec(gateway.value)
      && isRec(gateway.value.health) ? gateway.value.health : null;
    if (health && health.status === "stale") {
      out.push({
        key: "gateway-stale", tone: "warning",
        title: "Generation may be paused",
        detail: str(health.message, "Generation requests are waiting too long.", 500),
        href: "/account?tab=ai", action: "Check generation",
      });
    }
    const quota = notes.filter((n) => n.kind === "quota");
    if (quota.length) {
      out.push({
        key: "quota", tone: "warning",
        title: quota[0].title,
        detail: quota[0].body,
        href: "/account?tab=profile", action: "See limits",
      });
    }
    const crosspost = notes.filter((n) => n.kind === "instagram_crosspost_failed");
    if (crosspost.length) {
      out.push({
        key: "crosspost", tone: "warning",
        title: `${crosspost.length} Instagram ${plural(crosspost.length, "copy", "copies")} did not publish`,
        detail: "The Facebook post went out, but the Instagram copy did not.",
        href: "/scheduler", action: "Open calendar",
      });
    }
    if (pendingApprovals > 0) {
      out.push({
        key: "approvals", tone: "warning",
        title: `${pendingApprovals} ${plural(pendingApprovals, "post is", "posts are")} waiting for your approval`,
        detail: "Nothing publishes until you approve it.",
        href: "/studio", action: "Review now",
      });
    }
    if (pendingComments > 0) {
      out.push({
        key: "comments", tone: "warning",
        title: `${pendingComments} ${plural(pendingComments, "comment needs", "comments need")} a reply`,
        detail: "Drafts are waiting in the comments inbox.",
        href: "/comments", action: "Reply",
      });
    }
    setCheckFailed(false);
    setRows(out);
  }, [pendingApprovals, pendingComments, hasPagesOrAgents]);

  async function dismiss(key: string, alertIds: string[]) {
    setBusyKey(key); setNotice(""); setActionError("");
    try {
      await apiPostJson("/operations/alerts/acknowledge-all", { alert_ids: alertIds });
      setNotice("Alert dismissed. The underlying item is unchanged — it will alert again if it recurs.");
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not dismiss that alert.");
    } finally { setBusyKey(null); }
  }

  async function runFix(row: AttentionRow) {
    if (!row.fix) return;
    setBusyKey(row.key); setNotice(""); setActionError("");
    try {
      await apiPostJson(row.fix.endpoint, {});
      setNotice(row.fix.done);
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "That fix did not run. Try again.");
    } finally { setBusyKey(null); }
  }

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  if (checkFailed) {
    return (
      <section aria-label="Needs attention" className="panel flex flex-wrap items-center justify-between gap-3">
        <p role="alert" className="text-sm text-warning">
          Could not check for problems just now — this does not mean everything is fine.
        </p>
        <button type="button" className="action" onClick={() => { setCheckFailed(false); setRows(null); void load(); }}>Check again</button>
      </section>
    );
  }
  if (rows === null) {
    return (
      <section aria-label="Needs attention" className="panel">
        <p role="status" className="text-sm text-muted">Checking for anything that needs attention…</p>
      </section>
    );
  }
  if (!rows.length) {
    return (
      <section aria-label="Needs attention" className="panel">
        {dropped > 0 ? (
          <p role="alert" className="text-sm text-warning">
            {droppedNote(dropped, "alert")}{" "}
            <button type="button" className="underline" onClick={() => void load()}>Try again</button>
          </p>
        ) : (
          <p role="status" className="text-sm text-success">All clear — nothing needs your attention right now.</p>
        )}
      </section>
    );
  }
  const allAlertIds = [...new Set(rows.flatMap((r) => r.alertIds ?? []))];
  return (
    <section aria-label="Needs attention" className="panel space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Needs attention</h2>
        {allAlertIds.length > 1 ? (
          <button type="button" className="action min-h-11" disabled={busyKey !== null}
            onClick={() => void dismiss("all", allAlertIds)}>
            {busyKey === "all" ? "Dismissing…" : `Dismiss all ${allAlertIds.length} alerts`}
          </button>
        ) : null}
      </div>
      {dropped > 0 ? <p role="alert" className="text-sm text-warning">{droppedNote(dropped, "alert")}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {actionError ? <p role="alert" className="text-sm text-danger">{actionError}</p> : null}
      <ul className="space-y-2">
        {rows.map((row) => (
          <li
            key={row.key}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-stroke bg-inset px-3 py-2"
          >
            <div className="min-w-0 flex-1">
              <p className={`break-words text-sm font-medium ${row.tone === "danger" ? "text-danger" : "text-warning"}`}>
                {row.title}
              </p>
              <p className="mt-0.5 break-words text-sm text-muted">{row.detail}</p>
            </div>
            <span className="flex shrink-0 flex-wrap gap-2">
              {row.fix ? (
                <button type="button" className="action action-primary min-h-11" disabled={busyKey !== null}
                  onClick={() => void runFix(row)}>
                  {busyKey === row.key ? "Working…" : row.fix.label}
                </button>
              ) : null}
              <Link href={row.href} className="action min-h-11">{row.action}</Link>
              {row.alertIds?.length ? (
                <button type="button" className="action min-h-11" disabled={busyKey !== null}
                  aria-label={`Dismiss alert: ${row.title}`}
                  onClick={() => void dismiss(row.key, row.alertIds ?? [])}>
                  {busyKey === row.key ? "Dismissing…" : "Dismiss"}
                </button>
              ) : null}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
