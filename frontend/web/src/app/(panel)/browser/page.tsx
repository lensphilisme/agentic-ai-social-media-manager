"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";

import { TopBar } from "@/components/TopBar";
import { mediaPreviewUrl, apiGetJson } from "@/lib/api";
import { runJob, type Job } from "@/lib/jobs";
import { JobNotice } from "@/components/JobNotice";
import { EmptyState } from "@/components/EmptyState";
import { cleanRows, droppedNote, idNum, isRec, str } from "@/lib/api-shape";

type AgentRow = { id: number; name: string; page_id: number };

type CaptureResponse = {
  agent_id: number;
  url: string;
  media_url: string;
  rel_path: string;
};

export default function BrowserCapturePage() {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [agentId, setAgentId] = useState<string>("");

  const [url, setUrl] = useState<string>("");
  const [fullPage, setFullPage] = useState(true);
  const [loading, setLoading] = useState(false);
  const [out, setOut] = useState<CaptureResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [dropped, setDropped] = useState(0);
  const [job, setJob] = useState<Job | null>(null);

  const selectedAgent = useMemo(() => {
    const id = Number(agentId);
    return agents.find((a) => a.id === id) || null;
  }, [agents, agentId]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const raw: unknown = await apiGetJson(`/agents?user_id=${userId}&summary=true`);
        if (cancelled) return;
        if (!Array.isArray(raw)) {
          throw new Error("Agents could not be loaded — try again in a moment.");
        }
        const cleaned = cleanRows<AgentRow>(raw, (row) => {
          const id = idNum(row.id);
          const name = str(row.name, "", 200);
          if (id === null || !name) return null;
          return { id, name, page_id: idNum(row.page_id) ?? 0 };
        }, (a) => a.id);
        setDropped(cleaned.dropped);
        setAgents(cleaned.rows);
        if (cleaned.rows[0]) setAgentId(String(cleaned.rows[0].id));
      } catch (e) {
        if (cancelled) return;
        setAgents([]);
        // Honest failure, not a misleading "No agents yet".
        setErr(e instanceof Error ? e.message : "Agents could not be loaded — try again in a moment.");
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [userId]);

  async function capture() {
    setErr(null);
    setOut(null);
    if (!agentId) {
      setErr("Select an agent first.");
      return;
    }
    if (!url.trim()) {
      setErr("URL is required.");
      return;
    }
    setLoading(true);
    try {
      const raw: unknown = await runJob("browser", {
        agent_id: Number(agentId),
        url: url.trim(),
        full_page: fullPage,
      }, setJob);
      // Wave 70: a finished job with a malformed result must not
      // render an object URL or a broken "screenshot".
      const mediaUrl = isRec(raw) ? str(raw.media_url, "", 2048) : "";
      if (!isRec(raw) || !mediaUrl) {
        throw new Error("The capture finished, but its result could not be read. Try capturing again.");
      }
      setOut({
        agent_id: idNum(raw.agent_id) ?? Number(agentId),
        url: str(raw.url, url.trim(), 2048),
        media_url: mediaUrl,
        rel_path: str(raw.rel_path, "", 1000),
      });
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Capture failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-7">
      <TopBar title="Browser Capture" />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <div className="rounded-2xl border border-stroke bg-surface p-5">
          <div className="text-sm text-muted">Capture Settings</div>
          <div className="mt-4 space-y-3">
            <label className="block text-xs text-muted">
              Agent
              <select
                value={agentId}
                onChange={(e) => setAgentId(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              >
                {agents.length ? (
                  agents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} (#{a.id})
                    </option>
                  ))
                ) : (
                  <option value="">No agents yet</option>
                )}
              </select>
            </label>

            <label className="block text-xs text-muted">
              URL
              <input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                placeholder="https://example.com — paste the page to capture"
              />
            </label>

            <label className="flex items-center gap-2 text-xs text-foreground/70">
              <input
                type="checkbox"
                checked={fullPage}
                onChange={(e) => setFullPage(e.target.checked)}
                className="h-4 w-4 rounded border-stroke-2 bg-inset"
              />
              Full page screenshot
            </label>

            {agents.length === 0 && !err ? (
              <div className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] px-3 py-2 text-sm text-warning">
                No agent exists yet — captures are saved under an agent.{" "}
                <Link href="/agents/new" className="inline-flex min-h-11 items-center px-1 align-middle underline">Create an agent</Link> first.
              </div>
            ) : null}
            {err ? <div role="alert" className="text-sm text-danger">{err}</div> : null}
            {dropped > 0 ? <div role="status" className="text-sm text-warning">{droppedNote(dropped, "agent record")}</div> : null}

            <button
              type="button"
              onClick={capture}
              disabled={loading || agents.length === 0 || !url.trim()}
              title={agents.length === 0 ? "Create an agent first" : !url.trim() ? "Enter a URL to capture" : undefined}
              className={[
                "w-full rounded-xl px-4 py-2 text-sm font-medium transition",
                "border border-stroke bg-surface hover:bg-surface-2",
                loading ? "opacity-70" : "",
              ].join(" ")}
            >
              {loading ? "Capturing..." : "Capture Screenshot"}
            </button>

            <JobNotice job={job} />
          </div>
        </div>

        <div className="rounded-2xl border border-stroke bg-surface p-5">
          <div className="text-sm text-muted">Result</div>
          <div className="mt-4">
            {out ? (
              <div className="space-y-3">
                <div className="text-sm text-foreground/75">
                  Agent: <span className="text-foreground">{selectedAgent?.name || out.agent_id}</span>
                </div>
                <div className="truncate text-xs text-muted">{out.url}</div>
                <a
                  href={mediaPreviewUrl(out.media_url)}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center justify-center rounded-xl border border-stroke bg-surface px-4 py-2 text-sm font-medium transition hover:bg-surface-2"
                >
                  Open Screenshot <span className="sr-only">(opens in a new tab)</span>
                </a>
                <div className="overflow-hidden rounded-xl border border-stroke bg-inset-2">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img loading="lazy" decoding="async" src={mediaPreviewUrl(out.media_url)} alt={`Screenshot captured from ${out.url}`} className="h-auto w-full" />
                </div>
              </div>
            ) : (
              <EmptyState compact icon="page" title="No screenshot yet" message="Enter a web address above and capture it — the picture will appear here." />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

