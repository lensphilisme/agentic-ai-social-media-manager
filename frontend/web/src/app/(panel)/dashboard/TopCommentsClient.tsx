"use client";

import { useCallback, useEffect, useState } from "react";

import { apiGetJson, apiPostJson } from "@/lib/api";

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
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErr(null);
    try {
      const res = await apiGetJson<{ rows: Row[] }>(`/dashboard/top-comments?user_id=${props.userId}&limit=15`, { signal });
      if (signal?.aborted) return;
      setRows(res.rows || []);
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

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh]);

  async function pin(id: number, pinned: boolean) {
    setErr(null);
    try {
      await apiPostJson(`/comments/${id}/${pinned ? "unpin" : "pin"}`, {});
      setRows((rs) => rs.map((r) => (r.comment_internal_id === id ? { ...r, pinned: !pinned } : r)));
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to update pin");
    }
  }

  return (
    <div className="rounded-2xl border border-stroke bg-surface">
      <div className="flex items-center justify-between gap-4 border-b border-stroke px-5 py-4">
        <div className="min-w-0 text-sm text-foreground/70">Top Comments (pin from dashboard)</div>
        <button
          type="button"
          onClick={() => void refresh()}
          disabled={loading}
          className="min-h-11 shrink-0 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
        >
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </div>
      {err ? <div className="px-5 py-3 text-xs text-danger">{err}</div> : null}

      <div className="overflow-x-auto">
        <table className="w-full table-fixed text-left text-sm">
          <thead className="text-xs text-muted-2">
            <tr>
              <th className="px-5 py-3 font-medium">Comment</th>
              <th className="px-5 py-3 font-medium">Likes</th>
              <th className="px-5 py-3 font-medium">Pinned</th>
              <th className="px-5 py-3 font-medium">Action</th>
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
                      r.pinned ? "bg-amber-300/10 text-warning hover:bg-amber-300/15" : "bg-surface text-foreground/80 hover:bg-surface-2",
                    ].join(" ")}
                  >
                    {r.pinned ? "Unpin" : "Pin"}
                  </button>
                </td>
              </tr>
            ))}
            {rows.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-5 py-10 text-center text-sm text-muted">
                  No comments yet. Once your Pages receive comments, the most-liked ones will
                  appear here so you can pin the best of them.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}

