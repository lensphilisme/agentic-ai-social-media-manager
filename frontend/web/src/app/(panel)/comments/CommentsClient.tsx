"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiGetJson, apiPatchJson, apiPostJson, apiPutJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import { runJob } from "@/lib/jobs";
import { EmptyState } from "@/components/EmptyState";

type Comment = {
  id: number;
  post_id: number;
  agent_id?: number | null;
  category?: string | null;
  classification_confidence?: number | null;
  author?: string | null;
  content: string;
  sentiment?: string | null;
  reply_status: string;
  like_count: number;
  pinned: boolean;
  suggested_reply?: string | null;
  approved_reply?: string | null;
  created_at: string;
  reply_started_at?: string | null;
  reply_error?: string | null;
};
const editable = new Set(["pending", "review", "failed"]);
const statuses = ["pending", "review", "replying", "replied", "failed", "uncertain", "skipped"];
const categories = ["positive", "question", "criticism", "spam", "general"];
const sentiments = ["positive", "negative", "neutral"];
const pageSize = 20;

type AgentRow = { id: number; name: string; auto_reply_enabled?: boolean };
type Rules = {
  enabled: boolean;
  categories: string[];
  keywords: string[];
  exclude_keywords: string[];
  min_confidence: number;
  quiet_hours: { start: string; end: string; timezone: string } | null;
  max_per_hour: number | null;
};
type AuditEntry = {
  id: number; agent_id: number; comment_id?: number | null;
  action_type: string; detail: Record<string, unknown>; created_at: string;
};
const statusHelp: Record<string, string> = {
  pending: "Waiting for a draft or review",
  review: "Draft ready — approve to send",
  replying: "Sending now",
  replied: "Reply delivered",
  failed: "Send failed — edit and retry",
  uncertain: "Delivery unconfirmed — check Facebook",
  skipped: "Ignored",
};

