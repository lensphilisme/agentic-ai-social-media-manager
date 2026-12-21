"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { scrollIntoViewSafe } from "@/lib/motion";
import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { apiDeleteJson, apiGetJson, apiPostJson } from "@/lib/api";
import { SearchableSelect } from "@/components/FormKit";
import { DateTimePresets } from "@/components/DateTimePresets";
import { ToastStack, useToasts } from "@/components/FormKitToast";
import { filterSeries, movePart, type SeriesFilter } from "@/lib/studio-speed";
import { plannedSeriesTimes, remainingPartCount } from "@/lib/scheduler-ux";
import { useUrlState } from "@/lib/url-state";
import {
  cleanRows, droppedNote, idNum, isRec, num, numOrNull, str,
} from "@/lib/api-shape";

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

/**
 * Wave 70: series payloads sanitised at the fetch boundary
 * (api-shape contract). Whole payload wrong shape = honest error;
 * bad series/part/template rows drop + count; counts clamped so a
 * string/object part_count can never break progress or the planner.
 */
const clampInt = (v: unknown, min: number, max: number, fallback: number) => {
  const n = num(v, NaN);
  return Number.isFinite(n)
    ? Math.max(min, Math.min(max, Math.floor(n))) : fallback;
};
const optTime = (v: unknown): string | null =>
  typeof v === "string" && v ? v.slice(0, 100) : null;

function cleanSeries(row: Record<string, unknown>): { series: Series; dropped: number } | null {
  const id = idNum(row.id);
  const title = str(row.title, "", 300);
  if (id === null || !title) return null;
  const parts = cleanRows<Part>(row.parts, (part) => {
    const partNumber = clampInt(part.part_number, 1, 999, 0);
    if (!partNumber) return null;
    return {
      part_number: partNumber,
      title: str(part.title, "", 300),
      body: str(part.body, "", 20000),
      status: str(part.status, "planned", 50),
      post_id: idNum(part.post_id),
      scheduled_time: optTime(part.scheduled_time),
      published_time: optTime(part.published_time),
    };
  }, (p) => p.part_number);
  return {
    dropped: parts.dropped,
    series: {
      id, agent_id: idNum(row.agent_id), title,
      brief: str(row.brief, "", 10000),
      status: str(row.status, "planned", 50),
      part_count: clampInt(row.part_count, 0, 999, parts.rows.length),
      cadence_hours: clampInt(row.cadence_hours, 1, 720, 24),
      start_at: optTime(row.start_at),
      parts: parts.rows,
      published_count: clampInt(row.published_count, 0, 999, 0),
      scheduled_count: clampInt(row.scheduled_count, 0, 999, 0),
    },
  };
}

function cleanTemplate(row: Record<string, unknown>): SeriesTemplate | null {
  const id = str(row.id, "", 100);
  const label = str(row.label, "", 200);
  if (!id || !label) return null;
  const parts = cleanRows(row.parts, (part) => ({
    part_number: clampInt(part.part_number, 1, 999, 1),
    title: str(part.title, "", 300),
    prompt: str(part.prompt, "", 2000),
  }), (_p, i) => i);
  const partCount = clampInt(row.part_count, 2, 30, Math.max(2, parts.rows.length));
  return {
    id, label,
    description: str(row.description, "", 2000),
    part_count: partCount,
    cadence_hours: clampInt(row.cadence_hours, 1, 720, 24),
    parts: parts.rows.slice(0, partCount),
  };
}

