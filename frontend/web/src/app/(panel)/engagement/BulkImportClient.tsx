"use client";

import { useMemo, useState } from "react";
import { apiPostJson } from "@/lib/api";
import { parseTargetImport } from "@/lib/target-import";
import { isRec, numOrNull } from "@/lib/api-shape";

/**
 * Wave 30 bulk target import: live parse preview (valid / duplicate /
 * invalid lines) before anything is queued, CSV "url,label" support,
 * action choice (was hard-coded follow), and honest created vs
 * skipped-duplicate reporting from the backend dedupe.
 */
export function BulkImportClient({ agents }: { agents: { id: number; name: string }[] }) {
  const [agentId, setAgentId] = useState(agents[0]?.id ? String(agents[0].id) : "");
  const [actionType, setActionType] = useState("follow");
  const [interval, setIntervalMinutes] = useState(60);
  const [priority, setPriority] = useState(1);
  const [raw, setRaw] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const parsed = useMemo(() => parseTargetImport(raw), [raw]);
  const intervalValid = Number.isInteger(interval) && interval >= 10 && interval <= 1440;

  async function submit() {
    if (busy || !agentId || !parsed.targets.length || !intervalValid) return;
    setBusy(true); setNotice(""); setError("");
    const targets = parsed.targets;
    let created = 0;
    let skipped = 0;
    let processed = 0;
    let firstStartMs: number | null = null;
    let failure = "";
    for (let offset = 0; offset < targets.length; offset += 100) {
      const batch = targets.slice(offset, offset + 100);
      try {
        const rawOut: unknown = await apiPostJson("/engagement/tasks/bulk-schedule", {
          user_id: 1,
          agent_id: Number(agentId),
          platform: "facebook",
          action_type: actionType,
          target_urls: batch.map((t) => t.url),
          target_labels: batch.map((t) => t.label),
          interval_minutes: interval,
          priority,
          ...(firstStartMs !== null
            ? { start_at: new Date(firstStartMs + created * interval * 60_000).toISOString() }
            : {}),
        });
        // Wave 69: a wrong-shape batch answer is unconfirmed, not
        // a blanket "all created" success.
        if (!isRec(rawOut) || numOrNull(rawOut.created) === null) {
          throw new Error("The server sent an incomplete answer for that batch.");
        }
        created += numOrNull(rawOut.created) ?? 0;
        skipped += numOrNull(rawOut.skipped_duplicates) ?? 0;
        processed += batch.length;
        if (firstStartMs === null && typeof rawOut.start_at === "string") {
          const ms = Date.parse(rawOut.start_at);
          if (!Number.isNaN(ms)) firstStartMs = ms;
        }
      } catch (cause) {
        failure = cause instanceof Error ? cause.message : "Could not schedule those tasks.";
        break;
      }
    }
    setBusy(false);
    const unconfirmed = targets.length - processed;
    if (failure || unconfirmed) {
      setError(
        `Scheduled ${created} of ${targets.length}. ${unconfirmed} were not confirmed` +
        (failure ? `: ${failure}` : ".") +
        " Check the queue, then resubmit only what is missing — duplicates already queued are skipped automatically.");
    } else {
      setNotice(
        `Scheduled ${created} task(s)` +
        (skipped ? `; ${skipped} already in the queue, skipped (not duplicated)` : "") +
        ". See the Queue tab.");
      setRaw("");
    }
  }

  return (
    <div className="max-w-xl">
      <div className="rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">Bulk import targets</div>
        <div className="mt-2 text-xs text-muted">
          One target per line, or paste CSV rows like <code>url,label</code> (either order).
          Duplicates — in your paste or already queued — are skipped, never double-queued.
          Tasks are approved on schedule; you still execute them manually in Facebook.
        </div>
        <div className="mt-4 space-y-3">
          {agents.length === 0 ? (
            <div className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] px-3 py-2 text-sm text-warning">
              No agent exists yet, so there is nothing to queue outreach for.
            </div>
          ) : null}
          <label className="block text-xs text-muted">Agent
            <select className="field mt-1 w-full" value={agentId} disabled={!agents.length}
              onChange={(e) => setAgentId(e.target.value)}>
              {agents.length
                ? agents.map((a) => <option key={a.id} value={a.id}>{a.name} (#{a.id})</option>)
                : <option value="">No agents yet</option>}
            </select>
          </label>
          <div className="grid grid-cols-3 gap-2">
            <label className="block text-xs text-muted">Action
              <select className="field mt-1 w-full" value={actionType}
                onChange={(e) => setActionType(e.target.value)}>
                <option value="follow">Follow</option>
                <option value="comment">Comment</option>
                <option value="like">Like</option>
                <option value="share">Share</option>
              </select>
            </label>
            <label className="block text-xs text-muted">Every (minutes)
              <input className="field mt-1 w-full" type="number" min={10} max={1440}
                value={interval} aria-invalid={!intervalValid}
                onChange={(e) => setIntervalMinutes(Number(e.target.value))} />
            </label>
            <label className="block text-xs text-muted">Priority
              <select className="field mt-1 w-full" value={priority}
                onChange={(e) => setPriority(Number(e.target.value))}>
                <option value={0}>Low</option><option value={1}>Normal</option>
                <option value={2}>High</option><option value={3}>Urgent</option>
              </select>
            </label>
          </div>
          {!intervalValid ? (
            <p role="alert" className="text-sm text-danger">
              Spacing must be a whole number of minutes between 10 and 1440.
            </p>
          ) : null}
          <label className="block text-xs text-muted">Targets (one per line, or url,label)
            <textarea className="field mt-1 w-full resize-none" rows={8} value={raw}
              onChange={(e) => setRaw(e.target.value)}
              placeholder={"https://www.facebook.com/somepage, Creator name\nhttps://www.facebook.com/anotherpage"} />
          </label>
          {raw.trim() ? (
            <div role="status" className="rounded-xl border border-stroke bg-inset px-3 py-2 text-sm">
              <strong>{parsed.targets.length}</strong> ready to schedule
              {parsed.duplicates.length
                ? <> · {parsed.duplicates.length} duplicate line(s) in your paste, ignored</>
                : null}
              {parsed.invalid.length ? (
                <div className="mt-1 text-danger">
                  {parsed.invalid.length} line(s) will not import:
                  <ul className="mt-1 list-disc pl-5">
                    {parsed.invalid.slice(0, 5).map((row) => (
                      <li key={row.line}>Line {row.line}: {row.reason} — “{row.text}”</li>
                    ))}
                  </ul>
                  {parsed.invalid.length > 5
                    ? <p>…and {parsed.invalid.length - 5} more.</p> : null}
                </div>
              ) : null}
            </div>
          ) : null}
          {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          <button type="button" className="action action-primary w-full"
            disabled={busy || !agentId || !parsed.targets.length || !intervalValid}
            onClick={() => void submit()}>
            {busy ? "Scheduling…" : `Schedule ${parsed.targets.length || ""} task(s)`}
          </button>
        </div>
      </div>
    </div>
  );
}
