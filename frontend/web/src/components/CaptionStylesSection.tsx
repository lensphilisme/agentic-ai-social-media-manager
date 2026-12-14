"use client";

import { useEffect, useState } from "react";
import { apiGetJson } from "@/lib/api";
import { CaptionStylesPanel } from "@/components/CaptionStylesPanel";
import { apiErrorDetail } from "@/lib/caption-styles";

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

  useEffect(() => {
    let cancelled = false;
    apiGetJson<Influencer[]>("/influencers")
      .then((data) => {
        if (!cancelled) setInfluencers(data || []);
      })
      .catch((e) => {
        if (!cancelled) setError(apiErrorDetail(e, "Could not load influencers."));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const selected = influencers.find((i) => i.id === selectedId) ?? null;

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold">Caption styles</h2>
      <p className="text-sm text-muted">
        Captions on a video template have their own stroke colour, highlight colour and font. The AI
        picks them by default — change any of them here and your choice wins for that influencer.
        Gradients work for the fill and the stroke.
      </p>
      {error ? (
        <p role="alert" className="panel text-sm text-danger">
          {error}
        </p>
      ) : null}
      <label className="block max-w-md text-sm">
        <span className="text-foreground/80">Influencer</span>
        <select
          className="field mt-1"
          value={selectedId ?? ""}
          onChange={(e) => setSelectedId(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">Preview only — no influencer selected</option>
          {influencers.map((inf) => (
            <option key={inf.id} value={inf.id}>
              {inf.name}
            </option>
          ))}
        </select>
      </label>
      {selected ? (
        <p className="text-sm text-muted">
          Editing caption styles for <strong className="text-foreground/85">{selected.name}</strong>.
        </p>
      ) : null}
      <CaptionStylesPanel influencerId={selectedId} />
    </section>
  );
}
