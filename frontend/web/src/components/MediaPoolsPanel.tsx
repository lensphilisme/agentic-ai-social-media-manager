"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiDeleteJson, apiGetJson, friendlyApiError, friendlyNetworkError, mediaPreviewUrl } from "@/lib/api";
import { ToastStack, useToasts } from "@/components/FormKitToast";
import { ErrorRetry } from "@/components/Skeleton";
import { filterSortPoolItems, type PoolSort } from "@/lib/studio-speed";
import { bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";

type PoolItem = {
  id: number;
  pool_kind: string;
  label: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  media_url: string;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
  use_count: number;
};

type Pool = {
  count: number;
  min_items: number;
  ready: boolean;
  items: PoolItem[];
};


/**
 * Wave 66: one bad pool/item must not white-screen the panel.
 * Items without a usable id or media URL are dropped (counted);
 * wrong-typed fields fall back instead of crashing .toFixed /
 * rendering an object. A payload that is not {pools:{...}} at all
 * returns null so the caller shows the honest error + retry.
 */
function cleanPools(data: unknown): { pools: Record<string, Pool>; dropped: number } | null {
  if (!isRec(data) || !isRec(data.pools)) return null;
  const pools: Record<string, Pool> = {};
  let dropped = 0;
  for (const [kind, rawPool] of Object.entries(data.pools).slice(0, 20)) {
    if (!isRec(rawPool) || !Array.isArray(rawPool.items)) { dropped += 1; continue; }
    const cleaned = cleanRows<PoolItem>(rawPool.items, (row) => {
      const id = idNum(row.id);
      const mediaUrl = str(row.media_url, "", 2000);
      if (id === null || !mediaUrl) return null;
      return {
        id,
        pool_kind: str(row.pool_kind, kind, 60),
        label: str(row.label, "", 300),
        filename: str(row.filename, "Untitled upload", 300) || "Untitled upload",
        content_type: str(row.content_type, "", 120),
        size_bytes: Math.max(0, num(row.size_bytes, 0)),
        media_url: mediaUrl,
        width: numOrNull(row.width),
        height: numOrNull(row.height),
        duration_seconds: numOrNull(row.duration_seconds),
        use_count: Math.max(0, num(row.use_count, 0)),
      };
    }, (item) => item.id);
    dropped += cleaned.dropped;
    pools[kind] = {
      // Count what is actually shown: an API count that disagrees
      // with its own item list must not claim uploads not on screen.
      count: cleaned.rows.length,
      min_items: Math.max(0, num(rawPool.min_items, 1)),
      ready: bool(rawPool.ready),
      items: cleaned.rows,
    };
  }
  return { pools, dropped };
}

const POOL_COPY: Record<
  string,
  { title: string; blurb: string; accept: string; cta: string }
> = {
  product: {
    title: "Product pool",
    blurb:
      "Your own product screenshots or photos. The product-video motion template renders only from these — AI art never stands in for your product. One screenshot is enough to auto-render; three gives hero, close-up and feature shots.",
    accept: "image/png,image/jpeg,image/webp",
    cta: "Upload product screenshot",
  },
  footage: {
    title: "Footage pool",
    blurb:
      "Your own real video clips. The raw-footage comparison template puts two clips side by side — AI art never stands in for footage. Upload at least 2 clips (2s+, MP4/MOV/WebM) to enable it in autonomous rotation.",
    accept: "video/mp4,video/quicktime,video/webm",
    cta: "Upload footage clip",
  },
};

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1048576).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function MediaPoolsPanel() {
  const [pools, setPools] = useState<Record<string, Pool> | null>(null);
  const [dropped, setDropped] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [labels, setLabels] = useState<Record<string, string>>({});
  // Wave 29: per-pool search/sort + checkbox bulk delete + multi-file upload.
  const [poolQuery, setPoolQuery] = useState<Record<string, string>>({});
  const [poolSort, setPoolSort] = useState<Record<string, PoolSort>>({});
  const [checked, setChecked] = useState<Record<string, Set<number>>>({});
  const [uploadProgress, setUploadProgress] = useState("");
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();
  const fileRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const load = useCallback(async () => {
    try {
      const data = await apiGetJson<unknown>("/media-pools");
      const cleaned = cleanPools(data);
      if (!cleaned) {
        throw new Error("Your media pools came back in an unexpected shape, so nothing is shown rather than guessed. Try again in a moment.");
      }
      setPools(cleaned.pools);
      setDropped(cleaned.dropped);
      setError("");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not load your media pools.",
      );
    }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  async function upload(kind: string, files: File[]) {
    if (!files.length) return;
    setBusy(kind);
    setError("");
    const baseLabel = (labels[kind] || "").trim();
    const failed: string[] = [];
    let done = 0;
    // Sequential on purpose: the pool endpoint takes one file, and a
    // parallel burst would fight the free-tier backend. One bad file
    // never blocks the rest; failures are named at the end.
    for (const file of files) {
      setUploadProgress(files.length > 1 ? `Uploading ${done + 1} of ${files.length} — ${file.name}` : "");
      try {
        const form = new FormData();
        form.append("file", file);
        form.append("label", files.length > 1 && baseLabel ? `${baseLabel} ${done + 1}` : baseLabel);
        const res = await fetch(`/api/backend/media-pools/${kind}`, {
          method: "POST",
          credentials: "same-origin",
          body: form,
          signal: AbortSignal.timeout(180000),
        }).catch((cause: unknown) => { throw friendlyNetworkError(cause, "POST"); });
        if (!res.ok) throw new Error(friendlyApiError(res.status, await res.text().catch(() => "")));
        const cleaned = cleanPools(await res.json().catch(() => null));
        if (cleaned) { setPools(cleaned.pools); setDropped(cleaned.dropped); }
        done += 1;
      } catch {
        failed.push(file.name);
      }
    }
    setUploadProgress("");
    if (done) setLabels((prev) => ({ ...prev, [kind]: "" }));
    if (failed.length) {
      setError(`${done} uploaded. Could not upload: ${failed.join(", ")}. Check the file type/size and try those again.`);
    }
    setBusy("");
  }

  function removeMany(kind: string, ids: number[]) {
    if (!ids.length) return;
    const snapshot = pools;
    setError("");
    setChecked((cur) => ({ ...cur, [kind]: new Set() }));
    setPools((cur) => {
      if (!cur?.[kind]) return cur;
      const items = cur[kind].items.filter((row) => !ids.includes(row.id));
      return { ...cur, [kind]: { ...cur[kind], items, count: items.length, ready: items.length >= cur[kind].min_items } };
    });
    undoable(
      `Deleted ${ids.length} media item${ids.length === 1 ? "" : "s"}.`,
      () => {
        void (async () => {
          let last: { pools: Record<string, Pool>; dropped: number } | null = null;
          const failed: number[] = [];
          for (const id of ids) {
            try { last = cleanPools(await apiDeleteJson<unknown>(`/media-pools/${kind}/${id}`)); }
            catch { failed.push(id); }
          }
          if (last) { setPools(last.pools); setDropped(last.dropped); }
          if (failed.length) {
            setError(`${ids.length - failed.length} deleted; ${failed.length} could not be deleted — refresh to see what remains.`);
            void load();
          }
        })();
      },
      () => setPools(snapshot),
    );
  }

  function remove(kind: string, id: number) {
    // Wave 17: optimistic remove + toast Undo; DELETE commits on expiry.
    const snapshot = pools;
    const item = pools?.[kind]?.items.find((row) => row.id === id);
    setError("");
    setPools((cur) => {
      if (!cur?.[kind]) return cur;
      const items = cur[kind].items.filter((row) => row.id !== id);
      return {
        ...cur,
        [kind]: {
          ...cur[kind], items, count: items.length,
          ready: items.length >= cur[kind].min_items,
        },
      };
    });
    undoable(
      `Deleted ${item?.label || item?.filename || "media item"}.`,
      () => {
        void apiDeleteJson<unknown>(`/media-pools/${kind}/${id}`)
          .then((data) => {
            const cleaned = cleanPools(data);
            if (cleaned) { setPools(cleaned.pools); setDropped(cleaned.dropped); }
          })
          .catch((cause) => {
            setPools(snapshot);
            setError(cause instanceof Error ? cause.message : "Delete failed.");
          });
      },
      () => setPools(snapshot),
    );
  }

  return (
    <section className="space-y-4">
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
      <h2 className="text-lg font-semibold">
        Media pools — your uploads power two motion templates
      </h2>
      <p className="text-sm text-muted">
        Product-video and raw-footage templates never fake their
        subject with AI art. They auto-render only from media you
        upload here; until a pool is ready, the template stays out
        of autonomous rotation and the picker says why.
      </p>
      {error && pools ? (
        <p
          role="alert"
          className="rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] px-3 py-2 text-sm text-danger"
        >
          {error}
        </p>
      ) : null}
      {pools && dropped > 0 ? (
        <p role="alert" className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_9%,transparent)] px-3 py-2 text-sm text-warning">
          {droppedNote(dropped, "media item")}{" "}
          <button type="button" className="underline" onClick={() => void load()}>Try again</button>
        </p>
      ) : null}
      {!pools && error ? (
        <ErrorRetry message={error} onRetry={() => void load()} retryLabel="Reload media pools" />
      ) : !pools ? (
        <p className="text-sm text-muted">Loading media pools…</p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {Object.entries(POOL_COPY).map(([kind, copy]) => {
            const pool = pools[kind] || {
              count: 0,
              min_items: 1,
              ready: false,
              items: [],
            };
            return (
              <article key={kind} className="panel space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold">{copy.title}</h3>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                      pool.ready
                        ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-foreground"
                        : "border-stroke text-muted"
                    }`}
                  >
                    {pool.ready
                      ? `Ready — auto-renders (${pool.count} uploaded)`
                      : `Needs upload — ${pool.count}/${pool.min_items} minimum`}
                  </span>
                </div>
                <p className="text-sm text-muted">{copy.blurb}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    aria-label={`Label for the next ${kind} upload`}
                    value={labels[kind] || ""}
                    onChange={(e) =>
                      setLabels((prev) => ({
                        ...prev,
                        [kind]: e.target.value,
                      }))
                    }
                    placeholder={
                      kind === "product"
                        ? "Label (e.g. Lobby screen)"
                        : "Label (e.g. Market street today)"
                    }
                    className="min-h-11 min-w-0 flex-1 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground"
                  />
                  <input
                    ref={(el) => {
                      fileRefs.current[kind] = el;
                    }}
                    type="file"
                    multiple
                    accept={copy.accept}
                    aria-hidden="true"
                    tabIndex={-1}
                    className="hidden"
                    onChange={(e) => {
                      const files = [...(e.target.files ?? [])];
                      e.target.value = "";
                      if (files.length) void upload(kind, files);
                    }}
                  />
                  <button
                    type="button"
                    disabled={busy === kind}
                    onClick={() => fileRefs.current[kind]?.click()}
                    className="min-h-11 rounded-lg border border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-3 py-2 text-sm font-medium text-foreground disabled:opacity-50"
                  >
                    {busy === kind ? (uploadProgress || "Uploading…") : `${copy.cta} (one or many)`}
                  </button>
                </div>
                {pool.items.length > 1 ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="sr-only" htmlFor={`pool-search-${kind}`}>Search {copy.title}</label>
                    <input id={`pool-search-${kind}`} type="search"
                      value={poolQuery[kind] || ""}
                      onChange={(e) => setPoolQuery((cur) => ({ ...cur, [kind]: e.target.value }))}
                      onKeyDown={(e) => { if (e.key === "Escape") setPoolQuery((cur) => ({ ...cur, [kind]: "" })); }}
                      placeholder="Search label or filename… (Esc clears)"
                      className="min-h-11 min-w-0 flex-1 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground" />
                    <label className="sr-only" htmlFor={`pool-sort-${kind}`}>Sort {copy.title}</label>
                    <select id={`pool-sort-${kind}`} value={poolSort[kind] || "newest"}
                      onChange={(e) => setPoolSort((cur) => ({ ...cur, [kind]: e.target.value as PoolSort }))}
                      className="min-h-11 rounded-lg border border-stroke bg-surface px-2 py-2 text-sm text-foreground">
                      <option value="newest">Newest first</option>
                      <option value="oldest">Oldest first</option>
                      <option value="name">Name</option>
                      <option value="used">Most used</option>
                      <option value="size">Largest</option>
                    </select>
                  </div>
                ) : null}
                {pool.items.length ? (() => {
                  const shown = filterSortPoolItems(pool.items, poolQuery[kind] || "", poolSort[kind] || "newest");
                  const selectedIds = checked[kind] ?? new Set<number>();
                  return (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                      <span role="status">Showing {shown.length} of {pool.items.length}</span>
                      <button type="button" className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-foreground/80 hover:bg-surface-2"
                        onClick={() => setChecked((cur) => ({ ...cur, [kind]: new Set(shown.map((i) => i.id)) }))}>
                        Select shown
                      </button>
                      {selectedIds.size ? (
                        <>
                          <button type="button" className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-foreground/80 hover:bg-surface-2"
                            onClick={() => removeMany(kind, [...selectedIds])}>
                            Delete selected ({selectedIds.size})
                          </button>
                          <button type="button" className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-foreground/80 hover:bg-surface-2"
                            onClick={() => setChecked((cur) => ({ ...cur, [kind]: new Set() }))}>
                            Clear selection
                          </button>
                        </>
                      ) : null}
                    </div>
                    {shown.length === 0 ? (
                      <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted" role="status">
                        Nothing in this pool matches “{poolQuery[kind]}”.{" "}
                        <button type="button" className="underline" onClick={() => setPoolQuery((cur) => ({ ...cur, [kind]: "" }))}>Show all</button>
                      </p>
                    ) : null}
                  <ul className="space-y-2">
                    {shown.map((item) => (
                      <li
                        key={item.id}
                        className="flex items-center gap-3 rounded-xl border border-stroke bg-surface-2/40 p-2"
                      >
                        <input type="checkbox" className="h-5 w-5 shrink-0"
                          checked={(checked[kind] ?? new Set()).has(item.id)}
                          aria-label={`Select ${item.label || item.filename} for bulk delete`}
                          onChange={(e) => setChecked((cur) => {
                            const next = new Set(cur[kind] ?? []);
                            if (e.target.checked) next.add(item.id); else next.delete(item.id);
                            return { ...cur, [kind]: next };
                          })} />
                        {kind === "product" ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img loading="lazy" decoding="async"
                            src={mediaPreviewUrl(item.media_url)}
                            alt={item.label || item.filename}
                            className="h-14 w-11 shrink-0 rounded-lg border border-stroke object-cover"
                          />
                        ) : (
                          <video
                            aria-hidden="true"
                            tabIndex={-1}
                            src={mediaPreviewUrl(item.media_url)}
                            muted
                            playsInline
                            preload="metadata"
                            className="h-14 w-11 shrink-0 rounded-lg border border-stroke object-cover"
                          />
                        )}
                        <span className="min-w-0 flex-1 text-xs">
                          <span className="block truncate font-medium text-foreground">
                            {item.label || item.filename}
                          </span>
                          <span className="block text-muted">
                            {item.filename} · {formatSize(item.size_bytes)}
                            {item.width && item.height
                              ? ` · ${item.width}×${item.height}`
                              : ""}
                            {item.duration_seconds
                              ? ` · ${item.duration_seconds.toFixed(1)}s`
                              : ""}
                            {item.use_count
                              ? ` · used ${item.use_count}×`
                              : ""}
                          </span>
                        </span>
                        <button
                          type="button"
                          disabled={busy === `${kind}-${item.id}`}
                          onClick={() => remove(kind, item.id)}
                          className="min-h-11 shrink-0 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-50"
                        >
                          Delete
                        </button>
                      </li>
                    ))}
                  </ul>
                  </div>
                  );
                })() : (
                  <p className="rounded-lg border border-stroke bg-inset px-3 py-2 text-xs text-muted">
                    Nothing uploaded yet — this template stays out of automatic
                    posting until you add media here.
                  </p>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
