"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import Link from "next/link";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";

type Row = {
  comment_internal_id: number;
  comment_id: string;
  post_id: number;
  agent_id: number;
  agent_name: string;
  author?: string | null;
  content: string;
  like_count: number;
  pinned: boolean;
  reply_status: string;
  created_at?: string | null;
};

export function TopCommentsClient(props: { userId: number }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [dropped, setDropped] = useState(0);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErr(null);
    try {
      const res: unknown = await apiGetJson(
        `/dashboard/top-comments?user_id=${props.userId}&limit=15`, { signal });
      if (signal?.aborted) return;
      // Wave 69: whole payload wrong = honest error + Refresh;
      // bad comment rows drop + count, good rows render.
      if (!isRec(res) || !Array.isArray(res.rows)) {
        throw new Error("Top comments could not be loaded — try Refresh in a moment.");
      }
      const cleaned = cleanRows(res.rows, (row) => {
        const id = idNum(row.comment_internal_id);
        if (id === null) return null;
        return {
          comment_internal_id: id,
          comment_id: str(row.comment_id, "", 200),
          post_id: num(row.post_id), agent_id: num(row.agent_id),
          agent_name: str(row.agent_name, "Agent", 200),
          author: typeof row.author === "string" ? row.author.slice(0, 200) : null,
          content: str(row.content, "", 10000),
          like_count: num(row.like_count), pinned: bool(row.pinned),
          reply_status: str(row.reply_status, "", 50),
          created_at: typeof row.created_at === "string" ? row.created_at : null,
        } satisfies Row;
      }, (row) => row.comment_internal_id);
      setRows(cleaned.rows);
      setDropped(cleaned.dropped);
    } catch (e: unknown) {
      if (signal?.aborted) return;
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to load top comments");
      setRows([]);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [props.userId]);

  // Wave 21: this panel sits below the fold; fetching on mount made
  // the dashboard pay for it before first paint settled. Load when it
  // nears the viewport (or on Refresh, whichever comes first).
  const hostRef = useRef<HTMLDivElement>(null);
  const [started, setStarted] = useState(false);
  useEffect(() => {
    const host = hostRef.current;
    if (!host || started) return;
    if (typeof IntersectionObserver === "undefined") {
      const kickoff = window.setTimeout(() => setStarted(true), 0);
      return () => window.clearTimeout(kickoff);
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setStarted(true);
          observer.disconnect();
        }
      },
      { rootMargin: "400px 0px" },
    );
    observer.observe(host);
    return () => observer.disconnect();
  }, [started]);

  useEffect(() => {
    if (!started) return;
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh, started]);

  async function pin(id: number, pinned: boolean) {
    setErr(null);
    // Optimistic pin/unpin with rollback (Wave 21).
    setRows((rs) => rs.map((r) => (r.comment_internal_id === id ? { ...r, pinned: !pinned } : r)));
    try {
      await apiPostJson(`/comments/${id}/${pinned ? "unpin" : "pin"}`, {});
    } catch (e: unknown) {
      setRows((rs) => rs.map((r) => (r.comment_internal_id === id ? { ...r, pinned } : r)));
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to update pin");
    }
  }

  return (
    <div ref={hostRef} className="rounded-2xl border border-stroke bg-surface">
      <div className="flex items-center justify-between gap-4 border-b border-stroke px-5 py-4">
        <div className="min-w-0 text-sm text-foreground/70">Top Comments (pin from dashboard)</div>
        <button
          type="button"
          onClick={() => { setStarted(true); void refresh(); }}
          disabled={loading}
          className="min-h-11 shrink-0 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
        >
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </div>
      {err ? <div role="alert" className="px-5 py-3 text-xs text-danger">{err}{" "}
        <button type="button" className="underline" onClick={() => void refresh()}>Try again</button></div> : null}
      {dropped > 0 ? <div role="alert" className="px-5 py-3 text-xs text-warning">
        {droppedNote(dropped, "comment")}{" "}
        <button type="button" className="underline" onClick={() => void refresh()}>Try again</button></div> : null}

      <div className="overflow-x-auto">
        <table className="w-full table-fixed text-left text-sm">
          <caption className="sr-only">Top comments, with pin actions</caption>
          <thead className="text-xs text-muted-2">
            <tr>
              <th scope="col" className="px-5 py-3 font-medium">Comment</th>
              <th scope="col" className="px-5 py-3 font-medium">Likes</th>
              <th scope="col" className="px-5 py-3 font-medium">Pinned</th>
              <th scope="col" className="px-5 py-3 font-medium">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-stroke">
            {rows.map((r) => (
              <tr key={r.comment_internal_id} className="text-foreground/80 align-top">
                <td data-label="Comment" className="px-5 py-4">
                  <div className="text-xs text-muted-2">
                    {r.agent_name} | Post {r.post_id} | {r.author || "-"}
                  </div>
                  <div className="mt-1 max-w-[660px] text-sm text-foreground/85">
                    {r.content.length > 220 ? `${r.content.slice(0, 220)}...` : r.content}
                  </div>
                </td>
                <td data-label="Likes" className="px-5 py-4 text-xs text-muted">{r.like_count}</td>
                <td data-label="Pinned" className="px-5 py-4 text-xs text-muted">{r.pinned ? "yes" : "no"}</td>
                <td data-label="Action" className="px-5 py-4">
                  <button
                    type="button"
                    onClick={() => pin(r.comment_internal_id, r.pinned)}
                    className={[
                      "rounded-xl px-3 py-2 text-xs font-medium transition",
                      "border border-stroke",
                      r.pinned ? "bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] text-warning hover:bg-[color-mix(in_srgb,var(--warning)_15%,transparent)]" : "bg-surface text-foreground/80 hover:bg-surface-2",
                    ].join(" ")}
                  >
                    {r.pinned ? "Unpin" : "Pin"}
                  </button>
                </td>
              </tr>
            ))}
            {loading && rows.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-5 py-6">
                  <div role="status" aria-busy="true" className="space-y-2">
                    <span className="sr-only">Loading top comments…</span>
                    <div aria-hidden="true" className="skeleton h-10 rounded-xl bg-surface-2" />
                    <div aria-hidden="true" className="skeleton h-10 rounded-xl bg-surface-2" />
                  </div>
                </td>
              </tr>
            ) : null}
            {rows.length === 0 && !loading && !err ? (
              <tr>
                <td colSpan={4} className="px-5 py-10 text-center text-sm text-muted">
                  No comments yet. Once your Pages receive comments, the most-liked ones will
                  appear here so you can pin the best of them.
                  <span className="mt-3 flex flex-wrap justify-center gap-2">
                    <Link href="/studio?tab=manual" className="action action-primary min-h-11">Create a post</Link>
                    <Link href="/comments" className="action min-h-11">Open Comments</Link>
                  </span>
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}

