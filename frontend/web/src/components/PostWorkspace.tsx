"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { scrollIntoViewSafe } from "@/lib/motion";
import Link from "next/link";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { assertFutureSchedule, dateRange, formatWhen, localInputToUtc, utcToLocalInput } from "@/lib/display-time";
import { MediaPreview } from "./MediaPreview";
import { InstagramFailedBadge, InstagramRetryButton } from "./InstagramRetryButton";
import { DateTimePresets } from "@/components/DateTimePresets";
import { useConfirm } from "@/components/FormKitConfirm";
import { useStoredState } from "@/lib/nav-prefs";
import { DateRangePresets, ToastStack, useToasts } from "@/components/FormKitToast";
import { useRouter } from "next/navigation";
import {
  bulkNeedsConfirm, bulkPreviewSummary, type BulkResponse, type BulkResult,
} from "@/lib/scheduler-ux";
import { asArr, bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";

type Post = {
  id: number;
  revision: number;
  agent_id: number;
  page_id: number;
  content: string;
  content_type: string;
  post_status: string;
  approved: boolean;
  media_url?: string | null;
  media_urls?: string[];
  scheduled_time?: string | null;
  published_time?: string | null;
  error_message?: string | null;
  instagram_status?: string | null;
  instagram_media_id?: string | null;
};
type Props = {
  initialView?: View;
  initialPostId?: number;
  calendar?: boolean;
  revision?: number;
  zone: string;
  agentNames: Record<number, string>;
  pageNames: Record<number, string>;
};
type View = (typeof tabs)[number][0];
const tabs = [
  ["draft", "Drafts"],
  ["review", "Review"],
  ["scheduled", "Scheduled"],
  ["published", "Published"],
  ["attention", "Needs attention"],
  ["canceled", "Canceled"],
] as const;
const filters: Record<View, string> = {
  draft: "draft", review: "draft,scheduled", scheduled: "scheduled,queued,publishing",
  published: "published", attention: "failed,uncertain,queued", canceled: "canceled",
};
const immutable = new Set(["published", "publishing", "uncertain", "generating"]);

/** Wave 66: a post row that cannot be shown honestly is dropped
 * (counted); wrong-typed fields fall back instead of crashing the
 * Saved list (`content_type.replaceAll`, object-as-child, …). */
function cleanPost(row: Record<string, unknown>): Post | null {
  const id = idNum(row.id);
  if (id === null) return null;
  const opt = (v: unknown, max = 500) => (typeof v === "string" ? v.slice(0, max) : null);
  return {
    id,
    revision: Math.max(0, num(row.revision, 0)),
    agent_id: idNum(row.agent_id) ?? 0,
    page_id: idNum(row.page_id) ?? 0,
    content: str(row.content, "", 20000),
    content_type: str(row.content_type, "post", 80) || "post",
    post_status: str(row.post_status, "draft", 60) || "draft",
    approved: bool(row.approved),
    media_url: opt(row.media_url, 2000),
    media_urls: asArr(row.media_urls)
      .filter((u): u is string => typeof u === "string").map((u) => u.slice(0, 2000)).slice(0, 20),
    scheduled_time: opt(row.scheduled_time, 80),
    published_time: opt(row.published_time, 80),
    error_message: opt(row.error_message, 1000),
    instagram_status: opt(row.instagram_status, 60),
    instagram_media_id: opt(row.instagram_media_id, 200),
  };
}

function cleanBulk(raw: unknown): BulkResponse {
  const out = isRec(raw) ? raw : {};
  const results = cleanRows<BulkResult>(out.results, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    return {
      id, ok: bool(row.ok),
      error: typeof row.error === "string" ? row.error.slice(0, 500) : undefined,
      post_status: typeof row.post_status === "string" ? row.post_status.slice(0, 60) : undefined,
      conflicts_with: asArr(row.conflicts_with)
        .map((c) => idNum(c)).filter((c): c is number => c !== null).slice(0, 20),
    };
  }, (r) => r.id).rows;
  return {
    action: str(out.action, "", 60),
    dry_run: bool(out.dry_run),
    results,
    succeeded: Math.max(0, num(out.succeeded, results.filter((r) => r.ok).length)),
    failed: Math.max(0, num(out.failed, results.filter((r) => !r.ok).length)),
    conflict_count: Math.max(0, num(out.conflict_count, 0)),
  };
}
const PAGE_SIZES = [20, 50, 100];

