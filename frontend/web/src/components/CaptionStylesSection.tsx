"use client";

import { useEffect, useState } from "react";
import { apiGetJson } from "@/lib/api";
import { CaptionStylesPanel } from "@/components/CaptionStylesPanel";
import { apiErrorDetail } from "@/lib/caption-styles";
import { SearchableSelect } from "@/components/FormKit";
import { cleanRows, droppedNote, idNum, str } from "@/lib/api-shape";

type Influencer = { id: number; name: string };

/**
 * "Caption styles" tab on the Templates page. Overrides live on the
 * influencer, so the tab needs an influencer picker; with none picked the
 * editor runs in preview-only mode.
 */
export function CaptionStylesSection() {
  const [influencers, setInfluencers] = useState<Influencer[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [dropped, setDropped] = useState(0);
  const [retryNonce, setRetryNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    apiGetJson<unknown>("/influencers")
      .then((data) => {
        if (cancelled) return;
        if (!Array.isArray(data)) {
          setError("The influencer list came back in an unexpected shape, so none are shown. Try again in a moment.");
          return;
        }
        const cleaned = cleanRows<Influencer>(data, (row) => {
          const id = idNum(row.id);
          const name = str(row.name, "", 200);
          return id === null || !name ? null : { id, name };
        }, (inf) => inf.id);
        setInfluencers(cleaned.rows);
        setDropped(cleaned.dropped);
        setError("");
      })
      .catch((e) => {
        if (!cancelled) setError(apiErrorDetail(e, "Could not load influencers."));
      });
    return () => {
      cancelled = true;
    };
  }, [retryNonce]);

  const selected = influencers.find((i) => i.id === selectedId) ?? null;

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold">Caption styles</h2>
      <p className="text-sm text-muted">
        Captions on a video template have their own stroke colour, highlight colour and font. The AI
        picks them by default — change any of them here and your choice wins for that influencer.
        Gradients work for the fill and the stroke.
      </p>
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {droppedNote(dropped, "influencer")}{" "}
          <button type="button" className="underline" onClick={() => setRetryNonce((n) => n + 1)}>Try again</button>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="panel text-sm text-danger">
          {error}{" "}
          <button type="button" className="underline" onClick={() => setRetryNonce((n) => n + 1)}>Try again</button>
        </p>
      ) : null}
      <div className="max-w-md">
        <SearchableSelect label="Influencer" value={selectedId ? String(selectedId) : ""}
          allowEmptyLabel="Preview only — no influencer selected"
          options={influencers.map((inf) => ({ value: String(inf.id), label: inf.name }))}
          onChange={(v) => setSelectedId(v ? Number(v) : null)} />
      </div>
      {selected ? (
        <p className="text-sm text-muted">
          Editing caption styles for <strong className="text-foreground/85">{selected.name}</strong>.
        </p>
      ) : null}
      <CaptionStylesPanel key={retryNonce} influencerId={selectedId} />
    </section>
  );
}
