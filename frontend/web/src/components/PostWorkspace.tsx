"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { assertFutureSchedule, dateRange, formatWhen, localInputToUtc, utcToLocalInput } from "@/lib/display-time";
import { MediaPreview } from "./MediaPreview";
import { InstagramFailedBadge, InstagramRetryButton } from "./InstagramRetryButton";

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
const pageSize = 20;

export function PostWorkspace({
  initialView = "draft", initialPostId, calendar = false, revision = 0, zone, agentNames, pageNames,
}: Props) {
  const [view, setView] = useState(initialView);
  const [rows, setRows] = useState<Post[]>([]);
  const [selected, setSelected] = useState<Post | null>(null);
  const [text, setText] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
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
  const [bulkResults, setBulkResults] = useState<{ id: number; ok: boolean; error?: string; post_status?: string }[]>([]);
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const editor = useRef<HTMLElement>(null);
  const mutation = useRef(false);
  const attemptedEdit = useRef<{ id: number; revision: number; content: string } | null>(null);
  const dirty = Boolean(selected && text !== selected.content);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        status: filters[view], limit: String(pageSize), offset: String(offset), q: query,
        ...dateRange(from, through, zone),
      });
      if (view === "review") params.set("approved", "false");
      if (calendar && view === "scheduled") params.set("order", "scheduled");
      const posts = await apiGetJson<Post[]>("/posts?" + params, { signal });
      if (!signal?.aborted) {
        setRows(posts);
        setError("");
      }
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Could not load posts.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [calendar, from, offset, query, through, view, zone]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh, revision]);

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
    apiGetJson<Post>("/posts/" + initialPostId, { signal: request.signal })
      .then(selectPost)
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
      if (href && !href.startsWith("#") && !window.confirm("Leave this page with unsaved post changes?")) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", unload);
    document.addEventListener("click", navigation, true);
    return () => {
      window.removeEventListener("beforeunload", unload);
      document.removeEventListener("click", navigation, true);
    };
  }, [dirty]);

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
        const saved = await apiPatchJson<Post>("/posts/" + selected.id, {
          content: text, expected_revision: selected.revision,
        });
        setSelected((current) => current?.id === saved.id ? saved : current);
        setRows((current) => current.map((post) => post.id === saved.id ? saved : post));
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

  function canLeave() {
    return !mutation.current && (!dirty || window.confirm("Discard unsaved edits to this post?"));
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

  function instagramRetryResult(message: string, ok: boolean) {
    setToast({ message, ok });
    window.setTimeout(() => setToast(null), 8000);
    void refresh();
  }

  async function runBulk(action: "approve" | "schedule" | "delete") {
    const ids = [...checkedIds];
    if (!ids.length || mutation.current) return;
    if (action === "delete" && !window.confirm(
      `Delete ${ids.length} selected post${ids.length === 1 ? "" : "s"}? Published posts cannot be deleted and will be reported per item.`)) return;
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
    try {
      const data = await apiPostJson<{
        results: { id: number; ok: boolean; error?: string; post_status?: string }[];
        succeeded: number; failed: number;
      }>("/posts/bulk", {
        action, ids, scheduled_time: scheduledTime ?? null,
        stagger_minutes: Math.max(0, Math.min(1440, Number(bulkStagger) || 0)),
      });
      setBulkResults(data.results);
      // Keep only the failures selected so they can be fixed and retried.
      setCheckedIds(new Set(data.results.filter((r) => !r.ok).map((r) => r.id)));
      setNotice(`Bulk ${action}: ${data.succeeded} succeeded, ${data.failed} failed.`);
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

  const context = (post: Post) => [
    agentNames[post.agent_id] || "Agent #" + post.agent_id,
    pageNames[post.page_id] || "Page #" + post.page_id,
  ].join(" · ");
  const blocked = saving || busy;

  return (
    <section className="space-y-4" aria-label="Saved content">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{calendar ? "Post queue" : "Saved content"}</h2>
        <button className="action" onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Content views">
        {tabs.map(([key, label]) => (
          <button aria-pressed={view === key} className={"action " + (view === key ? "action-primary" : "")} key={key} onClick={() => {
            if (key !== view && canLeave()) {
              setView(key);
              setCheckedIds(new Set());
              setBulkResults([]);
              setOffset(0);
              setSelected(null);
              setNotice("");
            }
          }}>{label}</button>
        ))}
      </div>
      <form className="flex gap-2" onSubmit={(event) => {
        event.preventDefault();
        setOffset(0);
        setQuery(search);
      }}>
        <label className="sr-only" htmlFor="post-search">Search saved posts</label>
        <input id="post-search" className="field min-w-0" placeholder="Search posts…" value={search} onChange={(event) => setSearch(event.target.value)} />
        <button className="action">Search</button>
      </form>
      {calendar ? (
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
      ) : null}
      <p className="text-xs text-muted">Times shown in {zone}.</p>
      {error ? <p role="alert" className="rounded-xl bg-rose-300/10 p-3 text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {loading ? <p role="status" className="text-sm text-muted">Loading posts…</p> : null}
      {!loading && !rows.length && !error ? (
        <div className="panel text-sm text-muted">No posts in this view. <Link className="inline-flex min-h-11 items-center px-1 align-middle underline" href="/studio?tab=ai">Create content in Studio</Link>.</div>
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
            {checkedIds.size ? (
              <>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => void runBulk("approve")}>Approve selected</button>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => void runBulk("delete")}>Delete selected</button>
                <button type="button" className="action" disabled={blocked}
                  onClick={() => { setCheckedIds(new Set()); setBulkResults([]); }}>Clear</button>
              </>
            ) : null}
          </div>
          {checkedIds.size ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="min-w-56 flex-1 text-sm">
                Schedule / reschedule selected to ({zone})
                <input type="datetime-local" className="field mt-1" value={bulkWhen}
                  onChange={(event) => setBulkWhen(event.target.value)} />
              </label>
              <label className="w-36 text-sm">
                Stagger (minutes apart)
                <input type="number" min={0} max={1440} className="field mt-1" value={bulkStagger}
                  onChange={(event) => setBulkStagger(event.target.value)} />
              </label>
              <button type="button" className="action action-primary" disabled={!bulkWhen || blocked}
                onClick={() => void runBulk("schedule")}>Schedule selected</button>
            </div>
          ) : null}
          {bulkResults.length ? (
            <ul className="space-y-1 text-sm" aria-label="Bulk action results">
              {bulkResults.map((result) => (
                <li key={result.id} className={result.ok ? "text-success" : "text-danger"}>
                  Post #{result.id}: {result.ok
                    ? `done${result.post_status ? ` (${result.post_status})` : ""}`
                    : result.error || "failed"}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {rows.length ? <div className="grid gap-3 sm:grid-cols-2">
        {rows.map((post) => (
          <article className="panel min-w-0" key={post.id}>
            <div className="flex items-center justify-between gap-2">
              <span className="flex flex-wrap items-center gap-2">
                <span className="status-pill">{post.post_status}{!post.approved && !immutable.has(post.post_status) ? " · approval needed" : ""}</span>
                {post.instagram_status === "failed" ? <InstagramFailedBadge /> : null}
                {post.instagram_status === "published" ? <span className="status-pill">Instagram published</span> : null}
              </span>
              <label className="flex min-h-11 items-center gap-2 text-sm">
                <input type="checkbox" checked={checkedIds.has(post.id)}
                  onChange={() => toggleChecked(post.id)}
                  aria-label={"Select post " + post.id + " for bulk actions"} />
                Select
              </label>
            </div>
            <button type="button" className="block w-full min-w-0 text-left" onClick={() => {
              if (post.id !== selected?.id && canLeave()) selectPost(post);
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
      <div className="flex justify-between gap-3">
        <button className="action" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Previous</button>
        <span className="self-center text-xs text-muted">Page {offset / pageSize + 1}</span>
        <button className="action" disabled={rows.length < pageSize || loading} onClick={() => setOffset(offset + pageSize)}>Next</button>
      </div>
      {selected ? (
        <article ref={editor} tabIndex={-1} className="panel scroll-m-5 space-y-4" aria-label={"Post " + selected.id + " editor"}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-semibold">Post #{selected.id} · {selected.content_type.replaceAll("_", " ")}</h3>
            <button className="action" disabled={blocked} onClick={() => {
              if (canLeave()) setSelected(null);
            }}>Close editor</button>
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
            <div className="space-y-3 rounded-xl border border-amber-300/30 bg-amber-300/5 p-4">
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
                  <button className="action" disabled={blocked} onClick={() => {
                    if (window.confirm("Cancel this post? You can reopen it as a draft later.")) {
                      void update({ post_status: "canceled", approved: false });
                    }
                  }}>Cancel post</button>
                ) : (
                  <button className="action action-primary" disabled={blocked} onClick={() => void update({ content: text, post_status: "draft", approved: false, scheduled_time: null })}>Reopen as draft</button>
                )}
              </div>
              {selected.post_status !== "canceled" && selected.post_status !== "failed" ? (
                <>
                  <label className="block text-sm">New publishing time ({zone})<input type="datetime-local" className="field mt-2" value={schedule} onChange={(event) => setSchedule(event.target.value)} /></label>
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
                    <button className="action" disabled={blocked || !text.trim()} onClick={() => {
                      if (window.confirm("Publish this reviewed content to Facebook now?")) {
                        void update({ content: text, approved: true, post_status: "queued", scheduled_time: null });
                      }
                    }}>Publish now</button>
                  </div>
                </>
              ) : null}
            </>
          ) : null}
        </article>
      ) : null}
      {toast ? (
        <div
          role="status"
          className={`fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+1rem)] z-30 mx-auto max-w-md rounded-xl border border-stroke bg-surface p-3 text-sm shadow-lg md:bottom-6 ${toast.ok ? "text-success" : "text-danger"}`}
        >
          {toast.message}
        </div>
      ) : null}
    </section>
  );
}
