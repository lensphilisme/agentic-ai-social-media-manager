"use client";

import { useEffect, useMemo, useState } from "react";

import { TopBar } from "@/components/TopBar";
import { mediaPreviewUrl, apiGetJson } from "@/lib/api";
import { runJob, type Job } from "@/lib/jobs";
import { JobNotice } from "@/components/JobNotice";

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
  const [job, setJob] = useState<Job | null>(null);

  const selectedAgent = useMemo(() => {
    const id = Number(agentId);
    return agents.find((a) => a.id === id) || null;
  }, [agents, agentId]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const a = await apiGetJson<AgentRow[]>(`/agents?user_id=${userId}`);
        if (cancelled) return;
        setAgents(a);
        if (a[0]) setAgentId(String(a[0].id));
      } catch {
        if (cancelled) return;
        setAgents([]);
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
      const res = await runJob<CaptureResponse>("browser", {
        agent_id: Number(agentId),
        url: url.trim(),
        full_page: fullPage,
      }, setJob);
      setOut(res);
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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[420px_1fr]">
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

            {agents.length === 0 ? (
              <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-warning">
                No agent exists yet — captures are saved under an agent.{" "}
                <a href="/agents/new" className="inline-flex min-h-11 items-center px-1 align-middle underline">Create an agent</a> first.
              </div>
            ) : null}
            {err ? <div role="alert" className="text-sm text-danger">{err}</div> : null}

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
                  Open Screenshot
                </a>
                <div className="overflow-hidden rounded-xl border border-stroke bg-inset-2">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={mediaPreviewUrl(out.media_url)} alt="Capture" className="h-auto w-full" />
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-stroke bg-inset p-4 text-sm text-foreground/70">
                No screenshot yet. Enter a web address above and capture it — the picture will appear here.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

