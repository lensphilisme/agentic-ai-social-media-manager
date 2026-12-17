"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Template preview that only loads when it is about to scroll into view.
 *
 * The Templates page and the template picker used to fetch every preview
 * up front (dozens of rendered PNGs inlined into the page). This fetches
 * one preview through the same-origin proxy (session cookie) once an
 * IntersectionObserver says the card is near the viewport — cards in a
 * hidden tab or far down the list cost nothing until seen.
 */
export function LazyPreviewImage({
  path,
  alt,
  className = "",
  placeholderClassName = "",
  unavailableText = "Preview unavailable",
}: {
  /** Backend path, e.g. "/templates/quote/preview?text=…". */
  path: string;
  alt: string;
  className?: string;
  placeholderClassName?: string;
  unavailableText?: string;
}) {
  const hostRef = useRef<HTMLSpanElement | null>(null);
  const [visible, setVisible] = useState(false);
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || visible) return;
    if (typeof IntersectionObserver === "undefined") {
      const fallback = window.setTimeout(() => setVisible(true), 0);
      return () => window.clearTimeout(fallback);
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "600px 0px" },
    );
    observer.observe(host);
    return () => observer.disconnect();
  }, [visible]);

  useEffect(() => {
    if (!visible) return;
    // Path changed (picker re-render with a new template): drop the
    // stale preview/failure instead of showing the old image (whose
    // object URL the cleanup below revokes) until the new one lands.
    setSrc(null);
    setFailed(false);
    let cancelled = false;
    let objectUrl: string | null = null;
    fetch(`/api/backend${path}`, { credentials: "same-origin", cache: "no-store" })
      .then((res) => (res.ok ? res.blob() : Promise.reject(new Error(String(res.status)))))
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setSrc(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [visible, path]);

  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={src} alt={alt} className={className} loading="lazy" decoding="async" />
    );
  }
  return (
    <span
      ref={hostRef}
      role="img"
      aria-label={failed ? unavailableText : `${alt} (loading)`}
      className={`flex items-center justify-center border border-stroke bg-inset px-2 text-center text-sm text-muted ${placeholderClassName}`}
    >
      {failed ? unavailableText : "Loading preview…"}
    </span>
  );
}