function CommentCard({ comment, zone, onChange, selected, onSelect, onDirtyChange }: { comment: Comment; zone: string; onChange: () => Promise<void>; selected: boolean; onSelect: (id: number, on: boolean) => void; onDirtyChange: (id: number, dirty: boolean) => void }) {
  const [draft, setDraft] = useState(comment.suggested_reply || "");
  const [savedDraft, setSavedDraft] = useState(comment.suggested_reply || "");
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [checked, setChecked] = useState(false);
  const [platformId, setPlatformId] = useState("");
  const dirty = draft !== savedDraft;
  const locked = useRef(false);
  const suggestionRequest = useRef<AbortController | null>(null);

  useEffect(() => () => suggestionRequest.current?.abort(), []);

  // Tell the inbox which cards hold unsaved edits, so a bulk action can
  // warn before it sends the saved version / discards the edit instead.
  useEffect(() => {
    onDirtyChange(comment.id, dirty);
    return () => onDirtyChange(comment.id, false);
  }, [comment.id, dirty, onDirtyChange]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function run(action: "suggest-reply" | "approve-reply" | "ignore" | "save" | "replied" | "not_replied") {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setWorking(action === "suggest-reply" ? "Queuing suggestion…" : "Working…");
    setError("");
    setNotice("");
    const path = "/comments/" + comment.id;
    try {
      if (action === "save") {
        await apiPatchJson(path, { suggested_reply: draft });
        setSavedDraft(draft);
        setNotice("Reply draft saved.");
      } else if (action === "suggest-reply") {
        const request = new AbortController();
        suggestionRequest.current = request;
        const result = await runJob<{ suggested_reply: string }>("reply_suggestion", { comment_id: comment.id }, (job) => {
          setWorking(job.status === "queued" ? "Suggestion queued…" : "Generating suggestion…");
        }, request.signal);
        setDraft(result.suggested_reply);
        setSavedDraft(result.suggested_reply);
        setNotice("Suggestion saved. Review it before sending.");
      } else if (action === "replied" || action === "not_replied") {
        await apiPostJson(path + "/reconcile", {
          checked_on_facebook: true, outcome: action, platform_reply_id: action === "replied" ? platformId.trim() : null,
        });
        setNotice(action === "replied" ? "Reply marked delivered." : "Reply returned to review.");
        await onChange();
      } else {
        await apiPostJson(path + "/" + action, action === "approve-reply" ? { reply: draft.trim() } : {});
        setNotice(action === "ignore" ? "Comment ignored." : "Reply delivered.");
        await onChange();
      }
    } catch (cause) {
      if (suggestionRequest.current?.signal.aborted) return;
      setError(cause instanceof Error ? cause.message : "This action failed.");
      if (action === "approve-reply") await onChange();
    } finally {
      suggestionRequest.current = null;
      setBusy(false);
      locked.current = false;
    }
  }

  return (
    <article className="panel space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words font-medium">{comment.author || "Facebook user"}</h3>
          <p className="mt-1 text-xs text-muted">Post #{comment.post_id} · {formatWhen(comment.created_at, zone)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {editable.has(comment.reply_status) ? (
            <label className="flex min-h-11 items-center gap-2 text-xs text-muted">
              <input type="checkbox" checked={selected} onChange={(e) => onSelect(comment.id, e.target.checked)} aria-label={"Select comment " + comment.id + " for bulk action"} />
              Select
            </label>
          ) : null}
          <span className="status-pill" title={statusHelp[comment.reply_status] || comment.reply_status}>{comment.reply_status}</span>
          <span className="status-pill">{comment.category || "unclassified"}</span>
          <span className="status-pill">{comment.sentiment || "neutral"}{comment.classification_confidence != null ? " · " + Math.round(comment.classification_confidence * 100) + "%" : ""}</span>
        </div>
      </div>
      <p className="whitespace-pre-wrap break-words text-sm">{comment.content}</p>
      <p className="text-xs text-muted">{comment.like_count} likes{comment.pinned ? " · pinned" : ""}</p>
      {comment.reply_error ? <p className="break-words text-sm text-danger">{comment.reply_error}{comment.reply_status === "failed" ? " Fix the draft and use Approve and send to retry." : ""}</p> : null}
      {comment.reply_status === "replying" && comment.reply_started_at ? (
        <p role="status" className="text-xs text-muted">Sending since {formatWhen(comment.reply_started_at, zone)}.</p>
      ) : null}
      {editable.has(comment.reply_status) ? (
        <>
          <label className="block text-sm">Reply draft{dirty ? <span className="ml-2 text-xs font-medium text-warning">Unsaved changes</span> : null}
            <textarea className="field mt-2" rows={4} maxLength={5000} value={draft} disabled={busy} onChange={(event) => setDraft(event.target.value)} placeholder="Generate a suggestion or write a reply…" />
          </label>
          <div className="flex flex-wrap gap-2">
            <button className="action" disabled={busy} onClick={() => {
              if (!dirty || window.confirm("Replace this unsaved reply draft?")) void run("suggest-reply");
            }}>Suggest reply</button>
            <button className="action" disabled={busy || !dirty} onClick={() => void run("save")}>Save draft</button>
            <button className="action action-primary" disabled={busy || !draft.trim()} onClick={() => {
              if (window.confirm("Send this reviewed reply to Facebook?")) void run("approve-reply");
            }}>Approve and send</button>
            <button className="action" disabled={busy} onClick={() => void run("ignore")}>Ignore</button>
          </div>
        </>
      ) : null}
      {comment.reply_status === "uncertain" ? (
        <div className="space-y-3 rounded-xl border border-amber-300/25 bg-amber-300/5 p-4">
          <p className="text-sm">Facebook may have received the reply. Check the conversation before resolving delivery.</p>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} />I checked the Facebook conversation
          </label>
          <label className="block text-sm">Facebook reply ID<input className="field mt-1" value={platformId} onChange={(event) => setPlatformId(event.target.value)} placeholder="Required for a delivered reply" /></label>
          <div className="flex flex-wrap gap-2">
            <button className="action" disabled={!checked || !platformId.trim() || busy} onClick={() => void run("replied")}>Confirm replied</button>
            <button className="action" disabled={!checked || busy} onClick={() => void run("not_replied")}>Confirm unsent and return to review</button>
          </div>
        </div>
      ) : null}
      {comment.reply_status === "replied" ? <p className="whitespace-pre-wrap break-words text-sm text-muted">Sent: {comment.approved_reply || comment.suggested_reply || "Reply delivered"}</p> : null}
      {comment.reply_status === "skipped" ? <p className="text-sm text-muted">This comment is ignored.</p> : null}
      {busy ? <p role="status" className="text-sm text-muted">{working}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
    </article>
  );
}

