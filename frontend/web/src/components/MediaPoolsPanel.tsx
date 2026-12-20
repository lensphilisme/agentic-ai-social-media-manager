"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiDeleteJson, apiGetJson, friendlyApiError, friendlyNetworkError, mediaPreviewUrl } from "@/lib/api";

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

type PoolsResponse = { pools: Record<string, Pool> };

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
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [labels, setLabels] = useState<Record<string, string>>({});
  const fileRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const load = useCallback(async () => {
    try {
      const data = await apiGetJson<PoolsResponse>("/media-pools");
      setPools(data.pools || {});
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
    void load();
  }, [load]);

  async function upload(kind: string, file: File) {
    setBusy(kind);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("label", labels[kind] || "");
      const res = await fetch(`/api/backend/media-pools/${kind}`, {
        method: "POST",
        credentials: "same-origin",
        body: form,
        signal: AbortSignal.timeout(180000),
      }).catch((cause: unknown) => { throw friendlyNetworkError(cause, "POST"); });
      if (!res.ok) throw new Error(friendlyApiError(res.status, await res.text().catch(() => "")));
      const data = (await res.json().catch(() => ({}))) as PoolsResponse;
      setPools(data.pools || {});
      setLabels((prev) => ({ ...prev, [kind]: "" }));
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Upload failed.",
      );
    } finally {
      setBusy("");
    }
  }

  async function remove(kind: string, id: number) {
    setBusy(`${kind}-${id}`);
    setError("");
    try {
      const data = await apiDeleteJson<PoolsResponse>(
        `/media-pools/${kind}/${id}`,
      );
      setPools(data.pools || {});
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Delete failed.",
      );
    } finally {
      setBusy("");
    }
  }

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold">
        Media pools — your uploads power two motion templates
      </h2>
      <p className="text-sm text-muted">
        Product-video and raw-footage templates never fake their
        subject with AI art. They auto-render only from media you
        upload here; until a pool is ready, the template stays out
        of autonomous rotation and the picker says why.
      </p>
      {error ? (
        <p
          role="alert"
          className="rounded-xl border border-rose-400/40 bg-rose-400/10 px-3 py-2 text-sm text-danger"
        >
          {error}
        </p>
      ) : null}
      {!pools ? (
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
                        ? "border-emerald-400/60 bg-emerald-400/10 text-foreground"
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
                    accept={copy.accept}
                    aria-hidden="true"
                    tabIndex={-1}
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = "";
                      if (file) void upload(kind, file);
                    }}
                  />
                  <button
                    type="button"
                    disabled={busy === kind}
                    onClick={() => fileRefs.current[kind]?.click()}
                    className="min-h-11 rounded-lg border border-emerald-400/60 bg-emerald-400/10 px-3 py-2 text-sm font-medium text-foreground disabled:opacity-50"
                  >
                    {busy === kind ? "Uploading…" : copy.cta}
                  </button>
                </div>
                {pool.items.length ? (
                  <ul className="space-y-2">
                    {pool.items.map((item) => (
                      <li
                        key={item.id}
                        className="flex items-center gap-3 rounded-xl border border-stroke bg-surface-2/40 p-2"
                      >
                        {kind === "product" ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={mediaPreviewUrl(item.media_url)}
                            alt={item.label || item.filename}
                            className="h-14 w-11 shrink-0 rounded-lg border border-stroke object-cover"
                          />
                        ) : (
                          <video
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
                          onClick={() => void remove(kind, item.id)}
                          className="min-h-11 shrink-0 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-50"
                        >
                          Delete
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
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
