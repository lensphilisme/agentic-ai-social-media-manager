"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import type { AgentHealthItem, AgentHealthResponse, AgentQuota } from "@/lib/wave4";
import { useConfirm } from "@/components/FormKitConfirm";
import { QuotaBar } from "@/components/QuotaBar";
import { EmptyState } from "@/components/EmptyState";

const PLAIN_LABEL: Record<AgentHealthItem["plain_status"], string> = {
  healthy: "Healthy",
  idle: "Idle",
  paused: "Paused",
  needs_attention: "Needs attention",
};

function quotaLine(q: AgentQuota): string {
  return `Text ${q.text_used}/${q.text_limit} · Images ${q.image_used}/${q.image_limit} (account-wide today)`;
}

/**
 * Wave 4 agent health: last run, queue depth, failures, Page token
 * status, account quota, next scheduled — with one-click pause /
 * resume / run-now through the existing agent endpoints.
 */
export function AgentHealthDashboard({ zone }: { zone: string }) {
  const [data, setData] = useState<AgentHealthResponse | null>(null);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [notice, setNotice] = useState("");
  const { ask, confirmElement } = useConfirm();

  const load = useCallback(async () => {
    try {
      setData(await apiGetJson<AgentHealthResponse>("/agent-health?summary=true"));
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load agent health.");
    }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  function act(item: AgentHealthItem, action: "pause" | "resume" | "run") {
    if (action === "resume") {
      ask({
        title: `Start ${item.name}?`,
        body: "Reviewed configuration and daily limits will be used, and approved content can publish to Facebook.",
        confirmLabel: "Start agent",
        onConfirm: () => void applyAct(item, action),
      });
      return;
    }
    void applyAct(item, action);
  }

  async function applyAct(item: AgentHealthItem, action: "pause" | "resume" | "run") {
    setBusyId(item.agent_id);
    setNotice("");
    setError("");
    try {
      if (action === "run") {
        await apiPostJson(`/agents/${item.agent_id}/run-cycle`, {});
        setNotice(`${item.name}: run started — watch Activity for progress.`);
      } else {
        await apiPatchJson(`/agents/${item.agent_id}`, {
          status: action === "pause" ? "paused" : "active",
        });
        setNotice(
          action === "pause" ? `${item.name} paused.` : `${item.name} started.`,
        );
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That action failed. Try again.");
    } finally {
      setBusyId(null);
    }
  }

  if (!data && !error) {
    return <p className="text-sm text-muted" aria-live="polite">Loading agent health…</p>;
  }
  return (
    <div className="space-y-4">
      {confirmElement}
      {error ? (
        <div className="panel space-y-3">
          <p role="alert" className="text-sm text-danger">{error}</p>
          <button type="button" className="action" onClick={() => void load()}>
            Try again
          </button>
        </div>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm text-success">{notice}</p>
      ) : null}
      {data ? (
        <>
          <p className="text-sm text-muted">
            {data.summary.agents} agent{data.summary.agents === 1 ? "" : "s"} ·{" "}
            {data.summary.healthy} healthy · {data.summary.idle} idle ·{" "}
            {data.summary.paused} paused · {data.summary.needs_attention} need
            attention · {data.summary.queue_depth} post
            {data.summary.queue_depth === 1 ? "" : "s"} queued. Checked{" "}
            {formatWhen(data.generated_at, zone)}.
          </p>
          <QuotaBar quota={data.quota} />
          {data.agents.length > 1 ? (
            <div role="group" aria-label="Filter agents by health" className="flex flex-wrap gap-1">
              {([
                ["all", `All (${data.summary.agents})`],
                ["needs_attention", `Needs attention (${data.summary.needs_attention})`],
                ["healthy", `Healthy (${data.summary.healthy})`],
                ["idle", `Idle (${data.summary.idle})`],
                ["paused", `Paused (${data.summary.paused})`],
              ] as const).map(([key, label]) => (
                <button key={key} type="button" aria-pressed={statusFilter === key}
                  className={`action min-h-11 ${statusFilter === key ? "action-primary" : ""}`}
                  onClick={() => setStatusFilter(key)}>{label}</button>
              ))}
            </div>
          ) : null}
          {!data.agents.length ? (
            <EmptyState
              icon="agent"
              title="No agents yet"
              message="Create an agent to see its health, queue and last run here."
              ctaHref="/agents/new"
              ctaLabel="Create agent"
            />
          ) : null}
          <div className="grid gap-4 xl:grid-cols-2">
            {[...data.agents]
              .sort((a, b) => Number(b.plain_status === "needs_attention") - Number(a.plain_status === "needs_attention"))
              .filter((item) => statusFilter === "all" || item.plain_status === statusFilter)
              .map((item) => (
              <article key={item.agent_id} className="panel space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="break-words text-lg font-semibold">
                      <Link className="inline-flex min-h-11 items-center underline-offset-2 hover:underline" href={`/agents/${item.agent_id}`}>
                        {item.name}
                      </Link>
                    </h2>
                    <p className="mt-1 text-sm text-muted">{item.plain_detail}</p>
                  </div>
                  <span
                    className={`status-pill ${
                      item.plain_status === "needs_attention"
                        ? "text-danger"
                        : item.plain_status === "healthy"
                          ? "text-success"
                          : ""
                    }`}
                  >
                    {PLAIN_LABEL[item.plain_status]}
                  </span>
                </div>
                <dl className="grid grid-cols-1 gap-3 text-sm min-[420px]:grid-cols-2">
                  <div>
                    <dt className="text-xs text-muted">Last run</dt>
                    <dd>
                      {item.last_run_at
                        ? `${formatWhen(item.last_run_at, zone)}${item.last_run_status ? ` (${item.last_run_status})` : ""}`
                        : "Never"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Queue depth</dt>
                    <dd>
                      {item.queue_depth} ({item.queue.scheduled} scheduled,{" "}
                      {item.queue.queued} queued
                      {item.queue.overdue ? `, ${item.queue.overdue} overdue` : ""})
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Failures</dt>
                    <dd>
                      {item.failures.failed_posts} failed post
                      {item.failures.failed_posts === 1 ? "" : "s"} ·{" "}
                      {item.failures.failed_runs_7d} failed run
                      {item.failures.failed_runs_7d === 1 ? "" : "s"} (7 days)
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Page connection</dt>
                    <dd>
                      {item.pages.length
                        ? item.pages
                            .map(
                              (p) =>
                                `${p.name}: ${p.token_status === "connected" ? "connected" : "needs reconnect"}`,
                            )
                            .join(" · ")
                        : "No Page connected"}
                      {item.pages.some((p) => p.token_status === "needs_reconnect") ? (
                        <>
                          {" "}
                          <Link className="underline" href="/pages">
                            Reconnect
                          </Link>
                        </>
                      ) : null}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Quota use</dt>
                    <dd>{quotaLine(data.quota)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Next scheduled</dt>
                    <dd>
                      {item.next_scheduled_post_at
                        ? `Post ${formatWhen(item.next_scheduled_post_at, zone)}`
                        : item.next_posting_slot_at
                          ? `Next posting slot ${formatWhen(item.next_posting_slot_at, zone)}`
                          : "Nothing scheduled"}
                    </dd>
                  </div>
                </dl>
                {item.failures.last_error ? (
                  <p className="break-words text-sm text-danger">
                    Last error: {item.failures.last_error}
                  </p>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  {item.status === "active" ? (
                    <>
                      <button
                        type="button"
                        className="action"
                        disabled={busyId === item.agent_id}
                        onClick={() => void act(item, "run")}
                      >
                        {busyId === item.agent_id ? "Working…" : "Run now"}
                      </button>
                      <button
                        type="button"
                        className="action"
                        disabled={busyId === item.agent_id}
                        onClick={() => void act(item, "pause")}
                      >
                        Pause
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      className="action action-primary"
                      disabled={busyId === item.agent_id}
                      onClick={() => void act(item, "resume")}
                    >
                      {busyId === item.agent_id ? "Working…" : "Resume"}
                    </button>
                  )}
                  <Link className="action" href={`/agents/${item.agent_id}`}>
                    Edit configuration
                  </Link>
                </div>
              </article>
            ))}
          </div>
          {data.agents.length && statusFilter !== "all" &&
           !data.agents.some((item) => item.plain_status === statusFilter) ? (
            <p role="status" className="text-sm text-muted">No agents in this state right now.</p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