function AutoReplyRulesPanel({ agents, zone }: { agents: AgentRow[]; zone: string }) {
  const [agentId, setAgentId] = useState<number>(0);
  const [rules, setRules] = useState<Rules | null>(null);
  const [autoEnabled, setAutoEnabled] = useState(false);
  const [keywords, setKeywords] = useState("");
  const [exclude, setExclude] = useState("");
  const [quietOn, setQuietOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [audit, setAudit] = useState<AuditEntry[]>([]);

  const load = useCallback(async (id: number) => {
    if (!id) return;
    setError("");
    try {
      const data = await apiGetJson<{ auto_reply_enabled: boolean; rules: Rules }>(
        "/comments/agents/" + id + "/auto-reply-rules");
      setRules(data.rules);
      setAutoEnabled(data.auto_reply_enabled);
      setKeywords(data.rules.keywords.join(", "));
      setExclude(data.rules.exclude_keywords.join(", "));
      setQuietOn(Boolean(data.rules.quiet_hours));
      const log = await apiGetJson<AuditEntry[]>("/comments/audit?agent_id=" + id + "&limit=10");
      setAudit(log);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load auto-reply rules.");
    }
  }, []);

  const effectiveAgentId = agentId || agents[0]?.id || 0;
  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(effectiveAgentId), 0);
    return () => window.clearTimeout(kickoff);
  }, [effectiveAgentId, load]);

  async function save() {
    if (!rules || !effectiveAgentId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const payload: Rules = {
        ...rules,
        keywords: keywords.split(",").map((w) => w.trim()).filter(Boolean),
        exclude_keywords: exclude.split(",").map((w) => w.trim()).filter(Boolean),
        quiet_hours: quietOn
          ? (rules.quiet_hours || { start: "22:00", end: "07:00", timezone: zone })
          : null,
      };
      const saved = await apiPutJson<{ rules: Rules }>(
        "/comments/agents/" + effectiveAgentId + "/auto-reply-rules", payload);
      setRules(saved.rules);
      setNotice(saved.rules.enabled
        ? "Auto-reply rules saved and ON for this agent. Spam and criticism are never auto-replied."
        : "Auto-reply rules saved and OFF. Drafts will wait in review for your approval.");
      void load(effectiveAgentId);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save rules.");
    } finally { setBusy(false); }
  }

  if (!agents.length) return null;
  return (
    <details className="panel space-y-4">
      <summary className="cursor-pointer font-medium">
        Auto-reply rules {rules ? (rules.enabled ? "· ON" : "· OFF (default)") : ""}
      </summary>
      <p className="text-sm text-muted">
        When rules are off, AI drafts wait here for your approval — nothing sends by itself.
        Turning rules on still requires the agent&apos;s auto-reply switch, the confidence
        threshold, and a safety check. Spam and criticism are never auto-replied.
      </p>
      <label className="block text-sm">Agent
        <select className="field mt-1" value={effectiveAgentId} onChange={(e) => setAgentId(Number(e.target.value))}>
          {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </label>
      {!autoEnabled ? (
        <p role="alert" className="text-sm text-warning">
          This agent&apos;s auto-reply switch is off, so rules cannot send anything until you enable it in the agent editor.
        </p>
      ) : null}
      {rules ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={rules.enabled}
              onChange={(e) => setRules({ ...rules, enabled: e.target.checked })} />
            Enable auto-reply for this agent
          </label>
          <label className="block text-sm">
            Minimum classification confidence ({Math.round(rules.min_confidence * 100)}%)
            <input type="range" min={0} max={100} className="mt-2 w-full"
              value={Math.round(rules.min_confidence * 100)}
              onChange={(e) => setRules({ ...rules, min_confidence: Number(e.target.value) / 100 })} />
          </label>
          <fieldset className="text-sm">
            <legend className="mb-2">Categories allowed to auto-reply</legend>
            <div className="flex flex-wrap gap-3">
              {categories.map((cat) => (
                <label key={cat} className="flex min-h-11 items-center gap-2">
                  <input type="checkbox" disabled={cat === "spam" || cat === "criticism"}
                    checked={rules.categories.includes(cat)}
                    onChange={(e) => setRules({
                      ...rules,
                      categories: e.target.checked
                        ? [...rules.categories, cat]
                        : rules.categories.filter((c) => c !== cat),
                    })} />
                  {cat}{(cat === "spam" || cat === "criticism") ? " (never)" : ""}
                </label>
              ))}
            </div>
          </fieldset>
          <label className="block text-sm">Max auto-replies per hour (blank = agent limit)
            <input type="number" min={1} max={500} className="field mt-1"
              value={rules.max_per_hour ?? ""}
              onChange={(e) => setRules({ ...rules, max_per_hour: e.target.value ? Number(e.target.value) : null })} />
          </label>
          <label className="block text-sm">Only if comment contains (comma separated, blank = any)
            <input className="field mt-1" value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="price, hours, booking" />
          </label>
          <label className="block text-sm">Never if comment contains
            <input className="field mt-1" value={exclude} onChange={(e) => setExclude(e.target.value)} placeholder="refund, complaint" />
          </label>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={quietOn} onChange={(e) => setQuietOn(e.target.checked)} />
            Quiet hours (no auto-replies)
          </label>
          {quietOn ? (
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-sm">From
                <input type="time" className="field mt-1" value={rules.quiet_hours?.start || "22:00"}
                  onChange={(e) => setRules({ ...rules, quiet_hours: { start: e.target.value, end: rules.quiet_hours?.end || "07:00", timezone: zone } })} />
              </label>
              <label className="block text-sm">Until
                <input type="time" className="field mt-1" value={rules.quiet_hours?.end || "07:00"}
                  onChange={(e) => setRules({ ...rules, quiet_hours: { start: rules.quiet_hours?.start || "22:00", end: e.target.value, timezone: zone } })} />
              </label>
              <p className="col-span-2 text-xs text-muted">Timezone: {zone}</p>
            </div>
          ) : null}
        </div>
      ) : <p role="status" className="text-sm text-muted">Loading rules…</p>}
      <button className="action action-primary" disabled={busy || !rules} onClick={() => void save()}>
        Save auto-reply rules
      </button>
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {audit.length ? (
        <div>
          <h3 className="text-sm font-medium">Recent auto-reply activity</h3>
          <ul className="mt-2 space-y-1 text-xs text-muted">
            {audit.map((entry) => (
              <li key={entry.id} className="break-words">
                {formatWhen(entry.created_at, zone)} · {entry.action_type.replaceAll("_", " ")}
                {entry.detail?.reason ? " — " + String(entry.detail.reason) : ""}
                {entry.detail?.category ? " (" + String(entry.detail.category) + ")" : ""}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </details>
  );
}

export function CommentsClient({ zone, initialStatus }: { zone: string; initialStatus: string }) {
  const [rows, setRows] = useState<Comment[]>([]);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [status, setStatus] = useState(statuses.includes(initialStatus) ? initialStatus : "");
  const [category, setCategory] = useState("");
  const [sentiment, setSentiment] = useState("");
  const [agentFilter, setAgentFilter] = useState("");
  const [sort, setSort] = useState("newest");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkNotice, setBulkNotice] = useState("");
  const [dirtyIds, setDirtyIds] = useState<Set<number>>(new Set());
  const onDirtyChange = useCallback((id: number, dirty: boolean) => {
    setDirtyIds((prev) => {
      if (prev.has(id) === dirty) return prev;
      const next = new Set(prev);
      if (dirty) next.add(id); else next.delete(id);
      return next;
    });
  }, []);

  useEffect(() => {
    apiGetJson<AgentRow[]>("/agents?user_id=1").then(setAgents).catch(() => setAgents([]));
  }, []);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ q: query, offset: String(offset), limit: String(pageSize), sort });
      if (status) params.set("status", status);
      if (category) params.set("category", category);
      if (sentiment) params.set("sentiment", sentiment);
      if (agentFilter) params.set("agent_id", agentFilter);
      const data = await apiGetJson<Comment[]>("/comments?" + params, { signal });
      if (!signal?.aborted) { setRows(data); setSelected(new Set()); }
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Could not load comments.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [offset, query, status, category, sentiment, agentFilter, sort]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh]);

  const selectable = rows.filter((r) => editable.has(r.reply_status));
  const allSelected = selectable.length > 0 && selectable.every((r) => selected.has(r.id));

  const selectedDirty = [...selected].filter((id) => dirtyIds.has(id)).length;

  async function bulk(action: "approve" | "ignore" | "suggest") {
    const ids = [...selected];
    if (!ids.length) return;
    // Bulk actions work on the SAVED draft and refresh the list after —
    // unsaved edits on selected comments would be lost or bypassed.
    if (selectedDirty > 0) {
      const what = action === "approve"
        ? "the saved version will be sent, not your unsaved edit"
        : action === "suggest"
          ? "new drafts will replace the saved ones and your unsaved edits will be lost"
          : "your unsaved edits will be lost";
      if (!window.confirm(
        selectedDirty + " selected comment(s) have unsaved reply edits — " + what +
        ". Save those drafts first, or continue anyway?")) return;
    }
    if (action === "approve" && !window.confirm(
      "Send the saved reply draft for " + ids.length + " selected comment(s) to Facebook? Comments without a draft will be reported, not sent.")) return;
    setBulkBusy(true);
    setBulkNotice("");
    try {
      // Backend caps: suggest-batch takes at most 25 comment_ids,
      // bulk approve/ignore at most 50. Send sequential batches at
      // those caps and aggregate; a batch that throws stops the rest
      // and the notice says exactly what landed vs. what was not
      // confirmed, never a blanket success.
      if (action === "suggest") {
        let drafted = 0;
        let processed = 0;
        let batchError = "";
        for (let offset = 0; offset < ids.length; offset += 25) {
          const batch = ids.slice(offset, offset + 25);
          try {
            const out = await apiPostJson<{ results: unknown[] }>("/comments/suggest-batch",
              { comment_ids: batch, regenerate: false });
            drafted += out.results.length;
            processed += batch.length;
          } catch (cause) {
            batchError = cause instanceof Error ? cause.message : "Bulk action failed.";
            break;
          }
        }
        const unconfirmed = ids.length - processed;
        setBulkNotice(
          "Drafts ready for " + drafted + " of " + ids.length + " selected comment(s)" +
          (unconfirmed
            ? ". " + unconfirmed + " were not confirmed because a batch failed: " + batchError +
              " Check the refreshed inbox before retrying the rest"
            : "") +
          ". Review each draft before sending.");
      } else {
        let sent = 0;
        let ignored = 0;
        let failed = 0;
        let processed = 0;
        const failures: string[] = [];
        let batchError = "";
        for (let offset = 0; offset < ids.length; offset += 50) {
          const batch = ids.slice(offset, offset + 50);
          try {
            const out = await apiPostJson<{ sent: number; ignored: number; failed: number; results: { comment_id: number; ok: boolean; detail: string }[] }>(
              "/comments/bulk", { comment_ids: batch, action });
            sent += out.sent;
            ignored += out.ignored;
            failed += out.failed;
            processed += batch.length;
            failures.push(...out.results.filter((r) => !r.ok)
              .map((r) => "#" + r.comment_id + ": " + r.detail));
          } catch (cause) {
            batchError = cause instanceof Error ? cause.message : "Bulk action failed.";
            break;
          }
        }
        const unconfirmed = ids.length - processed;
        setBulkNotice(
          (action === "approve" ? sent + " sent" : ignored + " ignored") +
          " of " + ids.length + " selected" +
          (failed ? ", " + failed + " failed — " + failures.join(" · ") : "") +
          (unconfirmed
            ? ". " + unconfirmed + " were not confirmed because a batch failed: " + batchError +
              " Check the refreshed inbox before retrying the rest"
            : "") + ".");
      }
      await refresh();
    } catch (cause) {
      setBulkNotice(cause instanceof Error ? cause.message : "Bulk action failed.");
    } finally { setBulkBusy(false); }
  }

  const filterSelect = (
    label: string, value: string, set: (v: string) => void, options: string[], allLabel: string,
  ) => (
    <label className="block text-xs text-muted">{label}
      <select className="field mt-1" value={value} onChange={(e) => { set(e.target.value); setOffset(0); }}>
        <option value="">{allLabel}</option>
        {options.map((v) => <option key={v} value={v}>{v}</option>)}
      </select>
    </label>
  );

  return (
    <section className="space-y-4" aria-label="Comment inbox">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Comment inbox</h2>
        <button className="action" onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </div>
      <AutoReplyRulesPanel agents={agents} zone={zone} />
      <form className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]" onSubmit={(event) => {
        event.preventDefault();
        setQuery(search);
        setOffset(0);
      }}>
        <label className="sr-only" htmlFor="comment-query">Search comments</label>
        <input id="comment-query" className="field" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search comments…" />
        <button className="action">Search</button>
      </form>
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-5">
        {filterSelect("Delivery status", status, setStatus, statuses, "All statuses")}
        {filterSelect("Category", category, setCategory, categories, "All categories")}
        {filterSelect("Sentiment", sentiment, setSentiment, sentiments, "All sentiments")}
        <label className="block text-xs text-muted">Agent
          <select className="field mt-1" value={agentFilter} onChange={(e) => { setAgentFilter(e.target.value); setOffset(0); }}>
            <option value="">All agents</option>
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </label>
        <label className="block text-xs text-muted">Sort
          <select className="field mt-1" value={sort} onChange={(e) => { setSort(e.target.value); setOffset(0); }}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="likes">Most liked</option>
            <option value="confidence">Highest confidence</option>
          </select>
        </label>
      </div>
      <p className="text-xs text-muted">Times shown in {zone}. Status meanings: review = draft ready to approve, failed = retry after fixing, uncertain = check Facebook first.</p>
      {selectable.length ? (
        <div className="panel flex flex-wrap items-center gap-2" aria-label="Bulk actions">
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={allSelected} onChange={(e) =>
              setSelected(e.target.checked ? new Set(selectable.map((r) => r.id)) : new Set())} />
            Select all on this page ({selectable.length})
          </label>
          <span className="text-sm text-muted">{selected.size} selected</span>
          {selectedDirty > 0 ? (
            <span role="status" className="text-sm font-medium text-warning">
              {selectedDirty} with unsaved reply edits — bulk actions use the saved draft
            </span>
          ) : null}
          <button className="action" disabled={bulkBusy || !selected.size} onClick={() => void bulk("suggest")}>Generate drafts</button>
          <button className="action action-primary" disabled={bulkBusy || !selected.size} onClick={() => void bulk("approve")}>Approve and send selected</button>
          <button className="action" disabled={bulkBusy || !selected.size} onClick={() => void bulk("ignore")}>Ignore selected</button>
        </div>
      ) : null}
      {bulkNotice ? <p role="status" className="panel break-words text-sm">{bulkNotice}</p> : null}
      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {loading ? <p role="status" className="panel text-sm">Loading comments…</p> : null}
      {!loading && !error && !rows.length ? <EmptyState icon="comment" title="No comments here" message="Comments on your published posts land in this inbox for review and replies. Try clearing the search or filters." /> : null}
      {rows.map((comment) => (
        <CommentCard comment={comment} zone={zone} key={comment.id} onChange={refresh}
          onDirtyChange={onDirtyChange}
          selected={selected.has(comment.id)}
          onSelect={(id, on) => setSelected((prev) => {
            const next = new Set(prev);
            if (on) next.add(id); else next.delete(id);
            return next;
          })} />
      ))}
      <div className="flex items-center justify-between gap-3">
        <button className="action" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Previous</button>
        <span className="text-xs text-muted">Page {offset / pageSize + 1}</span>
        <button className="action" disabled={rows.length < pageSize || loading} onClick={() => setOffset(offset + pageSize)}>Next</button>
      </div>
    </section>
  );
}
