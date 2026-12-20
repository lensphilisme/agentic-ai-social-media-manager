"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { apiDeleteJson, apiGetJson, apiPostJson } from "@/lib/api";

type Part = {
  part_number: number;
  title: string;
  body: string;
  status: string;
  post_id: number | null;
  scheduled_time: string | null;
  published_time: string | null;
};
type Series = {
  id: number;
  agent_id: number | null;
  title: string;
  brief: string;
  status: string;
  part_count: number;
  cadence_hours: number;
  start_at: string | null;
  parts: Part[];
  published_count: number;
  scheduled_count: number;
};
type AgentRow = { id: number; name: string };
type SeriesTemplate = {
  id: string;
  label: string;
  description: string;
  part_count: number;
  cadence_hours: number;
  parts: { part_number: number; title: string; prompt: string }[];
};

const STATUS_LABELS: Record<string, string> = {
  planned: "Planned",
  scheduled: "Scheduled",
  in_progress: "Publishing",
  completed: "Completed",
  canceled: "Canceled",
  published: "Published",
  failed: "Failed",
};

function when(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString();
}

/**
 * Wave 6 content series planner: plan an N-part series once, write each
 * part, and schedule them staggered by a cadence. Parts become ordinary
 * scheduled posts (visible in Scheduler/Calendar); status here mirrors
 * those posts, so it never claims a part published that did not.
 */
