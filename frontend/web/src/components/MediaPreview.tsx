"use client";

import Image from "next/image";
import { mediaPreviewUrl } from "@/lib/api";

export function MediaPreview({ urls, caption = "Post preview" }: { urls: (string | null | undefined)[]; caption?: string }) {
  const images = urls.filter((url): url is string => Boolean(url));
  if (!images.length) return null;
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {images.map((url, index) => (
        <figure key={index + ":" + url} className="min-w-0 overflow-hidden rounded-xl border border-stroke bg-inset">
          <div className="aspect-[4/3]">
            <Image
              src={mediaPreviewUrl(url)}
              width={1080}
              height={1080}
              unoptimized
              sizes="(max-width: 640px) 100vw, 50vw"
              className="h-full w-full object-contain"
              alt={images.length > 1 ? caption + " · slide " + (index + 1) : caption}
            />
          </div>
          {images.length > 1 ? <figcaption className="p-2 text-xs text-muted">Slide {index + 1} of {images.length}</figcaption> : null}
        </figure>
      ))}
    </div>
  );
}
