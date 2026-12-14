"use client";
import { useState } from "react";
import { cleanDescription, humanTitle } from "@/lib/template-names";

export function MotionTemplateCard({
  name,
  kind,
  description,
  thumbnail,
}: {
  name: string;
  kind: string;
  description: string;
  thumbnail: string | null;
}) {
  const [open, setOpen] = useState(false);
  const title = humanTitle(name);
  const clean = cleanDescription(description);
  return (
    <article className="panel space-y-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="block w-full text-left"
        title={open ? "Hide details" : "Show details"}
      >
        {thumbnail ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={thumbnail}
            alt={`${title} — real frame from a render`}
            className={`mx-auto aspect-[9/16] rounded-xl border border-white/10 object-cover transition-all ${open ? "w-64" : "w-48"}`}
          />
        ) : (
          <div className="rounded-xl border border-white/10 p-6 text-sm text-white/60">
            Thumbnail unavailable — no render yet for this template
          </div>
        )}
        <span className="mt-3 flex flex-wrap items-start justify-between gap-2">
          <span className="font-semibold">{title}</span>
          {kind !== "template" ? (
            <span className="status-pill">{kind === "film" ? "Film" : "Motifs"}</span>
          ) : null}
        </span>
        <span className={`mt-1 block text-sm text-white/65 ${open ? "" : "line-clamp-3"}`}>{clean}</span>
        <span className="mt-2 block text-xs font-medium text-emerald-200/90">
          {open ? "Hide details ▴" : "View details ▾"}
        </span>
      </button>
      {open ? (
        <div className="space-y-2 border-t border-white/10 pt-3 text-sm text-white/65">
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