export default function SeriesPage() {
  const [series, setSeries] = useState<Series[]>([]);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  const [title, setTitle] = useState("");
  const [brief, setBrief] = useState("");
  const [agentId, setAgentId] = useState("");
  const [partCount, setPartCount] = useState(3);
  const [cadenceHours, setCadenceHours] = useState(24);
  const [startAt, setStartAt] = useState("");
  const [scheduleNow, setScheduleNow] = useState(true);
  const [partTitles, setPartTitles] = useState<string[]>(["", "", ""]);
  const [partBodies, setPartBodies] = useState<string[]>(["", "", ""]);
  const [templates, setTemplates] = useState<SeriesTemplate[]>([]);
  const [templateId, setTemplateId] = useState("");
  const [applyChoice, setApplyChoice] = useState<Record<number, string>>({});
  const selectedTemplate = templates.find((t) => t.id === templateId) || null;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiGetJson<{ series: Series[] }>("/series");
      setSeries(data.series || []);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your series.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);
  useEffect(() => {
    let cancelled = false;
    apiGetJson<{ templates: SeriesTemplate[] }>("/series/templates")
      .then((data) => { if (!cancelled) setTemplates(data.templates || []); })
      .catch(() => { if (!cancelled) setTemplates([]); });
    apiGetJson<AgentRow[]>("/agents?user_id=1")
      .then((rows) => {
        if (cancelled) return;
        setAgents(rows || []);
        setAgentId((prev) => prev || (rows?.[0] ? String(rows[0].id) : ""));
      })
      .catch(() => { if (!cancelled) setAgents([]); });
    return () => { cancelled = true; };
  }, []);

  function resizeParts(count: number) {
    // Hand-changing the part count leaves the preset structure behind.
    setTemplateId("");
    const next = Math.max(2, Math.min(30, count || 2));
    setPartCount(next);
    setPartTitles((prev) => Array.from({ length: next }, (_, i) => prev[i] || ""));
    setPartBodies((prev) => Array.from({ length: next }, (_, i) => prev[i] || ""));
  }

  function pickTemplate(id: string) {
    setTemplateId(id);
    const template = templates.find((t) => t.id === id);
    if (!template) return;
    // Preset defines the structure: part count, cadence, titles.
    // Bodies already typed are kept by part number; prompts are
    // guidance shown under each part, never posted as text.
    setPartCount(template.part_count);
    setCadenceHours(template.cadence_hours);
    setPartTitles(template.parts.map((part) => part.title));
    setPartBodies((prev) =>
      Array.from({ length: template.part_count }, (_, i) => prev[i] || ""));
  }

  const applyTemplate = (s: Series) => run(`apply-${s.id}`, async () => {
    const choice = applyChoice[s.id] || templates[0]?.id || "";
    if (!choice) throw new Error("Pick a template first.");
    const template = templates.find((t) => t.id === choice);
    const data = await apiPostJson<{ series: Series }>(
      `/series/${s.id}/apply-template`, { template_id: choice });
    return `Applied “${template?.label || choice}” to “${data.series.title}” — ${data.series.part_count} parts, every ${data.series.cadence_hours}h. Written part text was kept.`;
  });

  async function run(label: string, action: () => Promise<string>) {
    setBusy(label); setError(""); setNotice("");
    try {
      setNotice(await action());
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work. Try again.");
    } finally {
      setBusy("");
    }
  }

  const create = () => run("create", async () => {
    if (!title.trim()) throw new Error("Give the series a title.");
    if (scheduleNow && partBodies.some((b) => !b.trim())) {
      throw new Error("Write every part before scheduling — empty parts are never posted. Or untick “Schedule parts” to save the plan first.");
    }
    const data = await apiPostJson<{ series: Series }>("/series", {
      title: title.trim(),
      brief: brief.trim(),
      agent_id: agentId ? Number(agentId) : null,
      part_count: partCount,
      cadence_hours: cadenceHours,
      start_at: startAt ? new Date(startAt).toISOString() : null,
      parts: partTitles.map((t, i) => ({ title: t.trim(), body: partBodies[i] || "" })),
      schedule: scheduleNow,
      template_id: templateId || null,
    });
    setTitle(""); setBrief(""); setTemplateId("");
    setPartTitles(Array.from({ length: partCount }, () => ""));
    setPartBodies(Array.from({ length: partCount }, () => ""));
    return scheduleNow
      ? `“${data.series.title}” scheduled — ${data.series.scheduled_count} part(s) staggered every ${cadenceHours}h. See them in the Scheduler.`
      : `“${data.series.title}” saved as a plan. Schedule it when the parts are ready.`;
  });

  const schedule = (s: Series) => run(`schedule-${s.id}`, async () => {
    const data = await apiPostJson<{ scheduled: unknown[] }>(`/series/${s.id}/schedule`, {});
    return data.scheduled.length
      ? `Scheduled ${data.scheduled.length} part(s) of “${s.title}”.`
      : `Nothing left to schedule in “${s.title}”.`;
  });

  const cancel = (s: Series) => run(`cancel-${s.id}`, async () => {
    const data = await apiPostJson<{ canceled_posts: number }>(`/series/${s.id}/cancel`, {});
    return `Canceled “${s.title}” (${data.canceled_posts} scheduled post(s) canceled; published parts stay live).`;
  });

  const remove = (s: Series) => run(`delete-${s.id}`, async () => {
    await apiDeleteJson(`/series/${s.id}`);
    return `Deleted “${s.title}”.`;
  });

  return (
    <div className="space-y-5">
      <TopBar title="Series" />
      <p className="max-w-3xl text-sm text-muted">
        Plan a multi-part series once — “5 boiler mistakes”, a 3-part story —
        write each part, and schedule them staggered. Each part becomes a
        normal scheduled post for the agent&apos;s Page, labelled
        “Part n/N”, and shows in the <Link href="/scheduler" className="underline">Scheduler</Link>.
      </p>

      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}

      <section className="panel space-y-3" aria-label="Plan a series">
        <h2 className="font-semibold">Plan a series</h2>
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="min-w-0 flex-[2] text-xs text-muted">
            Series title
            <input className="field mt-1 min-h-11" value={title} maxLength={300}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. 5 mistakes killing your boiler efficiency" />
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Agent
            <select className="field mt-1 min-h-11" value={agentId}
              onChange={(e) => setAgentId(e.target.value)}>
              {agents.length === 0 ? <option value="">No agents yet</option> : null}
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </label>
        </div>
        <label className="block text-xs text-muted">
          Brief (what the series is about — for your reference)
          <textarea className="field mt-1 min-h-11" rows={2} maxLength={10000}
            value={brief} onChange={(e) => setBrief(e.target.value)} />
        </label>
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="min-w-0 flex-1 text-xs text-muted">
            Parts (2–30)
            <input className="field mt-1 min-h-11" type="number" min={2} max={30}
              value={partCount} onChange={(e) => resizeParts(Number(e.target.value))} />
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Every (hours between parts)
            <input className="field mt-1 min-h-11" type="number" min={1} max={720}
              value={cadenceHours}
              onChange={(e) => setCadenceHours(Math.max(1, Math.min(720, Number(e.target.value) || 24)))} />
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            First part at (blank = in 1 hour)
            <input className="field mt-1 min-h-11" type="datetime-local"
              value={startAt} onChange={(e) => setStartAt(e.target.value)} />
          </label>
        </div>

        <label className="block text-xs text-muted">
          Start from a template (optional)
          <select className="field mt-1 min-h-11" value={templateId}
            onChange={(e) => pickTemplate(e.target.value)}>
            <option value="">No template — custom structure</option>
            {templates.map((t) => (
              <option key={t.id} value={t.id}>{t.label} · every {t.cadence_hours}h</option>
            ))}
          </select>
        </label>
        {selectedTemplate ? (
          <p className="text-xs text-muted">
            {selectedTemplate.description} Part titles and prompts are filled in
            below — write each part in your own words; prompts are guidance and
            are never posted.
          </p>
        ) : null}

        <div className="space-y-3">
          {partBodies.map((body, i) => (
            <div key={i} className="space-y-2 rounded-lg border border-stroke p-3">
              <label className="block text-xs text-muted">
                Part {i + 1} title (optional)
                <input className="field mt-1 min-h-11" maxLength={300}
                  value={partTitles[i] || ""}
                  onChange={(e) => setPartTitles((prev) =>
                    prev.map((t, j) => (j === i ? e.target.value : t)))}
                  placeholder={`Part ${i + 1}`} />
              </label>
              {selectedTemplate?.parts[i] ? (
                <p className="text-xs text-muted">{selectedTemplate.parts[i].prompt}</p>
              ) : null}
              <label className="block text-xs text-muted">
                Part {i + 1} text
                <textarea className="field mt-1 min-h-11" rows={3} maxLength={20000}
                  value={body}
                  onChange={(e) => setPartBodies((prev) =>
                    prev.map((b, j) => (j === i ? e.target.value : b)))}
                  placeholder="Write this part exactly as it should post…" />
              </label>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex min-h-11 items-center gap-2 text-sm text-muted">
            <input type="checkbox" checked={scheduleNow}
              onChange={(e) => setScheduleNow(e.target.checked)} />
            Schedule parts now (approves them for posting)
          </label>
          <button type="button" className="action action-primary min-h-11"
            disabled={busy === "create"} onClick={() => void create()}>
            {busy === "create" ? "Saving…" : scheduleNow ? "Create + schedule series" : "Save plan"}
          </button>
        </div>
        {agents.length === 0 ? (
          <p className="text-xs text-warning">
            No agents yet — <Link href="/agents/new" className="underline">create an agent</Link> to schedule a series.
          </p>
        ) : null}
      </section>

      <p className="text-xs text-muted" role="status">
        {loading ? "Loading series…" : `${series.length} series`}
      </p>
      {!loading && series.length === 0 ? (
        <div className="panel text-sm text-muted">No series yet. Plan your first one above.</div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {series.map((s) => (
          <article key={s.id} className="panel flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <span className="status-pill">{STATUS_LABELS[s.status] || s.status}</span>
              <span className="status-pill">{s.published_count}/{s.part_count} published</span>
              <span className="status-pill">every {s.cadence_hours}h</span>
            </div>
            <h2 className="break-words font-semibold leading-snug">{s.title}</h2>
            {s.brief ? <p className="whitespace-pre-line break-words text-sm text-muted">{s.brief.slice(0, 300)}</p> : null}
            <ol className="space-y-1.5 text-sm">
              {s.parts.map((part) => (
                <li key={part.part_number} className="flex min-w-0 flex-wrap items-baseline gap-x-2">
                  <span className="status-pill">{STATUS_LABELS[part.status] || part.status}</span>
                  <span className="min-w-0 break-words">
                    Part {part.part_number}: {part.title || part.body.slice(0, 60) || "(not written yet)"}
                  </span>
                  <span className="text-xs text-muted">
                    {part.status === "published" ? when(part.published_time) : when(part.scheduled_time)}
                  </span>
                </li>
              ))}
            </ol>
            {s.status === "planned" && templates.length > 0 &&
             s.parts.every((part) => !part.post_id) ? (
              <div className="flex flex-wrap items-end gap-2 pt-1">
                <label className="min-w-0 flex-1 text-xs text-muted">
                  Apply a template (keeps written text)
                  <select className="field mt-1 min-h-11 w-full"
                    value={applyChoice[s.id] || templates[0].id}
                    onChange={(e) => setApplyChoice((prev) =>
                      ({ ...prev, [s.id]: e.target.value }))}>
                    {templates.map((t) => (
                      <option key={t.id} value={t.id}>{t.label}</option>
                    ))}
                  </select>
                </label>
                <button type="button" className="action min-h-11"
                  disabled={Boolean(busy)} onClick={() => void applyTemplate(s)}>
                  {busy === `apply-${s.id}` ? "Applying…" : "Apply template"}
                </button>
              </div>
            ) : null}
            <div className="mt-auto flex flex-wrap gap-2 pt-2">
              {s.status === "planned" || s.status === "in_progress" ? (
                <button type="button" className="action action-primary min-h-11"
                  disabled={Boolean(busy)} onClick={() => void schedule(s)}>
                  Schedule remaining parts
                </button>
              ) : null}
              {s.status !== "canceled" && s.status !== "completed" ? (
                <button type="button" className="action min-h-11"
                  disabled={Boolean(busy)} onClick={() => void cancel(s)}>Cancel series</button>
              ) : null}
              <button type="button" className="action min-h-11"
                disabled={Boolean(busy)} onClick={() => void remove(s)}>Delete</button>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
