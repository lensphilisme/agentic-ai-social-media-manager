"use client";
import { useState } from "react";
import { cleanDescription, humanTitle } from "@/lib/template-names";
import { LazyPreviewImage } from "@/components/LazyPreviewImage";

export function MotionTemplateCard({
  name,
  kind,
  description,
  thumbnailPath,
}: {
  name: string;
  kind: string;
  description: string;
  /** Backend thumbnail path; loaded lazily when the card nears view. */
  thumbnailPath: string;
}) {
  const [open, setOpen] = useState(false);
  const title = humanTitle(name);
  const clean = cleanDescription(description);
  return (
    <article className="panel space-y-3" data-gallery-item data-search={`${title} ${name} ${kind} ${clean}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="block w-full text-left"
        title={open ? "Hide details" : "Show details"}
      >
        <LazyPreviewImage
          path={thumbnailPath}
          alt={`${title} — real frame from a render`}
          className={`mx-auto aspect-[9/16] rounded-xl border border-stroke object-cover transition-all ${open ? "w-64" : "w-48"}`}
          placeholderClassName={`mx-auto aspect-[9/16] rounded-xl ${open ? "w-64" : "w-48"}`}
          unavailableText="Thumbnail unavailable — no render yet for this template"
        />
        <span className="mt-3 flex flex-wrap items-start justify-between gap-2">
          <span className="font-semibold">{title}</span>
          {kind !== "template" ? (
            <span className="status-pill">{kind === "film" ? "Film" : "Motifs"}</span>
          ) : null}
        </span>
        <span className={`mt-1 block text-sm text-muted ${open ? "" : "line-clamp-3"}`}>{clean}</span>
        <span className="mt-2 block text-xs font-medium text-success">
          {open ? "Hide details ▴" : "View details ▾"}
        </span>
      </button>
      {open ? (
        <div className="space-y-2 border-t border-stroke pt-3 text-sm text-muted">
          <p>
            Rendered locally from a script — no AI video model involved. The frame above is from
            this template&apos;s own render.
          </p>
          <a href="/studio" className="action">Use in Studio</a>
        </div>
      ) : null}
    </article>
  );
}
