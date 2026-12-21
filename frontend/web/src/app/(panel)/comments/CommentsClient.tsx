"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { scrollIntoViewSafe } from "@/lib/motion";
import { apiGetJson, apiPatchJson, apiPostJson, apiPutJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import { runJob } from "@/lib/jobs";
import { ListSkeleton } from "@/components/Skeleton";
import { EmptyState } from "@/components/EmptyState";
import { useStoredState } from "@/lib/nav-prefs";
import { writeUrlParams } from "@/lib/url-state";
import { SearchableSelect } from "@/components/FormKit";
import { useConfirm } from "@/components/FormKitConfirm";
import { asArr, bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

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
const PAGE_SIZES = [20, 50, 100];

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
/**
 * Wave 66: shape guards. A comment/agent/audit row that cannot be
 * shown honestly is dropped and counted; a payload that is not the
 * documented array/object is an honest load error with retry.
 */
function cleanComment(row: Record<string, unknown>): Comment | null {
  const id = idNum(row.id);
  if (id === null) return null;
  const optStr = (v: unknown, max = 500) => (typeof v === "string" ? v.slice(0, max) : null);
  return {
    id,
    post_id: idNum(row.post_id) ?? 0,
    agent_id: idNum(row.agent_id),
    category: optStr(row.category, 60),
    classification_confidence: numOrNull(row.classification_confidence),
    author: optStr(row.author, 200),
    content: str(row.content, "", 10000),
    sentiment: optStr(row.sentiment, 60),
    reply_status: str(row.reply_status, "pending", 60) || "pending",
    like_count: Math.max(0, num(row.like_count, 0)),
    pinned: bool(row.pinned),
    suggested_reply: optStr(row.suggested_reply, 10000),
    approved_reply: optStr(row.approved_reply, 10000),
    created_at: str(row.created_at, "", 80),
    reply_started_at: optStr(row.reply_started_at, 80),
    reply_error: optStr(row.reply_error, 1000),
  };
}

function cleanAgentRow(row: Record<string, unknown>): AgentRow | null {
  const id = idNum(row.id);
  const name = str(row.name, "", 200);
  return id === null || !name ? null : { id, name, auto_reply_enabled: bool(row.auto_reply_enabled) };
}

function cleanRules(v: unknown): Rules | null {
  if (!isRec(v)) return null;
  const words = (x: unknown) => asArr(x)
    .filter((w): w is string => typeof w === "string")
    .map((w) => w.slice(0, 120)).slice(0, 100);
  const quiet = isRec(v.quiet_hours) ? {
    start: str(v.quiet_hours.start, "22:00", 10) || "22:00",
    end: str(v.quiet_hours.end, "07:00", 10) || "07:00",
    timezone: str(v.quiet_hours.timezone, "UTC", 80) || "UTC",
  } : null;
  return {
    enabled: bool(v.enabled),
    categories: words(v.categories),
    keywords: words(v.keywords),
    exclude_keywords: words(v.exclude_keywords),
    min_confidence: Math.min(1, Math.max(0, num(v.min_confidence, 0))),
    quiet_hours: quiet,
    max_per_hour: numOrNull(v.max_per_hour),
  };
}

function cleanAudit(row: Record<string, unknown>): AuditEntry | null {
  const id = idNum(row.id);
  if (id === null) return null;
  return {
    id,
    agent_id: idNum(row.agent_id) ?? 0,
    comment_id: idNum(row.comment_id),
    action_type: str(row.action_type, "activity", 120) || "activity",
    detail: isRec(row.detail) ? row.detail : {},
    created_at: str(row.created_at, "", 80),
  };
}

// Wave 80: status/category/sentiment display labels follow the UI
// language; the stored values stay English for filters/API.
function statusLabel(locale: Parameters<typeof td>[0], status: string): string {
  return status === "pending" ? td(locale, "stPending", "pending")
    : status === "review" ? td(locale, "stReview", "review")
    : status === "replying" ? td(locale, "stReplying", "replying")
    : status === "replied" ? td(locale, "stReplied", "replied")
    : status === "failed" ? td(locale, "stFailed", "failed")
    : status === "uncertain" ? td(locale, "stUncertain", "uncertain")
    : status === "skipped" ? td(locale, "stSkipped", "skipped") : status;
}
function statusHelp(locale: Parameters<typeof td>[0], status: string): string {
  return status === "pending" ? td(locale, "helpPending", "Waiting for a draft or review")
    : status === "review" ? td(locale, "helpReview", "Draft ready — approve to send")
    : status === "replying" ? td(locale, "helpReplying", "Sending now")
    : status === "replied" ? td(locale, "helpReplied", "Reply delivered")
    : status === "failed" ? td(locale, "helpFailed", "Send failed — edit and retry")
    : status === "uncertain" ? td(locale, "helpUncertain", "Delivery unconfirmed — check Facebook")
    : status === "skipped" ? td(locale, "helpSkipped", "Ignored") : status;
}
function categoryLabel(locale: Parameters<typeof td>[0], cat: string): string {
  return cat === "positive" ? td(locale, "catPositive", "positive")
    : cat === "question" ? td(locale, "catQuestion", "question")
    : cat === "criticism" ? td(locale, "catCriticism", "criticism")
    : cat === "spam" ? td(locale, "catSpam", "spam")
    : cat === "general" ? td(locale, "catGeneral", "general") : cat;
}
function sentimentLabel(locale: Parameters<typeof td>[0], value: string): string {
  return value === "positive" ? td(locale, "catPositive", "positive")
    : value === "negative" ? td(locale, "sentNegative", "negative")
    : value === "neutral" ? td(locale, "sentNeutral", "neutral") : value;
}

function CommentCard({ comment, zone, onChange, selected, onSelect, onDirtyChange }: { comment: Comment; zone: string; onChange: () => Promise<void>; selected: boolean; onSelect: (id: number, on: boolean) => void; onDirtyChange: (id: number, dirty: boolean) => void }) {
  const [locale] = useLocale();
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
  const { ask, confirmElement } = useConfirm();
  const askSend = () => ask({ title: td(locale, "sendReplyQ", "Send this reviewed reply to Facebook?"), confirmLabel: td(locale, "approveAndSend", "Approve and send"), onConfirm: () => void run("approve-reply") });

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
    setWorking(action === "suggest-reply" ? td(locale, "queuingSuggestion", "Queuing suggestion…") : td(locale, "working", "Working…"));
    setError("");
    setNotice("");
    const path = "/comments/" + comment.id;
    try {
      if (action === "save") {
        await apiPatchJson(path, { suggested_reply: draft });
        setSavedDraft(draft);
        setNotice(td(locale, "replyDraftSaved", "Reply draft saved."));
      } else if (action === "suggest-reply") {
        const request = new AbortController();
        suggestionRequest.current = request;
        const result = await runJob<{ suggested_reply: string }>("reply_suggestion", { comment_id: comment.id }, (job) => {
          setWorking(job.status === "queued" ? td(locale, "suggestionQueued", "Suggestion queued…") : td(locale, "generatingSuggestion", "Generating suggestion…"));
        }, request.signal);
        setDraft(result.suggested_reply);
        setSavedDraft(result.suggested_reply);
        setNotice(td(locale, "suggestionSaved", "Suggestion saved. Review it before sending."));
      } else if (action === "replied" || action === "not_replied") {
        await apiPostJson(path + "/reconcile", {
          checked_on_facebook: true, outcome: action, platform_reply_id: action === "replied" ? platformId.trim() : null,
        });
        setNotice(action === "replied" ? td(locale, "replyMarkedDelivered", "Reply marked delivered.") : td(locale, "replyReturnedReview", "Reply returned to review."));
        await onChange();
      } else {
        await apiPostJson(path + "/" + action, action === "approve-reply" ? { reply: draft.trim() } : {});
        setNotice(action === "ignore" ? td(locale, "commentIgnored", "Comment ignored.") : td(locale, "replyDelivered", "Reply delivered"));
        await onChange();
      }
    } catch (cause) {
      if (suggestionRequest.current?.signal.aborted) return;
      setError(cause instanceof Error ? cause.message : td(locale, "commentActionFailed", "This action failed."));
      if (action === "approve-reply") await onChange();
    } finally {
      suggestionRequest.current = null;
      setBusy(false);
      locked.current = false;
    }
  }

  return (
    <article className="cv-row panel space-y-4 outline-none focus:ring-2 focus:ring-[color-mix(in_srgb,var(--accent-2)_50%,transparent)]" data-comment-card={comment.id} tabIndex={-1} aria-label={td(locale, "commentBy", "Comment by {author}", { author: comment.author || td(locale, "facebookUser", "Facebook user") })}>
      {confirmElement}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words font-medium">{comment.author || td(locale, "facebookUser", "Facebook user")}</h3>
          <p className="mt-1 text-xs text-muted">{td(locale, "postHash", "Post #{id}", { id: String(comment.post_id) })} · {formatWhen(comment.created_at, zone)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {editable.has(comment.reply_status) ? (
            <label className="flex min-h-11 items-center gap-2 text-xs text-muted">
              <input type="checkbox" data-triage-select checked={selected} onChange={(e) => onSelect(comment.id, e.target.checked)} aria-label={td(locale, "selectCommentBulk", "Select comment {id} for bulk action", { id: String(comment.id) })} />
              {td(locale, "selectWord", "Select")}
            </label>
          ) : null}
          <span className="status-pill" title={statusHelp(locale, comment.reply_status)}>{statusLabel(locale, comment.reply_status)}</span>
          <span className="status-pill">{comment.category ? categoryLabel(locale, comment.category) : td(locale, "unclassified", "unclassified")}</span>
          <span className="status-pill">{sentimentLabel(locale, comment.sentiment || "neutral")}{comment.classification_confidence != null ? " · " + Math.round(comment.classification_confidence * 100) + "%" : ""}</span>
        </div>
      </div>
      <p className="whitespace-pre-wrap break-words text-sm">{comment.content}</p>
      <p className="text-xs text-muted">{td(locale, "likesCount", "{count} likes", { count: String(comment.like_count) })}{comment.pinned ? ` · ${td(locale, "pinnedSuffix", "pinned")}` : ""}</p>
      {comment.reply_error ? <p className="break-words text-sm text-danger">{comment.reply_error}{comment.reply_status === "failed" ? " " + td(locale, "fixDraftRetry", "Fix the draft and use Approve and send to retry.") : ""}</p> : null}
      {comment.reply_status === "replying" && comment.reply_started_at ? (
        <p role="status" className="text-xs text-muted">{td(locale, "sendingSince", "Sending since {when}.", { when: formatWhen(comment.reply_started_at, zone) })}</p>
      ) : null}
      {editable.has(comment.reply_status) ? (
        <>
          <label className="block text-sm">{td(locale, "replyDraft", "Reply draft")}{dirty ? <span className="ml-2 text-xs font-medium text-warning">{td(locale, "unsavedChanges", "Unsaved changes")}</span> : null}
            <textarea className="field mt-2" rows={4} maxLength={5000} value={draft} disabled={busy} onChange={(event) => setDraft(event.target.value)} placeholder={td(locale, "replyDraftPh", "Generate a suggestion or write a reply… (Ctrl/⌘+Enter sends, Ctrl/⌘+S saves)")}
              onKeyDown={(event) => {
                if (!(event.ctrlKey || event.metaKey)) return;
                if (event.key === "Enter" && draft.trim() && !busy) {
                  event.preventDefault();
                  askSend();
                } else if (event.key.toLowerCase() === "s" && dirty && !busy) {
                  event.preventDefault(); void run("save");
                }
              }} />
          </label>
          <div className="flex flex-wrap gap-2">
            <button className="action" disabled={busy} onClick={() => {
              if (!dirty) void run("suggest-reply");
              else ask({ title: td(locale, "replaceDraftQ", "Replace this unsaved reply draft?"), body: td(locale, "replaceDraftBody", "A new AI suggestion will overwrite the text you typed."), confirmLabel: td(locale, "replaceDraft", "Replace draft"), danger: true, onConfirm: () => void run("suggest-reply") });
            }} data-triage-action="suggest">{td(locale, "suggestReply", "Suggest reply")}</button>
            <button className="action" disabled={busy || !dirty} onClick={() => void run("save")} data-triage-action="save">{td(locale, "saveDraft", "Save draft")}</button>
            <button className="action action-primary" disabled={busy || !draft.trim()} onClick={askSend} data-triage-action="approve">{td(locale, "approveAndSend", "Approve and send")}</button>
            <button className="action" disabled={busy} onClick={() => void run("ignore")} data-triage-action="ignore">{td(locale, "ignoreWord", "Ignore")}</button>
          </div>
        </>
      ) : null}
      {comment.reply_status === "uncertain" ? (
        <div className="space-y-3 rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_6%,transparent)] p-4">
          <p className="text-sm">{td(locale, "uncertainBody", "Facebook may have received the reply. Check the conversation before resolving delivery.")}</p>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} />{td(locale, "checkedConversation", "I checked the Facebook conversation")}
          </label>
          <label className="block text-sm">{td(locale, "facebookReplyId", "Facebook reply ID")}<input className="field mt-1" value={platformId} onChange={(event) => setPlatformId(event.target.value)} placeholder={td(locale, "requiredDelivered", "Required for a delivered reply")} /></label>
          <div className="flex flex-wrap gap-2">
            <button className="action" disabled={!checked || !platformId.trim() || busy} onClick={() => void run("replied")}>{td(locale, "confirmReplied", "Confirm replied")}</button>
            <button className="action" disabled={!checked || busy} onClick={() => void run("not_replied")}>{td(locale, "confirmUnsent", "Confirm unsent and return to review")}</button>
          </div>
        </div>
      ) : null}
      {comment.reply_status === "replied" ? <p className="whitespace-pre-wrap break-words text-sm text-muted">{td(locale, "sentColon", "Sent: {text}", { text: comment.approved_reply || comment.suggested_reply || td(locale, "replyDelivered", "Reply delivered") })}</p> : null}
      {comment.reply_status === "skipped" ? <p className="text-sm text-muted">{td(locale, "commentIgnoredNote", "This comment is ignored.")}</p> : null}
      {busy ? <p role="status" className="text-sm text-muted">{working}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
    </article>
  );
}

function AutoReplyRulesPanel({ agents, zone }: { agents: AgentRow[]; zone: string }) {
  const [locale] = useLocale();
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
      const data = await apiGetJson<unknown>(
        "/comments/agents/" + id + "/auto-reply-rules");
      const rules = isRec(data) ? cleanRules(data.rules) : null;
      if (!rules) throw new Error(td(locale, "rulesBadShape", "Auto-reply rules came back in an unexpected shape, so none are shown. Try again in a moment."));
      setRules(rules);
      setAutoEnabled(bool(isRec(data) ? data.auto_reply_enabled : false));
      setKeywords(rules.keywords.join(", "));
      setExclude(rules.exclude_keywords.join(", "));
      setQuietOn(Boolean(rules.quiet_hours));
      const log = await apiGetJson<unknown>("/comments/audit?agent_id=" + id + "&limit=10");
      setAudit(Array.isArray(log) ? cleanRows(log, cleanAudit, (e) => e.id).rows : []);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "couldNotLoadRules", "Could not load auto-reply rules."));
    }
  }, [locale]);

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
      const savedRaw = await apiPutJson<unknown>(
        "/comments/agents/" + effectiveAgentId + "/auto-reply-rules", payload);
      const saved = isRec(savedRaw) ? cleanRules(savedRaw.rules) : null;
      if (!saved) throw new Error(td(locale, "rulesSavedUnreadable", "Rules were saved but came back unreadable — reload to confirm what is in effect."));
      setRules(saved);
      setNotice(saved.enabled
        ? td(locale, "rulesSavedOn", "Auto-reply rules saved and ON for this agent. Spam and criticism are never auto-replied.")
        : td(locale, "rulesSavedOff", "Auto-reply rules saved and OFF. Drafts will wait in review for your approval."));
      void load(effectiveAgentId);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "couldNotSaveRules", "Could not save rules."));
    } finally { setBusy(false); }
  }

  if (!agents.length) return null;
  return (
    <details className="panel space-y-4">
      <summary className="cursor-pointer font-medium">
        {td(locale, "autoReplyRules", "Auto-reply rules")} {rules ? (rules.enabled ? `· ${td(locale, "rulesOn", "ON")}` : `· ${td(locale, "rulesOffDefault", "OFF (default)")}`) : ""}
      </summary>
      <p className="text-sm text-muted">{td(locale, "rulesIntro", "When rules are off, AI drafts wait here for your approval — nothing sends by itself. Turning rules on still requires the agent's auto-reply switch, the confidence threshold, and a safety check. Spam and criticism are never auto-replied.")}</p>
      <SearchableSelect label={td(locale, "agentForRules", "Agent for auto-reply rules")} value={String(effectiveAgentId)}
        options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
        onChange={(v) => setAgentId(Number(v))} />
      {!autoEnabled ? (
        <p role="alert" className="text-sm text-warning">{td(locale, "agentSwitchOff", "This agent's auto-reply switch is off, so rules cannot send anything until you enable it in the agent editor.")}</p>
      ) : null}
      {rules ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={rules.enabled}
              onChange={(e) => setRules({ ...rules, enabled: e.target.checked })} />
            {td(locale, "enableAutoReplyAgent", "Enable auto-reply for this agent")}
          </label>
          <label className="block text-sm">
            {td(locale, "minConfidence", "Minimum classification confidence ({pct}%)", { pct: String(Math.round(rules.min_confidence * 100)) })}
            <input type="range" min={0} max={100} className="mt-2 w-full" aria-valuetext={`${Math.round(rules.min_confidence * 100)} percent`}
              value={Math.round(rules.min_confidence * 100)}
              onChange={(e) => setRules({ ...rules, min_confidence: Number(e.target.value) / 100 })} />
          </label>
          <fieldset className="text-sm">
            <legend className="mb-2">{td(locale, "categoriesAllowed", "Categories allowed to auto-reply")}</legend>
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
                  {categoryLabel(locale, cat)}{(cat === "spam" || cat === "criticism") ? ` ${td(locale, "neverSuffix", "(never)")}` : ""}
                </label>
              ))}
            </div>
          </fieldset>
          <label className="block text-sm">{td(locale, "maxAutoRepliesHour", "Max auto-replies per hour (blank = agent limit)")}
            <input type="number" min={1} max={500} className="field mt-1"
              value={rules.max_per_hour ?? ""}
              onChange={(e) => setRules({ ...rules, max_per_hour: e.target.value ? Number(e.target.value) : null })} />
          </label>
          <label className="block text-sm">{td(locale, "onlyIfContains", "Only if comment contains (comma separated, blank = any)")}
            <input className="field mt-1" value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="price, hours, booking" />
          </label>
          <label className="block text-sm">{td(locale, "neverIfContains", "Never if comment contains")}
            <input className="field mt-1" value={exclude} onChange={(e) => setExclude(e.target.value)} placeholder="refund, complaint" />
          </label>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={quietOn} onChange={(e) => setQuietOn(e.target.checked)} />
            {td(locale, "quietHours", "Quiet hours (no auto-replies)")}
          </label>
          {quietOn ? (
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-sm">{td(locale, "fromWord", "From")}
                <input type="time" className="field mt-1" value={rules.quiet_hours?.start || "22:00"}
                  onChange={(e) => setRules({ ...rules, quiet_hours: { start: e.target.value, end: rules.quiet_hours?.end || "07:00", timezone: zone } })} />
              </label>
              <label className="block text-sm">{td(locale, "untilWord", "Until")}
                <input type="time" className="field mt-1" value={rules.quiet_hours?.end || "07:00"}
                  onChange={(e) => setRules({ ...rules, quiet_hours: { start: rules.quiet_hours?.start || "22:00", end: e.target.value, timezone: zone } })} />
              </label>
              <p className="col-span-2 text-xs text-muted">{td(locale, "timezoneColon", "Timezone: {zone}", { zone })}</p>
            </div>
          ) : null}
        </div>
      ) : <p role="status" className="text-sm text-muted">{td(locale, "loadingRules", "Loading rules…")}</p>}
      <button className="action action-primary" disabled={busy || !rules} onClick={() => void save()}>
        {td(locale, "saveAutoReplyRules", "Save auto-reply rules")}
      </button>
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {error ? (
        <p role="alert" className="text-sm text-danger">{error}{" "}
          <button type="button" className="underline" onClick={() => void load(effectiveAgentId)}>{td(locale, "tryAgain", "Try again")}</button>
        </p>
      ) : null}
      {audit.length ? (
        <div>
          <h3 className="text-sm font-medium">{td(locale, "recentAutoReply", "Recent auto-reply activity")}</h3>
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

const sortOptions = ["newest", "oldest", "likes", "confidence"];

export type CommentUrlFilters = {
  status: string; category: string; sentiment: string;
  agent_id: string; sort: string; q: string;
};

/** Validate raw URL filters; anything unknown falls back to unset. */
function validUrlFilters(raw?: CommentUrlFilters): CommentUrlFilters {
  const pick = (value: string | undefined, allowed: string[]) =>
    value && allowed.includes(value) ? value : "";
  return {
    status: pick(raw?.status, statuses),
    category: pick(raw?.category, categories),
    sentiment: pick(raw?.sentiment, sentiments),
    agent_id: raw?.agent_id && /^\d+$/.test(raw.agent_id) ? raw.agent_id : "",
    sort: pick(raw?.sort, sortOptions) || "newest",
    q: (raw?.q || "").slice(0, 200),
  };
}

export function CommentsClient({ zone, initialStatus, urlFilters }: {
  zone: string; initialStatus: string; urlFilters?: CommentUrlFilters;
}) {
  const [locale] = useLocale();
  // Wave 60: an explicit URL filter view wins wholly over the
  // device-remembered filters, so a copied link shows the sender's
  // exact inbox. Filter changes pushState; Back/Forward restore.
  const urlSeed = validUrlFilters(urlFilters ?? {
    status: initialStatus, category: "", sentiment: "", agent_id: "", sort: "", q: "",
  });
  const hasUrlFilters = Boolean(
    urlFilters && Object.values(urlFilters).some(Boolean));
  const [rows, setRows] = useState<Comment[]>([]);
  const [rowsDropped, setRowsDropped] = useState(0);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [status, setStatus] = useStoredState("agentic:comments:status", urlSeed.status, { skipLoad: hasUrlFilters });
  const [category, setCategory] = useStoredState("agentic:comments:category", urlSeed.category, { skipLoad: hasUrlFilters });
  const [sentiment, setSentiment] = useStoredState("agentic:comments:sentiment", urlSeed.sentiment, { skipLoad: hasUrlFilters });
  const [agentFilter, setAgentFilter] = useState(urlSeed.agent_id);
  const [sort, setSort] = useStoredState("agentic:comments:sort", urlSeed.sort, { skipLoad: hasUrlFilters });
  const [search, setSearch] = useState(urlSeed.q);
  const [query, setQuery] = useState(urlSeed.q);
  // Wave 107: triage page size was fixed at 20 — reviewing a busy
  // inbox meant a Next click (and a scroll back up) every 20 rows.
  // 20/50/100, remembered like Activity's; junk stored values fall
  // back to 20. Backend caps limit at 200.
  const [storedPageSize, setStoredPageSize] = useStoredState<number>("agentic:comments:page-size", 20);
  const pageSize = PAGE_SIZES.includes(storedPageSize) ? storedPageSize : 20;
  const listTopRef = useRef<HTMLDivElement>(null);
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkNotice, setBulkNotice] = useState("");
  const [dirtyIds, setDirtyIds] = useState<Set<number>>(new Set());
  const { ask, confirmElement } = useConfirm();
  const onDirtyChange = useCallback((id: number, dirty: boolean) => {
    setDirtyIds((prev) => {
      if (prev.has(id) === dirty) return prev;
      const next = new Set(prev);
      if (dirty) next.add(id); else next.delete(id);
      return next;
    });
  }, []);

  /** Push the full filter view to the URL (defaults omitted). */
  const pushFilters = (next: CommentUrlFilters) => {
    writeUrlParams({
      status: next.status || null,
      category: next.category || null,
      sentiment: next.sentiment || null,
      agent_id: next.agent_id || null,
      sort: next.sort && next.sort !== "newest" ? next.sort : null,
      q: next.q || null,
    });
  };
  const currentFilters = (): CommentUrlFilters => ({
    status, category, sentiment, agent_id: agentFilter, sort, q: query,
  });

  // Scrub invalid URL filter values once on load (fallback already
  // applied to state) so a copied link is the clean exact view.
  useEffect(() => {
    if (!hasUrlFilters || !urlFilters) return;
    const clean: CommentUrlFilters = { ...urlSeed };
    const dirty =
      (urlFilters.status && urlFilters.status !== clean.status) ||
      (urlFilters.category && urlFilters.category !== clean.category) ||
      (urlFilters.sentiment && urlFilters.sentiment !== clean.sentiment) ||
      (urlFilters.agent_id && urlFilters.agent_id !== clean.agent_id) ||
      (urlFilters.sort && urlFilters.sort !== clean.sort);
    if (dirty) {
      writeUrlParams({
        status: clean.status || null, category: clean.category || null,
        sentiment: clean.sentiment || null, agent_id: clean.agent_id || null,
        sort: clean.sort !== "newest" ? clean.sort : null, q: clean.q || null,
      }, "replace");
    }
    // Once on mount with the server-provided params.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Back/Forward restore the exact filter view from the URL.
  useEffect(() => {
    const onPopState = () => {
      const params = new URLSearchParams(window.location.search);
      const next = validUrlFilters({
        status: params.get("status") || "",
        category: params.get("category") || "",
        sentiment: params.get("sentiment") || "",
        agent_id: params.get("agent_id") || "",
        sort: params.get("sort") || "",
        q: params.get("q") || "",
      });
      setStatus(next.status); setCategory(next.category);
      setSentiment(next.sentiment); setAgentFilter(next.agent_id);
      setSort(next.sort); setSearch(next.q); setQuery(next.q);
      setOffset(0);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
    // Setters are stable; bind once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Wave 107: search as you type (300ms debounce, like PostWorkspace
  // Wave 29 / Activity) instead of type-then-click-Search — and
  // clearing meant select-all + delete + Search again. Enter/button
  // still apply immediately and push a history entry; live typing
  // replaceState()s ?q= so Back is not flooded per pause in typing.
  // Other filters are read through a ref so a filter change during
  // the debounce window is not overwritten with stale values.
  const filtersRef = useRef({ status, category, sentiment, agent_id: agentFilter, sort });
  useEffect(() => {
    filtersRef.current = { status, category, sentiment, agent_id: agentFilter, sort };
  });
  useEffect(() => {
    if (search === query) return;
    const timer = window.setTimeout(() => {
      setOffset(0);
      setQuery(search);
      writeUrlParams({
        status: filtersRef.current.status || null,
        category: filtersRef.current.category || null,
        sentiment: filtersRef.current.sentiment || null,
        agent_id: filtersRef.current.agent_id || null,
        sort: filtersRef.current.sort && filtersRef.current.sort !== "newest"
          ? filtersRef.current.sort : null,
        q: search || null,
      }, "replace");
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search, query]);

  const [agentsDropped, setAgentsDropped] = useState(0);
  useEffect(() => {
    apiGetJson<unknown>("/agents?user_id=1&summary=true")
      .then((data) => {
        if (!Array.isArray(data)) { setAgents([]); setAgentsDropped(1); return; }
        const cleaned = cleanRows(data, cleanAgentRow, (a) => a.id);
        setAgents(cleaned.rows);
        setAgentsDropped(cleaned.dropped);
      })
      .catch(() => setAgents([]));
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
      const data = await apiGetJson<unknown>("/comments?" + params, { signal });
      if (!Array.isArray(data)) {
        throw new Error(td(locale, "commentsBadShape", "Comments came back in an unexpected shape, so none are shown rather than guessed. Try again in a moment."));
      }
      const cleaned = cleanRows(data, cleanComment, (c) => c.id);
      if (!signal?.aborted) {
        setRows(cleaned.rows);
        setRowsDropped(cleaned.dropped);
        setSelected(new Set());
      }
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : td(locale, "couldNotLoadComments", "Could not load comments."));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [offset, pageSize, query, status, category, sentiment, agentFilter, sort, locale]);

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

  function bulk(action: "approve" | "ignore" | "suggest") {
    const ids = [...selected];
    if (!ids.length) return;
    const gateApprove = () => {
      if (action !== "approve") { void applyBulk(action, ids); return; }
      ask({
        title: td(locale, "sendRepliesQ", "Send {count} saved replies to Facebook?", { count: String(ids.length) }),
        body: td(locale, "noDraftReported", "Comments without a draft will be reported, not sent."),
        confirmLabel: td(locale, "approveAndSend", "Approve and send"),
        onConfirm: () => void applyBulk(action, ids),
      });
    };
    // Bulk actions work on the SAVED draft and refresh the list after —
    // unsaved edits on selected comments would be lost or bypassed.
    if (selectedDirty > 0) {
      const what = action === "approve"
        ? td(locale, "bulkWhatApprove", "the saved version will be sent, not your unsaved edit")
        : action === "suggest"
          ? td(locale, "bulkWhatSuggest", "new drafts will replace the saved ones and your unsaved edits will be lost")
          : td(locale, "bulkWhatIgnore", "your unsaved edits will be lost");
      ask({
        title: td(locale, "unsavedEditsTitle", "{count} selected comments have unsaved reply edits", { count: String(selectedDirty) }),
        body: td(locale, "bulkSavedBody", "Bulk actions use the saved draft — {what}. Save those drafts first, or continue anyway?", { what }),
        confirmLabel: td(locale, "continueAnyway", "Continue anyway"), danger: true,
        onConfirm: gateApprove,
      });
      return;
    }
    gateApprove();
  }

  async function applyBulk(action: "approve" | "ignore" | "suggest", ids: number[]) {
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
            const out = await apiPostJson<unknown>("/comments/suggest-batch",
              { comment_ids: batch, regenerate: false });
            drafted += isRec(out) ? asArr(out.results).length : 0;
            processed += batch.length;
          } catch (cause) {
            batchError = cause instanceof Error ? cause.message : td(locale, "bulkActionFailed", "Bulk action failed.");
            break;
          }
        }
        const unconfirmed = ids.length - processed;
        setBulkNotice(
          td(locale, "draftsReadyFor", "Drafts ready for {done} of {total} selected comments. Review each draft before sending.", { done: String(drafted), total: String(ids.length) })
          + (unconfirmed
            ? " " + td(locale, "unconfirmedBatch", "{count} were not confirmed because a batch failed: {error} Check the refreshed inbox before retrying the rest.", { count: String(unconfirmed), error: batchError })
            : ""));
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
            const outRaw = await apiPostJson<unknown>(
              "/comments/bulk", { comment_ids: batch, action });
            const out = isRec(outRaw) ? outRaw : {};
            sent += Math.max(0, num(out.sent, 0));
            ignored += Math.max(0, num(out.ignored, 0));
            failed += Math.max(0, num(out.failed, 0));
            processed += batch.length;
            failures.push(...asArr(out.results)
              .filter((r): r is Record<string, unknown> => isRec(r) && r.ok !== true)
              .map((r) => "#" + (idNum(r.comment_id) ?? "?") + ": " + str(r.detail, "failed", 300)));
          } catch (cause) {
            batchError = cause instanceof Error ? cause.message : td(locale, "bulkActionFailed", "Bulk action failed.");
            break;
          }
        }
        const unconfirmed = ids.length - processed;
        setBulkNotice(
          (action === "approve" ? td(locale, "sentOfSelected", "{done} sent of {total} selected", { done: String(sent), total: String(ids.length) }) : td(locale, "ignoredOfSelected", "{done} ignored of {total} selected", { done: String(ignored), total: String(ids.length) }))
          + (failed ? ", " + td(locale, "failedCountList", "{count} failed — {list}", { count: String(failed), list: failures.join(" · ") }) : "")
          + (unconfirmed
            ? " " + td(locale, "unconfirmedBatch", "{count} were not confirmed because a batch failed: {error} Check the refreshed inbox before retrying the rest.", { count: String(unconfirmed), error: batchError })
            : "") + ".");
      }
      await refresh();
    } catch (cause) {
      setBulkNotice(cause instanceof Error ? cause.message : td(locale, "bulkActionFailed", "Bulk action failed."));
    } finally {
      setBulkBusy(false);
      // Wave 79: clearing the selection disables the focused bulk
      // button, dropping keyboard focus to <body>. Land on the
      // result notice instead (also the live-region announcement).
      window.requestAnimationFrame(() => {
        if (document.activeElement === document.body) {
          document.getElementById("bulk-result")?.focus({ preventScroll: true });
        }
      });
    }
  }


  // Wave 13B keyboard triage: j/k move between cards, a approve+send,
  // i ignore, s suggest, x select for bulk, Shift+A select all/none.
  // Never fires while typing (Ctrl/⌘+Enter / +S inside the draft are
  // handled on the textarea itself); approve keeps its confirm dialog.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (target.isContentEditable ||
          ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))) return;
      if (document.querySelector("dialog[open]")) return;
      const cards = [...document.querySelectorAll<HTMLElement>("[data-comment-card]")];
      if (!cards.length) return;
      const current = target?.closest?.("[data-comment-card]") as HTMLElement | null;
      const index = current ? cards.indexOf(current) : -1;
      const key = event.key.toLowerCase();
      if (key === "j" || key === "k") {
        event.preventDefault();
        const next = cards[Math.min(cards.length - 1, Math.max(0, index + (key === "j" ? 1 : -1)))];
        next?.focus();
        scrollIntoViewSafe(next, { block: "center" });
        return;
      }
      if (event.key === "A") {
        event.preventDefault();
        setSelected(allSelected ? new Set() : new Set(selectable.map((r) => r.id)));
        return;
      }
      if (!current) return;
      const action = { a: "approve", i: "ignore", s: "suggest" }[key];
      if (action) {
        const button = current.querySelector<HTMLButtonElement>(
          `[data-triage-action="${action}"]:not(:disabled)`);
        if (button) { event.preventDefault(); button.click(); }
      } else if (key === "x") {
        const box = current.querySelector<HTMLInputElement>("[data-triage-select]");
        if (box) { event.preventDefault(); box.click(); }
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [allSelected, selectable]);

  const filterSelect = (
    label: string, value: string, set: (v: string) => void, options: string[], allLabel: string,
    param: "status" | "category" | "sentiment",
  ) => (
    <label className="block text-xs text-muted">{label}
      <select className="field mt-1" value={value} onChange={(e) => {
        set(e.target.value); setOffset(0);
        pushFilters({ ...currentFilters(), [param]: e.target.value });
      }}>
        <option value="">{allLabel}</option>
        {options.map((v) => <option key={v} value={v}>{param === "status" ? statusLabel(locale, v) : param === "category" ? categoryLabel(locale, v) : sentimentLabel(locale, v)}</option>)}
      </select>
    </label>
  );

  return (
    <section className="space-y-4" aria-label={td(locale, "commentInbox", "Comment inbox")}>
      {confirmElement}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{td(locale, "commentInbox", "Comment inbox")}</h2>
        <span className="flex items-center gap-2">
          {/* Wave 27: refresh with rows present had no loading signal
              at all (skeleton only shows when empty) -- announce it. */}
          {loading && rows.length ? <span role="status" className="text-sm text-muted">{td(locale, "loadingComments", "Loading comments…")}</span> : null}
          <button className="action" onClick={() => void refresh()} disabled={loading}>{td(locale, "notifRefresh", "Refresh")}</button>
        </span>
      </div>
      <AutoReplyRulesPanel agents={agents} zone={zone} />
      <form className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]" onSubmit={(event) => {
        event.preventDefault();
        setQuery(search);
        setOffset(0);
        pushFilters({ ...currentFilters(), q: search });
      }}>
        <label className="sr-only" htmlFor="comment-query">{td(locale, "searchComments", "Search comments")}</label>
        <input id="comment-query" type="search" className="field" value={search} onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") { setSearch(""); setQuery(""); setOffset(0); pushFilters({ ...currentFilters(), q: "" }); } }}
          placeholder={td(locale, "searchCommentsPh", "Search comments…")} />
        <button className="action">{td(locale, "searchComments", "Search comments")}</button>
      </form>
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-5">
        {filterSelect(td(locale, "deliveryStatus", "Delivery status"), status, setStatus, statuses, td(locale, "allStatuses", "All statuses"), "status")}
        {filterSelect(td(locale, "categoryWord", "Category"), category, setCategory, categories, td(locale, "allCategories", "All categories"), "category")}
        {filterSelect(td(locale, "sentimentWord", "Sentiment"), sentiment, setSentiment, sentiments, td(locale, "allSentiments", "All sentiments"), "sentiment")}
        <SearchableSelect label={td(locale, "filterByAgent", "Filter by agent")} value={agentFilter} allowEmptyLabel={td(locale, "allAgents", "All agents")}
          options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
          onChange={(v) => { setAgentFilter(v); setOffset(0); pushFilters({ ...currentFilters(), agent_id: v }); }} />
        <label className="block text-xs text-muted">{td(locale, "sortWord", "Sort")}
          <select className="field mt-1" value={sort} onChange={(e) => { setSort(e.target.value); setOffset(0); pushFilters({ ...currentFilters(), sort: e.target.value }); }}>
            <option value="newest">{td(locale, "sortNewest", "Newest first")}</option>
            <option value="oldest">{td(locale, "sortOldest", "Oldest first")}</option>
            <option value="likes">{td(locale, "sortLikes", "Most liked")}</option>
            <option value="confidence">{td(locale, "sortConfidence", "Highest confidence")}</option>
          </select>
        </label>
      </div>
      {(status || category || sentiment || agentFilter || query) ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted">{td(locale, "filtersRemembered", "Filters are remembered on this device.")}</span>
          <button type="button" className="action min-h-11" onClick={() => {
            setStatus(""); setCategory(""); setSentiment(""); setAgentFilter("");
            setSearch(""); setQuery(""); setOffset(0);
            pushFilters({ status: "", category: "", sentiment: "", agent_id: "", sort, q: "" });
          }}>{td(locale, "clearFilters", "Clear filters")}</button>
        </div>
      ) : null}
      <p className="text-xs text-muted">{td(locale, "keyboardTriage", "Keyboard triage: j/k next/previous comment, a approve & send, i ignore, s suggest, x select, Shift+A select all. In a draft, Ctrl/⌘+Enter sends and Ctrl/⌘+S saves. Times shown in {zone}. Status meanings: review = draft ready to approve, failed = retry after fixing, uncertain = check Facebook first.", { zone })}</p>
      {selectable.length ? (
        <div className="panel flex flex-wrap items-center gap-2" aria-label={td(locale, "bulkActions", "Bulk actions")}>
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={allSelected} onChange={(e) =>
              setSelected(e.target.checked ? new Set(selectable.map((r) => r.id)) : new Set())} />
            {td(locale, "selectAllPage", "Select all on this page ({count})", { count: String(selectable.length) })}
          </label>
          <span className="text-sm text-muted">{td(locale, "selectedCount", "{count} selected", { count: String(selected.size) })}</span>
          {selectedDirty > 0 ? (
            <span role="status" className="text-sm font-medium text-warning">
              {td(locale, "unsavedEditsBulk", "{count} with unsaved reply edits — bulk actions use the saved draft", { count: String(selectedDirty) })}
            </span>
          ) : null}
          <button className="action" disabled={bulkBusy || !selected.size} onClick={() => bulk("suggest")}>{td(locale, "generateDrafts", "Generate drafts")}</button>
          <button className="action action-primary" disabled={bulkBusy || !selected.size} onClick={() => bulk("approve")}>{td(locale, "approveSendSelected", "Approve and send selected")}</button>
          <button className="action" disabled={bulkBusy || !selected.size} onClick={() => bulk("ignore")}>{td(locale, "ignoreSelected", "Ignore selected")}</button>
        </div>
      ) : null}
      {bulkNotice ? <p id="bulk-result" role="status" tabIndex={-1} className="panel break-words text-sm">{bulkNotice}</p> : null}
      {rowsDropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {droppedNote(rowsDropped, "comment")}{" "}
          <button type="button" className="underline" onClick={() => void refresh()}>{td(locale, "tryAgain", "Try again")}</button>
        </p>
      ) : null}
      {agentsDropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {droppedNote(agentsDropped, "agent")} {td(locale, "agentFilterIncomplete", "The agent filter may be incomplete.")}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="panel text-sm text-danger">{error}{" "}
          <button type="button" className="underline" onClick={() => void refresh()}>{td(locale, "tryAgain", "Try again")}</button>
        </p>
      ) : null}
      {loading && !rows.length ? <ListSkeleton label={td(locale, "loadingComments", "Loading comments…")} /> : null}
      {!loading && !error && !rows.length ? <EmptyState icon="comment" title={td(locale, "noCommentsHere", "No comments here")} message={td(locale, "noCommentsBody", "Comments on your published posts land in this inbox for review and replies. Try clearing the search or filters.")} /> : null}
      <div ref={listTopRef} aria-hidden="true" />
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
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button className="action" disabled={!offset || loading} onClick={() => { setOffset(Math.max(0, offset - pageSize)); scrollIntoViewSafe(listTopRef.current, { block: "start" }); }}>{td(locale, "previousWord", "Previous")}</button>
        <span className="flex items-center gap-3">
          <span className="text-xs text-muted">{td(locale, "pageNumber", "Page {page}", { page: String(offset / pageSize + 1) })}</span>
          <label className="flex items-center gap-1 text-xs text-muted">Per page
            <select className="field min-h-11" value={pageSize} aria-label="Comments per page"
              onChange={(event) => { setStoredPageSize(Number(event.target.value)); setOffset(0); }}>
              {PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        </span>
        <button className="action" disabled={rows.length < pageSize || loading} onClick={() => { setOffset(offset + pageSize); scrollIntoViewSafe(listTopRef.current, { block: "start" }); }}>{td(locale, "wizNext", "Next")}</button>
      </div>
    </section>
  );
}