export function PostWorkspace({
  initialView = "draft", initialPostId, calendar = false, revision = 0, zone, agentNames, pageNames,
}: Props) {
  const [view, setView] = useState(initialView);
  const [rows, setRows] = useState<Post[]>([]);
  const [rowsDropped, setRowsDropped] = useState(0);
  const [selected, setSelected] = useState<Post | null>(null);
  const [text, setText] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  // Wave 107: approval/saved triage was fixed at 20 per page — a
  // Next click every 20 posts. 20/50/100, remembered like Activity;
  // junk stored values fall back to 20 (backend caps limit at 200).
  const [storedPageSize, setStoredPageSize] = useStoredState<number>("agentic:posts:page-size", 20);
  const pageSize = PAGE_SIZES.includes(storedPageSize) ? storedPageSize : 20;
  const listTopRef = useRef<HTMLDivElement>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [toast, setToast] = useState<{ message: string; ok: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [schedule, setSchedule] = useState("");
  const [platformId, setPlatformId] = useState("");
  const [checked, setChecked] = useState(false);
  const [checkedIds, setCheckedIds] = useState<Set<number>>(new Set());
  const [bulkWhen, setBulkWhen] = useState("");
  const [bulkStagger, setBulkStagger] = useState("0");
  const [bulkResults, setBulkResults] = useState<BulkResult[]>([]);
  // Wave 32: server dry-run preview before a bulk schedule/shift
  // that would conflict or partially fail.
  const [bulkPreview, setBulkPreview] = useState<{
    action: "schedule" | "shift"; ids: number[]; shiftMinutes: number;
    preview: BulkResponse;
  } | null>(null);
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const editor = useRef<HTMLElement>(null);
  const mutation = useRef(false);
  const attemptedEdit = useRef<{ id: number; revision: number; content: string } | null>(null);
  const dirty = Boolean(selected && text !== selected.content);
  const router = useRouter();
  const { ask, confirmElement } = useConfirm();
  const { toasts: undoToasts, undoable, dismiss: dismissUndo, pause: pauseToast, resume: resumeToast } = useToasts();
  const askRef = useRef(ask);
  useEffect(() => { askRef.current = ask; }, [ask]);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        // Wave 46: summary omits content_json (~64% of the list bytes);
        // rows seed the editor from content, which stays whole.
        status: filters[view], limit: String(pageSize), offset: String(offset), q: query,
        summary: "true",
        ...dateRange(from, through, zone),
      });
      if (view === "review") params.set("approved", "false");
      if (calendar && view === "scheduled") params.set("order", "scheduled");
      const posts = await apiGetJson<unknown>("/posts?" + params, { signal });
      if (!Array.isArray(posts)) {
        throw new Error("Saved posts came back in an unexpected shape, so none are shown rather than guessed. Try again in a moment.");
      }
      const cleaned = cleanRows(posts, cleanPost, (post) => post.id);
      if (!signal?.aborted) {
        setRows(cleaned.rows);
        setRowsDropped(cleaned.dropped);
        setError("");
      }
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Could not load posts.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [calendar, from, offset, pageSize, query, through, view, zone]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh, revision]);

  // Wave 29: search as you type (300ms debounce) instead of type-then-
  // press-Search; the button/form still works for keyboard users.
  useEffect(() => {
    if (search === query) return;
    const timer = window.setTimeout(() => { setOffset(0); setQuery(search); }, 300);
    return () => window.clearTimeout(timer);
  }, [search, query]);

  const selectPost = useCallback((post: Post) => {
    setSelected(post);
    setText(post.content);
    setSchedule(post.scheduled_time ? utcToLocalInput(post.scheduled_time, zone) : "");
    setPlatformId("");
    setChecked(false);
    setNotice("");
    setError("");
    attemptedEdit.current = null;
    requestAnimationFrame(() => {
      editor.current?.scrollIntoView({ block: "start" });
      editor.current?.focus({ preventScroll: true });
    });
  }, [zone]);

  useEffect(() => {
    if (!initialPostId) return;
    const request = new AbortController();
    apiGetJson<unknown>("/posts/" + initialPostId, { signal: request.signal })
      .then((raw) => {
        const post = isRec(raw) ? cleanPost(raw) : null;
        if (!post) throw new Error("That post came back in an unexpected shape and could not be opened. Try again in a moment.");
        selectPost(post);
      })
      .catch((cause: unknown) => {
        if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not open this post.");
      });
    return () => request.abort();
  }, [initialPostId, selectPost]);

  useEffect(() => {
    if (!dirty) return;
    const unload = (event: BeforeUnloadEvent) => event.preventDefault();
    const navigation = (event: MouseEvent) => {
      const link = (event.target as Element)?.closest?.("a");
      const href = link?.getAttribute("href");
      if (!href || href.startsWith("#")) return;
      event.preventDefault();
      event.stopPropagation();
      askRef.current({
        title: "Leave this page with unsaved post changes?",
        body: "The draft autosaves after a second, but this edit has not saved yet.",
        confirmLabel: "Leave anyway", danger: true,
        onConfirm: () => {
          if (/^https?:\/\//i.test(href)) window.location.assign(href);
          else router.push(href);
        },
      });
    };
    window.addEventListener("beforeunload", unload);
    document.addEventListener("click", navigation, true);
    return () => {
      window.removeEventListener("beforeunload", unload);
      document.removeEventListener("click", navigation, true);
    };
  }, [dirty, router]);

  useEffect(() => {
    if (!selected || selected.post_status !== "draft" || !dirty || !text.trim() || saving || busy) return;
    const previousAttempt = attemptedEdit.current;
    if (previousAttempt?.id === selected.id && previousAttempt.revision === selected.revision && previousAttempt.content === text) return;
    const timer = window.setTimeout(async () => {
      if (mutation.current) return;
      mutation.current = true;
      attemptedEdit.current = { id: selected.id, revision: selected.revision, content: text };
      setSaving(true);
      setNotice("Saving draft…");
      try {
        const savedRaw = await apiPatchJson<unknown>("/posts/" + selected.id, {
          content: text, expected_revision: selected.revision,
        });
        const saved = isRec(savedRaw) ? cleanPost(savedRaw) : null;
        if (saved) {
          setSelected((current) => current?.id === saved.id ? saved : current);
          setRows((current) => current.map((post) => post.id === saved.id ? saved : post));
        }
        setNotice("Draft saved.");
        setError("");
      } catch (cause) {
        setNotice("");
        setError(cause instanceof Error ? cause.message : "Draft could not be saved.");
      } finally {
        mutation.current = false;
        setSaving(false);
      }
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [selected, dirty, text, saving, busy]);

  function askLeave(proceed: () => void) {
    if (mutation.current) return;
    if (!dirty) { proceed(); return; }
    ask({
      title: "Discard unsaved edits to this post?",
      body: "The draft autosaves after a second; this edit has not saved yet.",
      confirmLabel: "Discard edits", danger: true, onConfirm: proceed,
    });
  }

  async function update(changes: Record<string, unknown>) {
    if (!selected || mutation.current) return;
    mutation.current = true;
    setBusy(true);
    setError("");
    try {
      await apiPatchJson("/posts/" + selected.id, { ...changes, expected_revision: selected.revision });
      setSelected(null);
      await refresh();
      setNotice("Post updated.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Post could not be updated.");
    } finally {
      mutation.current = false;
      setBusy(false);
    }
  }

  async function reconcile(outcome: "published" | "not_published") {
    if (!selected || !checked || mutation.current) return;
    mutation.current = true;
    setBusy(true);
    setError("");
    try {
      await apiPostJson("/posts/" + selected.id + "/reconcile", {
        outcome, checked_on_facebook: true, platform_post_id: outcome === "published" ? platformId.trim() : null,
      });
      setSelected(null);
      await refresh();
      setNotice("Delivery confirmed — thanks for checking.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "That confirmation could not be saved. Try again.");
    } finally {
      mutation.current = false;
      setBusy(false);
    }
  }

  const toastTimer = useRef<number | null>(null);
  function instagramRetryResult(message: string, ok: boolean) {
    setToast({ message, ok });
    // Wave 100: a second toast inside 8s was cleared early by the
    // first toast's timer; restart the clock per toast.
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 8000);
    void refresh();
  }

  function runBulk(
    action: "approve" | "schedule" | "delete" | "shift" | "cancel",
    idsOverride?: number[],
    shiftMinutes = 0,
  ) {
    const ids = idsOverride ?? [...checkedIds];
    if (!ids.length || mutation.current) return;
    if (action === "delete") {
      // Wave 17: optimistic remove + toast Undo; the bulk DELETE commits
      // when the toast expires (published posts still report per item).
      const snapshotRows = rows;
      const snapshotChecked = checkedIds;
      const snapshotSelected = selected;
      setRows((cur) => cur.filter((post) => !ids.includes(post.id)));
      setCheckedIds(new Set());
      if (selected && ids.includes(selected.id)) setSelected(null);
      undoable(
        `${ids.length} post${ids.length === 1 ? "" : "s"} deleted.`,
        () => void applyBulk("delete", ids, 0),
        () => {
          setRows(snapshotRows);
          setCheckedIds(snapshotChecked);
          setSelected(snapshotSelected);
        },
      );
      return;
    }
    void applyBulk(action, ids, shiftMinutes);
  }

  async function applyBulk(
    action: "approve" | "schedule" | "delete" | "shift" | "cancel",
    ids: number[],
    shiftMinutes = 0,
    confirmed = false,
  ) {
    if (!ids.length || mutation.current) return;
    let scheduledTime: string | undefined;
    if (action === "schedule") {
      try {
        scheduledTime = assertFutureSchedule(localInputToUtc(bulkWhen, zone));
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Choose a valid date and time.");
        return;
      }
    }
    mutation.current = true;
    setBusy(true);
    setError("");
    setBulkResults([]);
    const payload = {
      action, ids, scheduled_time: scheduledTime ?? null,
      stagger_minutes: Math.max(0, Math.min(1440, Number(bulkStagger) || 0)),
      shift_minutes: shiftMinutes,
    };
    try {
      // Wave 32: schedule/shift preview against the whole queue
      // first. Clean preview applies in the same click; conflicts
      // or immovable posts stop for an explicit confirmation.
      if ((action === "schedule" || action === "shift") && !confirmed) {
        const preview = cleanBulk(await apiPostJson<unknown>(
          "/posts/bulk", { ...payload, dry_run: true }));
        if (bulkNeedsConfirm(preview)) {
          setBulkPreview({ action, ids, shiftMinutes, preview });
          return;
        }
      }
      setBulkPreview(null);
      const data = cleanBulk(await apiPostJson<unknown>("/posts/bulk", payload));
      setBulkResults(data.results);
      // Keep only the failures selected so they can be fixed and retried.
      setCheckedIds(new Set(data.results.filter((r) => !r.ok).map((r) => r.id)));
      setNotice(`Bulk ${action === "shift" ? "move" : action}: ${data.succeeded} succeeded, ${data.failed} failed.` +
        (data.conflict_count
          ? ` ${data.conflict_count} now sit within 30 minutes of another post for the same Page.`
          : ""));
      if (selected && data.results.some((r) => r.id === selected.id && r.ok)) setSelected(null);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Bulk action could not be completed.");
    } finally {
      mutation.current = false;
      setBusy(false);
    }
  }

  function toggleChecked(id: number) {
    setCheckedIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  const lastCheckedIndex = useRef<number | null>(null);
  function handleCheck(post: Post, index: number, shiftKey: boolean) {
    // Shift-click selects the whole range since the last checkbox.
    if (shiftKey && lastCheckedIndex.current !== null) {
      const [from, to] = [Math.min(lastCheckedIndex.current, index),
                          Math.max(lastCheckedIndex.current, index)];
      const range = rows.slice(from, to + 1).map((row) => row.id);
      setCheckedIds((current) => new Set([...current, ...range]));
    } else {
      toggleChecked(post.id);
    }
    lastCheckedIndex.current = index;
  }

  const needingApproval = rows.filter(
    (post) => !post.approved && ["draft", "scheduled"].includes(post.post_status));

  // Wave 13B keyboard queue: j/k move, x select, Shift+A all/none,
  // a approve (selection, else the focused post). Typing-safe.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (target.isContentEditable ||
          ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))) return;
      if (document.querySelector("dialog[open]")) return;
      const cards = [...document.querySelectorAll<HTMLElement>("[data-post-card]")];
      if (!cards.length) return;
      const current = target?.closest?.("[data-post-card]") as HTMLElement | null;
      const index = current ? cards.indexOf(current) : -1;
      const key = event.key.toLowerCase();
      if (key === "j" || key === "k") {
        event.preventDefault();
        const next = cards[Math.min(cards.length - 1, Math.max(0, index + (key === "j" ? 1 : -1)))];
        next?.querySelector<HTMLElement>("[data-post-open]")?.focus();
        scrollIntoViewSafe(next, { block: "center" });
      } else if (event.key === "A") {
        event.preventDefault();
        setCheckedIds(checkedIds.size === rows.length && rows.length
          ? new Set() : new Set(rows.map((row) => row.id)));
      } else if (key === "x" && current) {
        event.preventDefault();
        toggleChecked(Number(current.dataset.postCard));
      } else if (key === "a" && !saving && !busy) {
        const ids = checkedIds.size ? [...checkedIds]
          : current ? [Number(current.dataset.postCard)] : [];
        if (ids.length) { event.preventDefault(); runBulk("approve", ids); }
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, checkedIds, saving, busy]);

  const context = (post: Post) => [
    agentNames[post.agent_id] || "Agent #" + post.agent_id,
    pageNames[post.page_id] || "Page #" + post.page_id,
  ].join(" · ");
  const blocked = saving || busy;

  return (
    <section className="space-y-4" aria-label="Saved content">
      {confirmElement}
      <ToastStack toasts={undoToasts} dismiss={dismissUndo} pause={pauseToast} resume={resumeToast} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{calendar ? "Post queue" : "Saved content"}</h2>
        <button className="action" onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Content views">
        {tabs.map(([key, label]) => (
          <button aria-pressed={view === key} className={"action " + (view === key ? "action-primary" : "")} key={key} onClick={() => {
            if (key !== view) askLeave(() => {
              setView(key);
              setCheckedIds(new Set());
              setBulkResults([]);
              setOffset(0);
              setSelected(null);
              setNotice("");
            });
          }}>{label}</button>
        ))}
      </div>
      <form className="flex gap-2" onSubmit={(event) => {
        event.preventDefault();
        setOffset(0);
        setQuery(search);
      }}>
        <label className="sr-only" htmlFor="post-search">Search saved posts</label>
        <input id="post-search" type="search" className="field min-w-0" placeholder="Search posts — results as you type…" value={search}
          onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") { setSearch(""); setOffset(0); setQuery(""); } }} />
        {search ? (
          <button type="button" className="action" onClick={() => { setSearch(""); setOffset(0); setQuery(""); }}>Clear</button>
        ) : (
          <button className="action">Search</button>
        )}
      </form>
      {calendar ? (
        <div className="space-y-2">
          <DateRangePresets from={from} through={through} onPick={(f, t) => { setFrom(f); setThrough(t); setOffset(0); }} />
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm">From date<input type="date" className="field mt-1" value={from} onChange={(event) => {
            setFrom(event.target.value);
            setOffset(0);
          }} /></label>
          <label className="text-sm">Through date<input type="date" className="field mt-1" value={through} onChange={(event) => {
            setThrough(event.target.value);
            setOffset(0);
          }} /></label>
        </div>
        </div>
      ) : null}
      <p className="text-xs text-muted">Times shown in {zone}. Keyboard: <kbd>j</kbd>/<kbd>k</kbd> move, <kbd>x</kbd> select, <kbd>Shift+A</kbd> select all, <kbd>a</kbd> approve. Shift-click checkboxes to select a range.</p>
      {rowsDropped > 0 ? (
        <p role="alert" className="rounded-xl bg-[color-mix(in_srgb,var(--warning)_9%,transparent)] p-3 text-sm text-warning">
          {droppedNote(rowsDropped, "post")}{" "}
          <button type="button" className="underline" onClick={() => void refresh()}>Try again</button>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="rounded-xl bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger">
          {error}{" "}
          <button type="button" className="underline" onClick={() => void refresh()}>Try again</button>
        </p>
      ) : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {loading ? <p role="status" className="text-sm text-muted">Loading posts…</p> : null}
      {/* Wave 73: EmptyState look inlined — importing EmptyState
          (and its HelpTip chain) into this lazy chunk pushed the
          scheduler route, which preloads it, under perf headroom. */}
      {!loading && !rows.length && !error ? (
        <div className="flex flex-col items-center gap-1.5 rounded-2xl border border-dashed border-stroke-2 bg-surface px-6 py-10 text-center">
          <span aria-hidden="true" className="mb-1 flex h-11 w-11 items-center justify-center rounded-full border border-stroke bg-inset text-success">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 13 6 5h12l3 8v6H3Zm0 0h6l1.5 2h3L15 13h6" /></svg>
          </span>
          <p className="text-[15px] font-semibold tracking-tight text-foreground">No posts in this view</p>
          <p className="max-w-md text-sm leading-relaxed text-muted">Posts you create or schedule will show up here. Try another view above, or create your first one.</p>
          <span className="mt-3"><Link href="/studio?tab=ai" className="action action-primary">Create content in Studio</Link></span>
        </div>
      ) : null}
      {rows.length ? (
        <div className="space-y-3 rounded-xl border border-stroke bg-surface p-3" aria-label="Bulk actions">
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input type="checkbox"
                checked={rows.every((post) => checkedIds.has(post.id))}
                onChange={(event) => setCheckedIds(event.target.checked
                  ? new Set(rows.map((post) => post.id)) : new Set())} />
              Select all on this page
            </label>
            <span className="text-sm text-muted" role="status">
              {checkedIds.size} selected
            </span>
            {needingApproval.length && !checkedIds.size ? (
              <>
                <button type="button" className="action action-primary" disabled={blocked}
                  onClick={() => runBulk("approve", needingApproval.map((post) => post.id))}>
                  Approve all needing approval ({needingApproval.length})
                </button>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => setCheckedIds(new Set(needingApproval.map((post) => post.id)))}>
                  Select needing approval
                </button>
              </>
            ) : null}
            {checkedIds.size ? (
              <>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => runBulk("approve")}>Approve selected</button>
                <span className="flex flex-wrap gap-1" role="group" aria-label="Move selected">
                  {([["−1 day", -1440], ["+1 day", 1440], ["+7 days", 10080]] as const).map(([label, mins]) => (
                    <button key={label} type="button" className="action" disabled={blocked}
                      title="Move every selected scheduled post by this much (approval unchanged)"
                      onClick={() => runBulk("shift", undefined, mins)}>
                      Move {label}
                    </button>
                  ))}
                </span>
                <button type="button" className="action" disabled={blocked}
                  title="Cancel keeps the posts and their history; delete removes them"
                  onClick={() => runBulk("cancel")}>Cancel selected</button>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => runBulk("delete")}>Delete selected</button>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => { setCheckedIds(new Set()); setBulkResults([]); }}>Clear</button>
              </>
            ) : null}
          </div>
          {checkedIds.size ? (
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-56 flex-1 text-sm">
                <label className="block">
                  Schedule / reschedule selected to ({zone})
                  <input type="datetime-local" className="field mt-1" value={bulkWhen}
                    onChange={(event) => setBulkWhen(event.target.value)} />
                </label>
                <div className="mt-1.5"><DateTimePresets value={bulkWhen} zone={zone} onPick={setBulkWhen} /></div>
              </div>
              <label className="w-36 text-sm">
                Stagger (minutes apart)
                <input type="number" min={0} max={1440} className="field mt-1" value={bulkStagger}
                  onChange={(event) => setBulkStagger(event.target.value)} />
              </label>
              <button type="button" className="action action-primary" disabled={!bulkWhen || blocked}
                onClick={() => runBulk("schedule")}>Schedule selected</button>
            </div>
          ) : null}
          {bulkPreview ? (
            <div className="space-y-2 rounded-lg border border-[color-mix(in_srgb,var(--warning)_50%,transparent)] bg-[color-mix(in_srgb,var(--warning)_10%,transparent)] p-3"
              role="alert">
              <p className="text-sm">Before applying: {bulkPreviewSummary(bulkPreview.preview)}</p>
              <ul className="space-y-1 text-xs text-muted">
                {bulkPreview.preview.results
                  .filter((r) => !r.ok || r.conflicts_with?.length)
                  .map((r) => (
                    <li key={r.id}>
                      Post #{r.id}: {r.ok
                        ? `would conflict with ${r.conflicts_with!.map((c) => `#${c}`).join(", ")}`
                        : r.error}
                    </li>
                  ))}
              </ul>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="action action-primary" disabled={blocked}
                  onClick={() => void applyBulk(
                    bulkPreview.action, bulkPreview.ids,
                    bulkPreview.shiftMinutes, true)}>
                  Apply anyway
                </button>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => setBulkPreview(null)}>
                  Keep current times
                </button>
              </div>
            </div>
          ) : null}
          {bulkResults.length ? (
            <ul className="space-y-1 text-sm" aria-label="Bulk action results">
              {bulkResults.map((result) => (
                <li key={result.id} className={result.ok ? "text-success" : "text-danger"}>
                  Post #{result.id}: {result.ok
                    ? `done${result.post_status ? ` (${result.post_status})` : ""}` +
                      (result.conflicts_with?.length
                        ? ` — conflict with ${result.conflicts_with.map((c) => `#${c}`).join(", ")}`
                        : "")
                    : result.error || "failed"}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      <div ref={listTopRef} aria-hidden="true" />
      {rows.length ? <div className="cv-grid grid gap-3 sm:grid-cols-2">
        {rows.map((post, postIndex) => (
          <article className="panel min-w-0" key={post.id} data-post-card={post.id}>
            <div className="flex items-center justify-between gap-2">
              <span className="flex flex-wrap items-center gap-2">
                <span className="status-pill">{post.post_status}{!post.approved && !immutable.has(post.post_status) ? " · approval needed" : ""}</span>
                {post.instagram_status === "failed" ? <InstagramFailedBadge /> : null}
                {post.instagram_status === "published" ? <span className="status-pill">Instagram published</span> : null}
              </span>
              <label className="flex min-h-11 items-center gap-2 text-sm">
                <input type="checkbox" checked={checkedIds.has(post.id)}
                  onChange={(event) => handleCheck(post, postIndex,
                    Boolean((event.nativeEvent as MouseEvent).shiftKey))}
                  aria-label={"Select post " + post.id + " for bulk actions"} />
                Select
              </label>
            </div>
            <button type="button" data-post-open className="block w-full min-w-0 text-left" onClick={() => {
              if (post.id !== selected?.id) askLeave(() => selectPost(post));
            }} aria-label={"Open post " + post.id}>
              <p className="mt-3 line-clamp-3 whitespace-pre-wrap break-words text-sm">{post.content || "Content unavailable"}</p>
              <p className="mt-3 text-xs text-muted">{context(post)}</p>
              <p className="mt-1 text-xs text-muted">{formatWhen(post.published_time || post.scheduled_time, zone)}</p>
              {post.error_message ? <p className="mt-2 line-clamp-2 text-xs text-danger">{post.error_message}</p> : null}
            </button>
            {post.instagram_status === "failed" ? (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <InstagramRetryButton postId={post.id} onResult={instagramRetryResult} />
                <span className="text-xs text-muted">Facebook is live; only Instagram is retried.</span>
              </div>
            ) : null}
          </article>
        ))}
      </div> : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button className="action" disabled={!offset || loading} onClick={() => { setOffset(Math.max(0, offset - pageSize)); scrollIntoViewSafe(listTopRef.current, { block: "start" }); }}>Previous</button>
        <span className="flex items-center gap-3">
          <span className="text-xs text-muted">Page {offset / pageSize + 1}</span>
          <label className="flex items-center gap-1 text-xs text-muted">Per page
            <select className="field min-h-11" value={pageSize} aria-label="Posts per page"
              onChange={(event) => { setStoredPageSize(Number(event.target.value)); setOffset(0); }}>
              {PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        </span>
        <button className="action" disabled={rows.length < pageSize || loading} onClick={() => { setOffset(offset + pageSize); scrollIntoViewSafe(listTopRef.current, { block: "start" }); }}>Next</button>
      </div>
      {selected ? (
        <article ref={editor} tabIndex={-1} className="panel scroll-m-5 space-y-4" aria-label={"Post " + selected.id + " editor"}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-semibold">Post #{selected.id} · {selected.content_type.replaceAll("_", " ")}</h3>
            <button className="action" disabled={blocked} onClick={() => askLeave(() => setSelected(null))}>Close editor</button>
          </div>
          <p className="text-sm text-foreground/70">{context(selected)} · {formatWhen(selected.published_time || selected.scheduled_time, zone)}</p>
          {selected.instagram_status === "failed" ? (
            <div className="flex flex-wrap items-center gap-2">
              <InstagramFailedBadge />
              <InstagramRetryButton postId={selected.id} onResult={instagramRetryResult} />
              <span className="text-xs text-muted">Facebook is live; only the Instagram copy is retried.</span>
            </div>
          ) : selected.instagram_status === "published" ? (
            <p className="text-sm text-muted">Instagram: published{selected.instagram_media_id ? ` (media ${selected.instagram_media_id})` : ""}.</p>
          ) : null}
          <MediaPreview urls={selected.media_urls?.length ? selected.media_urls : [selected.media_url]} caption="Content preview" />
          {immutable.has(selected.post_status) ? (
            <p className="whitespace-pre-wrap break-words text-sm">{text}</p>
          ) : (
            <label className="block text-sm">Caption<textarea className="field mt-2" rows={6} value={text} onChange={(event) => setText(event.target.value)} /></label>
          )}
          {selected.post_status === "uncertain" ? (
            <div className="space-y-3 rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_6%,transparent)] p-4">
              <p className="text-sm">Facebook may have accepted this post. Check the Page before resolving the delivery.</p>
              <label className="flex min-h-11 items-center gap-3 text-sm"><input type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} />I checked the Facebook Page</label>
              <label className="block text-sm">Facebook post ID<input className="field mt-2" value={platformId} onChange={(event) => setPlatformId(event.target.value)} placeholder="Required for a published post" /></label>
              <div className="flex flex-wrap gap-2">
                <button className="action" disabled={!checked || !platformId.trim() || blocked} onClick={() => void reconcile("published")}>Confirm published</button>
                <button className="action" disabled={!checked || blocked} onClick={() => void reconcile("not_published")}>Confirm unpublished and reopen draft</button>
              </div>
            </div>
          ) : null}
          {!immutable.has(selected.post_status) ? (
            <>
              <div className="flex flex-wrap gap-2">
                <button className="action" disabled={blocked || !text.trim()} onClick={() => void update({ content: text })}>Save edits</button>
                {selected.post_status === "draft" || selected.post_status === "scheduled" ? (
                  <button className="action action-primary" disabled={blocked || !text.trim()} onClick={() => void update({ content: text, approved: true })}>Save and approve</button>
                ) : null}
                {selected.post_status === "draft" || selected.post_status === "scheduled" || selected.post_status === "queued" ? (
                  <button className="action" disabled={blocked} onClick={() => ask({
                    title: "Cancel this post?",
                    body: "You can reopen it as a draft later.",
                    confirmLabel: "Cancel post", danger: true,
                    onConfirm: () => void update({ post_status: "canceled", approved: false }),
                  })}>Cancel post</button>
                ) : (
                  <button className="action action-primary" disabled={blocked} onClick={() => void update({ content: text, post_status: "draft", approved: false, scheduled_time: null })}>Reopen as draft</button>
                )}
              </div>
              {selected.post_status !== "canceled" && selected.post_status !== "failed" ? (
                <>
                  <div className="text-sm">
                    <label className="block">New publishing time ({zone})<input type="datetime-local" className="field mt-2" value={schedule} onChange={(event) => setSchedule(event.target.value)} /></label>
                    <div className="mt-1.5"><DateTimePresets value={schedule} zone={zone} onPick={setSchedule} /></div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button className="action" disabled={!schedule || blocked || !text.trim()} onClick={() => {
                      try {
                        const iso = localInputToUtc(schedule, zone);
                        assertFutureSchedule(iso);
                        void update({ content: text, scheduled_time: iso, post_status: "scheduled", approved: true });
                      } catch (cause) {
                        setError(cause instanceof Error ? cause.message : "Invalid schedule.");
                      }
                    }}>Save and schedule</button>
                    <button className="action" disabled={blocked || !text.trim()} onClick={() => ask({
                      title: "Publish this reviewed content to Facebook now?",
                      confirmLabel: "Publish now",
                      onConfirm: () => void update({ content: text, approved: true, post_status: "queued", scheduled_time: null }),
                    })}>Publish now</button>
                  </div>
                </>
              ) : null}
            </>
          ) : null}
        </article>
      ) : null}
      {/* Wave 100: live region pre-exists (wave 79 pattern); toast is
          pointer-events-none — bottom-centre it covered Publish now
          and swallowed the click. It has no controls. */}
      <div aria-live="polite">
        {toast ? (
          <div
            className={`pointer-events-none fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+1rem)] z-30 mx-auto max-w-md rounded-xl border border-stroke bg-surface p-3 text-sm shadow-lg md:bottom-6 ${toast.ok ? "text-success" : "text-danger"}`}
          >
            {toast.message}
          </div>
        ) : null}
      </div>
    </section>
  );
}