const countOf = (raw: unknown, key: string): number | null => {
  if (!isRec(raw)) return null;
  const n = numOrNull(raw[key]);
  return n !== null && n >= 0 ? Math.floor(n) : null;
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
  const [dropped, setDropped] = useState(0);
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
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();
  // Wave 29: find a series fast + reuse one as a new plan in one click.
  // Wave 32: per-series schedule controls + server preview.
  const [scheduleStart, setScheduleStart] = useState<Record<number, string>>({});
  const [scheduleCadence, setScheduleCadence] = useState<Record<number, number>>({});
  const [schedulePreview, setSchedulePreview] = useState<Record<number, {
    planned: { part_number: number; scheduled_time: string; conflicts_with: number[] }[];
    conflict_count: number;
  }>>({});
  const [nowMs, setNowMs] = useState(0);
  useEffect(() => {
    const timer = window.setTimeout(() => setNowMs(Date.now()), 0);
    return () => window.clearTimeout(timer);
  }, []);
  const [seriesQuery, setSeriesQuery] = useState("");
  // Wave 60: ?filter= deep link + Back/Forward (default "all" stays
  // param-less so the plain /series link is unchanged).
  const [seriesFilter, setSeriesFilter] = useUrlState<SeriesFilter>(
    "filter", ["all", "planned", "in_progress", "completed", "canceled"], "all",
    { omitWhen: "all" });
  const planRef = useRef<HTMLElement>(null);
  const shownSeries = useMemo(
    () => filterSeries(series, seriesQuery, seriesFilter),
    [series, seriesQuery, seriesFilter],
  );
  const emptyParts = partBodies.filter((b) => !b.trim()).length;
  const selectedTemplate = templates.find((t) => t.id === templateId) || null;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const raw: unknown = await apiGetJson("/series");
      if (!isRec(raw) || !Array.isArray(raw.series)) {
        throw new Error("Your series could not be loaded — try again in a moment.");
      }
      let partsDropped = 0;
      const cleaned = cleanRows(raw.series, (row) => {
        const result = cleanSeries(row);
        if (result) partsDropped += result.dropped;
        return result?.series ?? null;
      }, (s) => s.id);
      setSeries(cleaned.rows);
      setDropped(cleaned.dropped + partsDropped);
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
    apiGetJson<unknown>("/series/templates")
      .then((raw) => {
        if (cancelled) return;
        const cleaned = isRec(raw)
          ? cleanRows(raw.templates, cleanTemplate, (t) => t.id)
          : { rows: [] as SeriesTemplate[], dropped: 1 };
        if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
        setTemplates(cleaned.rows);
      })
      .catch(() => { if (!cancelled) setTemplates([]); });
    apiGetJson<unknown>("/agents?user_id=1&summary=true")
      .then((raw) => {
        if (cancelled) return;
        const cleaned = cleanRows<AgentRow>(raw, (row) => {
          const id = idNum(row.id);
          const name = str(row.name, "", 200);
          if (id === null || !name) return null;
          return { id, name };
        }, (a) => a.id);
        if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
        setAgents(cleaned.rows);
        setAgentId((prev) => prev || (cleaned.rows[0] ? String(cleaned.rows[0].id) : ""));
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
    setPartTitles(Array.from({ length: template.part_count },
      (_, i) => template.parts[i]?.title || ""));
    setPartBodies((prev) =>
      Array.from({ length: template.part_count }, (_, i) => prev[i] || ""));
  }

  const applyTemplate = (s: Series) => run(`apply-${s.id}`, async () => {
    const choice = applyChoice[s.id] || templates[0]?.id || "";
    if (!choice) throw new Error("Pick a template first.");
    const template = templates.find((t) => t.id === choice);
    const raw: unknown = await apiPostJson(
      `/series/${s.id}/apply-template`, { template_id: choice });
    const cleaned = isRec(raw) && isRec(raw.series) ? cleanSeries(raw.series) : null;
    if (!cleaned) {
      throw new Error("That template may have been applied, but the result could not be read. Reload to check the series.");
    }
    return `Applied “${template?.label || choice}” to “${cleaned.series.title}” — ${cleaned.series.part_count} parts, every ${cleaned.series.cadence_hours}h. Written part text was kept.`;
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
    const raw: unknown = await apiPostJson("/series", {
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
    const cleaned = isRec(raw) && isRec(raw.series) ? cleanSeries(raw.series) : null;
    if (!cleaned) {
      // Keep the planner text: creation is unconfirmed.
      throw new Error("That series may have been created, but the result could not be read. Check the list below before creating it again — your text is still in the planner.");
    }
    setTitle(""); setBrief(""); setTemplateId("");
    setPartTitles(Array.from({ length: partCount }, () => ""));
    setPartBodies(Array.from({ length: partCount }, () => ""));
    return scheduleNow
      ? `“${cleaned.series.title}” scheduled — ${cleaned.series.scheduled_count} part(s) staggered every ${cadenceHours}h. See them in the Scheduler.`
      : `“${cleaned.series.title}” saved as a plan. Schedule it when the parts are ready.`;
  });

  const schedulePayload = (s: Series) => ({
    start_at: scheduleStart[s.id]
      ? new Date(scheduleStart[s.id]).toISOString() : null,
    cadence_hours: scheduleCadence[s.id] ?? s.cadence_hours,
  });

  const previewSchedule = (s: Series) => run(`preview-${s.id}`, async () => {
    const raw: unknown = await apiPostJson(
      `/series/${s.id}/schedule-preview`, schedulePayload(s));
    if (!isRec(raw) || !Array.isArray(raw.planned)) {
      throw new Error("The schedule preview could not be read — try again in a moment.");
    }
    const planned = cleanRows(raw.planned, (row) => {
      const partNumber = clampInt(row.part_number, 1, 999, 0);
      if (!partNumber) return null;
      return {
        part_number: partNumber,
        scheduled_time: str(row.scheduled_time, "", 100),
        conflicts_with: Array.isArray(row.conflicts_with)
          ? row.conflicts_with.map((c) => idNum(c)).filter((c): c is number => c !== null)
          : [],
      };
    }, (p) => p.part_number);
    const conflictCount = countOf(raw, "conflict_count") ?? 0;
    setSchedulePreview((prev) => ({
      ...prev, [s.id]: { planned: planned.rows, conflict_count: conflictCount },
    }));
    return planned.rows.length
      ? `Preview: ${planned.rows.length} part(s) would schedule` +
        (conflictCount
          ? ` — ${conflictCount} would land within 30 minutes of another post for the same Page.`
          : " with no queue conflicts.")
      : `Nothing left to schedule in “${s.title}”.`;
  });

  const schedule = (s: Series) => run(`schedule-${s.id}`, async () => {
    const raw: unknown = await apiPostJson(
      `/series/${s.id}/schedule`, schedulePayload(s));
    if (!isRec(raw) || !Array.isArray(raw.scheduled)) {
      throw new Error("Those parts may have been scheduled, but the result could not be read. Check the Scheduler before scheduling again.");
    }
    const scheduledCount = raw.scheduled.filter((row) => isRec(row)).length;
    const conflictCount = countOf(raw, "conflict_count") ?? 0;
    setSchedulePreview((prev) => {
      const next = { ...prev };
      delete next[s.id];
      return next;
    });
    return scheduledCount
      ? `Scheduled ${scheduledCount} part(s) of “${s.title}”.` +
        (conflictCount
          ? ` ${conflictCount} part(s) sit within 30 minutes of another post for the same Page.`
          : "")
      : `Nothing left to schedule in “${s.title}”.`;
  });

  const cancel = (s: Series) => run(`cancel-${s.id}`, async () => {
    const raw: unknown = await apiPostJson(`/series/${s.id}/cancel`, {});
    const canceled = countOf(raw, "canceled_posts");
    if (canceled === null) {
      throw new Error("That series may have been canceled, but the result could not be read. Reload to check its status.");
    }
    return `Canceled “${s.title}” (${canceled} scheduled post(s) canceled; published parts stay live).`;
  });

  const remove = (s: Series) => {
    // Wave 17: optimistic remove + toast Undo; DELETE commits on expiry.
    const index = series.findIndex((row) => row.id === s.id);
    setSeries((cur) => cur.filter((row) => row.id !== s.id));
    undoable(
      `Deleted “${s.title}”.`,
      () => {
        void apiDeleteJson(`/series/${s.id}`)
          .then(() => setSeries((cur) => cur.filter((row) => row.id !== s.id)))
          .catch((e) => {
            setSeries((cur) => {
              const next = [...cur];
              next.splice(Math.min(index, next.length), 0, s);
              return next;
            });
            setError(e instanceof Error ? e.message : "Could not delete that series.");
          });
      },
      () => setSeries((cur) => {
        const next = [...cur];
        next.splice(Math.min(index, next.length), 0, s);
        return next;
      }),
    );
  };

  function reuseAsNew(s: Series) {
    // One click: copy structure + written text into the planner as a
    // fresh unscheduled plan. Nothing is created until Create is pressed.
    setTitle(`${s.title} (copy)`.slice(0, 300));
    setBrief(s.brief || "");
    setAgentId(s.agent_id ? String(s.agent_id) : agentId);
    setPartCount(Math.max(2, Math.min(30, s.part_count || s.parts.length || 2)));
    setCadenceHours(s.cadence_hours || 24);
    setTemplateId("");
    setScheduleNow(false);
    setPartTitles(s.parts.map((part) => part.title || ""));
    setPartBodies(s.parts.map((part) => part.body || ""));
    setNotice(`Copied “${s.title}” into the planner above — edit, then Save plan. Nothing was scheduled.`);
    scrollIntoViewSafe(planRef.current, { block: "start" });
  }

  function swapParts(index: number, delta: -1 | 1) {
    setPartTitles((prev) => movePart(prev, index, delta));
    setPartBodies((prev) => movePart(prev, index, delta));
    setTemplateId("");
  }

  return (
    <div className="space-y-5">
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
      <TopBar title="Series" />
      <p className="max-w-3xl text-sm text-muted">
        Plan a multi-part series once — “5 boiler mistakes”, a 3-part story —
        write each part, and schedule them staggered. Each part becomes a
        normal scheduled post for the agent&apos;s Page, labelled
        “Part n/N”, and shows in the <Link href="/scheduler" className="underline">Scheduler</Link>.
      </p>

      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="status" className="panel text-sm text-warning">{droppedNote(dropped, "record")}</p> : null}

      <section ref={planRef} className="panel scroll-mt-12 space-y-3" aria-label="Plan a series">
        <h2 className="font-semibold">Plan a series</h2>
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="min-w-0 flex-[2] text-xs text-muted">
            Series title
            <input className="field mt-1 min-h-11" value={title} maxLength={300}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. 5 mistakes killing your boiler efficiency" />
          </label>
          <div className="min-w-0 flex-1">
            <SearchableSelect label="Agent" value={agentId}
              options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
              placeholder={agents.length ? "Type to search agents…" : "No agents yet"}
              onChange={setAgentId} />
          </div>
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
          <div className="min-w-0 flex-1 text-xs text-muted">
            <label className="block">
              First part at (blank = in 1 hour)
              <input className="field mt-1 min-h-11" type="datetime-local"
                value={startAt} onChange={(e) => setStartAt(e.target.value)} />
            </label>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <DateTimePresets value={startAt} onPick={setStartAt} />
              {startAt ? (
                <button type="button" onClick={() => setStartAt("")}
                  className="min-h-11 rounded-full border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2">Clear</button>
              ) : null}
            </div>
          </div>
        </div>

        <SearchableSelect label="Start from a template (optional)" value={templateId}
          allowEmptyLabel="No template — custom structure"
          options={templates.map((t) => ({ value: t.id, label: `${t.label} · every ${t.cadence_hours}h` }))}
          onChange={pickTemplate} />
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
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-muted" role="status">
                  {(partBodies[i] || "").trim() ? `${(partBodies[i] || "").length} characters` : "Not written yet"}
                </span>
                <button type="button" disabled={i === 0} onClick={() => swapParts(i, -1)}
                  aria-label={`Move part ${i + 1} up`}
                  className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-40">↑ Up</button>
                <button type="button" disabled={i === partBodies.length - 1} onClick={() => swapParts(i, 1)}
                  aria-label={`Move part ${i + 1} down`}
                  className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-40">↓ Down</button>
                <button type="button" disabled={partBodies.length >= 30}
                  aria-label={`Duplicate part ${i + 1}`}
                  onClick={() => {
                    setPartTitles((prev) => [...prev.slice(0, i + 1), prev[i] || "", ...prev.slice(i + 1)]);
                    setPartBodies((prev) => [...prev.slice(0, i + 1), prev[i] || "", ...prev.slice(i + 1)]);
                    setPartCount((n) => Math.min(30, n + 1));
                    setTemplateId("");
                  }}
                  className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-40">Duplicate</button>
                <button type="button" disabled={partBodies.length <= 2}
                  aria-label={`Remove part ${i + 1}`}
                  onClick={() => {
                    setPartTitles((prev) => prev.filter((_, j) => j !== i));
                    setPartBodies((prev) => prev.filter((_, j) => j !== i));
                    setPartCount((n) => Math.max(2, n - 1));
                    setTemplateId("");
                  }}
                  className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-40">Remove</button>
              </div>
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

        {scheduleNow ? (
          <div className="rounded-lg border border-stroke bg-surface px-3 py-2 text-xs text-muted"
            aria-label="Planned part times">
            <span className="font-medium text-foreground">Planned times: </span>
            {startAt || nowMs
              ? plannedSeriesTimes(
                  partCount, cadenceHours,
                  startAt ? new Date(startAt).toISOString() : null, nowMs,
                ).map((iso, i) => `Part ${i + 1} ${when(iso)}`).join(" · ")
              : `Part 1 in 1 hour, then every ${cadenceHours}h`}
            {startAt && nowMs > 0 && Date.parse(startAt) < nowMs - 5 * 60_000 ? (
              <span className="mt-1 block font-medium text-warning" role="alert">
                The first part is in the past — pick a future start time or
                scheduling will be refused.
              </span>
            ) : null}
          </div>
        ) : null}
        <p className="text-xs text-muted" role="status">
          {partBodies.length - emptyParts} of {partBodies.length} parts written
          {emptyParts ? ` — ${emptyParts} still empty${scheduleNow ? " (scheduling needs every part written; untick Schedule to save the plan)" : ""}` : " — ready to schedule"}
        </p>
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

      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="series-search">Search series</label>
        <input id="series-search" type="search" value={seriesQuery}
          onChange={(e) => setSeriesQuery(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape") setSeriesQuery(""); }}
          placeholder="Search series by title or brief…"
          className="min-h-11 w-full min-w-0 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground sm:w-auto sm:flex-1" />
        {([
          ["all", "All"], ["planned", "Planned"], ["in_progress", "Publishing"],
          ["completed", "Completed"], ["canceled", "Canceled"],
        ] as [SeriesFilter, string][]).map(([id, label]) => {
          const count = id === "all" ? series.length
            : series.filter((row) => row.status === id || (id === "in_progress" && row.status === "scheduled")).length;
          return (
            <button key={id} type="button" aria-pressed={seriesFilter === id}
              onClick={() => setSeriesFilter(id)}
              className={`min-h-11 rounded-full border px-3 py-1 text-xs ${seriesFilter === id ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-foreground" : "border-stroke bg-surface text-foreground/80 hover:bg-surface-2"}`}>
              {label} ({count})
            </button>
          );
        })}
      </div>
      <p className="text-xs text-muted" role="status">
        {loading ? "Loading series…" : `Showing ${shownSeries.length} of ${series.length} series`}
      </p>
      {!loading && series.length > 0 && shownSeries.length === 0 ? (
        <div className="panel text-sm text-muted" role="status">
          No series match this search/filter.{" "}
          <button type="button" className="underline" onClick={() => { setSeriesQuery(""); setSeriesFilter("all"); }}>
            Show all series
          </button>
        </div>
      ) : null}
      {!loading && series.length === 0 ? (
        <div className="panel text-sm text-muted">No series yet. Plan your first one above.</div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {shownSeries.map((s) => (
          <article key={s.id} className="panel flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <span className="status-pill">{STATUS_LABELS[s.status] || s.status}</span>
              <span className="status-pill">{s.published_count}/{s.part_count} published</span>
              <span className="status-pill">every {s.cadence_hours}h</span>
            </div>
            <h2 className="break-words font-semibold leading-snug">{s.title}</h2>
            <div className="h-2 overflow-hidden rounded-full bg-surface-2" role="progressbar"
              aria-label={`${s.title} progress`}
              aria-valuenow={s.part_count ? Math.round((s.published_count / s.part_count) * 100) : 0}
              aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full bg-[color-mix(in_srgb,var(--success)_70%,transparent)]" style={{ width: `${s.part_count ? Math.min(100, (s.published_count / s.part_count) * 100) : 0}%` }} />
            </div>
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
                <div className="min-w-0 flex-1">
                  <SearchableSelect label="Apply a template (keeps written text)"
                    value={applyChoice[s.id] || templates[0].id}
                    options={templates.map((t) => ({ value: t.id, label: t.label }))}
                    onChange={(v) => setApplyChoice((prev) => ({ ...prev, [s.id]: v }))} />
                </div>
                <button type="button" className="action min-h-11"
                  disabled={Boolean(busy)} onClick={() => void applyTemplate(s)}>
                  {busy === `apply-${s.id}` ? "Applying…" : "Apply template"}
                </button>
              </div>
            ) : null}
            {s.status !== "canceled" && s.status !== "completed" &&
             remainingPartCount(s.parts) > 0 ? (
              <div className="space-y-2 rounded-lg border border-stroke bg-surface p-3">
                <div className="flex flex-wrap items-end gap-2">
                  <label className="w-full min-w-0 text-xs text-muted sm:w-auto sm:flex-1">
                    Schedule remaining {remainingPartCount(s.parts)} part(s) from
                    (blank = after the last scheduled part, or in 1 hour)
                    <input type="datetime-local" className="field mt-1 min-h-11"
                      value={scheduleStart[s.id] || ""}
                      aria-label={`First remaining part time for ${s.title}`}
                      onChange={(e) => {
                        setScheduleStart((prev) => ({ ...prev, [s.id]: e.target.value }));
                        setSchedulePreview((prev) => {
                          const next = { ...prev };
                          delete next[s.id];
                          return next;
                        });
                      }} />
                  </label>
                  <label className="w-32 text-xs text-muted">
                    Every (hours)
                    <input type="number" min={1} max={720} className="field mt-1 min-h-11"
                      value={scheduleCadence[s.id] ?? s.cadence_hours}
                      aria-label={`Cadence hours for ${s.title}`}
                      onChange={(e) => {
                        setScheduleCadence((prev) => ({
                          ...prev,
                          [s.id]: Math.max(1, Math.min(720, Number(e.target.value) || s.cadence_hours)),
                        }));
                        setSchedulePreview((prev) => {
                          const next = { ...prev };
                          delete next[s.id];
                          return next;
                        });
                      }} />
                  </label>
                  <button type="button" className="action min-h-11"
                    disabled={Boolean(busy)} onClick={() => void previewSchedule(s)}>
                    {busy === `preview-${s.id}` ? "Previewing…" : "Preview times"}
                  </button>
                </div>
                {schedulePreview[s.id] ? (
                  <p className="text-xs text-muted" role="status">
                    {schedulePreview[s.id].planned.map((row) =>
                      `Part ${row.part_number} ${when(row.scheduled_time)}` +
                      (row.conflicts_with.length
                        ? ` (conflict with ${row.conflicts_with.map((c) => `#${c}`).join(", ")})`
                        : "")).join(" · ") || "Nothing left to schedule."}
                  </p>
                ) : null}
              </div>
            ) : null}
            <div className="mt-auto flex flex-wrap gap-2 pt-2">
              {s.status !== "canceled" && s.status !== "completed" &&
               remainingPartCount(s.parts) > 0 ? (
                <button type="button" className="action action-primary min-h-11"
                  disabled={Boolean(busy)} onClick={() => void schedule(s)}>
                  Schedule remaining {remainingPartCount(s.parts)} part(s)
                </button>
              ) : null}
              {s.status !== "canceled" && s.status !== "completed" ? (
                <button type="button" className="action min-h-11"
                  disabled={Boolean(busy)} onClick={() => void cancel(s)}>Cancel series</button>
              ) : null}
              <button type="button" className="action min-h-11"
                onClick={() => reuseAsNew(s)}>Reuse as new series</button>
              <button type="button" className="action min-h-11"
                disabled={Boolean(busy)} onClick={() => remove(s)}>Delete</button>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
