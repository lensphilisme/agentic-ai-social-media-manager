"use client";

// Wave 17: analytics tables adopt FormKit SortHeader/Pager (the page
// itself stays a server component; rows arrive as plain props).
import { useMemo, useState, type ReactNode } from "react";
import { Pager, SortHeader } from "@/components/FormKit";
import { paginate, readPref, sortRows, writePref, type SortDir } from "@/lib/form-utils";
import { formatWhen } from "@/lib/display-time";

function useSortPage<T>(
  rows: readonly T[],
  keys: Record<string, (row: T) => string | number | null | undefined>,
  initialKey: string,
  prefKey: string,
) {
  const [sortKey, setSortKey] = useState(initialKey);
  const [dir, setDir] = useState<SortDir>("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(() =>
    typeof window === "undefined" ? 10 : readPref<number>(prefKey, 10));
  const sorted = useMemo(
    () => sortRows(rows, keys[sortKey] ?? keys[initialKey], dir),
    // keys is a fresh literal each render; sortKey/dir/rows drive it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, sortKey, dir],
  );
  const view = paginate(sorted, page, pageSize);
  const header = (label: string, key: string) => (
    <SortHeader label={label} active={sortKey === key} dir={dir}
      onSort={() => {
        if (sortKey === key) setDir(dir === "asc" ? "desc" : "asc");
        else { setSortKey(key); setDir("desc"); }
        setPage(1);
      }} />
  );
  const pager = (
    <Pager page={view.page} totalPages={view.totalPages} from={view.from}
      to={view.to} total={view.total} pageSize={pageSize}
      onPage={setPage}
      onPageSize={(size) => { setPageSize(size); writePref(prefKey, size); setPage(1); }} />
  );
  return { view, header, pager };
}

export type TopPostRow = {
  post_id: number;
  snippet?: string | null;
  platform_post_id?: string | null;
  content_type: string;
  template_key?: string | null;
  measured?: boolean;
  engagement_points: number;
  engagement_rate?: number | null;
  impressions?: number | null;
  stale?: boolean;
  measured_at?: string | null;
  published_time?: string | null;
  href: string;
};

export function TopPostsTable({ posts, zone, empty }: {
  posts: TopPostRow[]; zone: string; empty: ReactNode;
}) {
  const { view, header, pager } = useSortPage(posts, {
    post: (p) => p.post_id,
    type: (p) => p.content_type,
    engagement: (p) => (p.measured === false ? null : p.engagement_points),
    published: (p) => p.published_time ?? null,
  }, "engagement", "agentic:analytics:top-posts:page-size");
  if (!posts.length) return <div className="px-5 py-6">{empty}</div>;
  return (
    <>
      <div className="overflow-x-auto">
        <table className="min-w-[980px] w-full text-left text-sm">
          <caption className="sr-only">Top posts by engagement. Activate a column heading to sort.</caption>
          <thead className="text-xs text-muted-2">
            <tr>
              {header("Post", "post")}
              {header("Type", "type")}
              {header("Engagement", "engagement")}
              {header("Published", "published")}
            </tr>
          </thead>
          <tbody className="divide-y divide-stroke">
            {view.rows.map((p) => (
              <tr key={p.post_id} className="text-foreground/80">
                <td data-label="Post" className="px-5 py-4">
                  <div className="font-medium text-foreground">Post {p.post_id}</div>
                  {p.snippet ? <div className="mt-1 break-words text-xs text-muted">“{p.snippet}”</div> : null}
                  <div className="mt-1 font-mono text-xs text-muted-2">{p.platform_post_id || "-"}</div>
                  <a href={p.href} className="action mt-2"
                    aria-label={`View insights for post ${p.post_id}`}>View insights</a>
                </td>
                <td data-label="Type" className="px-5 py-4 text-xs text-muted">
                  {p.content_type}
                  {p.template_key ? <span className="mt-1 block break-words font-mono">{p.template_key}</span> : null}
                </td>
                <td data-label="Engagement" className="px-5 py-4 text-xs text-muted">
                  {p.measured === false ? (
                    <span>Not measured yet</span>
                  ) : (
                    <>
                      {p.engagement_points} points · {p.impressions ? `${(Number(p.engagement_rate || 0) * 100).toFixed(2)}% of viewers reacted` : "no view count"}
                      {p.stale && p.measured_at ? (
                        <span className="mt-1 block">Last checked {formatWhen(p.measured_at, zone)} — refresh for current numbers</span>
                      ) : null}
                    </>
                  )}
                </td>
                <td data-label="Published" className="px-5 py-4 text-xs text-muted">
                  {p.published_time ? formatWhen(p.published_time, zone) : "-"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pager}
    </>
  );
}

export type TemplateRow = {
  template_key: string;
  kind: string;
  posts: number;
  mean_engagement_rate?: number | null;
};

export function TemplatePerfTable({ templates, empty }: {
  templates: TemplateRow[]; empty: ReactNode;
}) {
  const { view, header, pager } = useSortPage(templates, {
    template: (t) => t.template_key,
    kind: (t) => t.kind,
    posts: (t) => t.posts,
    mean: (t) => t.mean_engagement_rate ?? null,
  }, "mean", "agentic:analytics:templates:page-size");
  if (!templates.length) return <div className="px-5 py-6">{empty}</div>;
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Template performance by mean engagement rate. Activate a column heading to sort.</caption>
          <thead className="text-xs text-muted-2">
            <tr>
              {header("Template", "template")}
              {header("Kind", "kind")}
              {header("Posts", "posts")}
              {header("Mean engagement", "mean")}
            </tr>
          </thead>
          <tbody className="divide-y divide-stroke">
            {view.rows.map((t) => (
              <tr key={`${t.kind}:${t.template_key}`} className="text-foreground/80">
                <td data-label="Template" className="px-5 py-4 font-mono text-xs text-foreground">{t.template_key}</td>
                <td data-label="Kind" className="px-5 py-4 text-xs text-muted">{t.kind}</td>
                <td data-label="Posts" className="px-5 py-4 text-xs text-muted">{t.posts}</td>
                <td data-label="Mean engagement" className="px-5 py-4 text-xs text-muted">
                  {(Number(t.mean_engagement_rate || 0) * 100).toFixed(2)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pager}
    </>
  );
}
