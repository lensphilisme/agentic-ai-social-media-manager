import sharp from "sharp";

/**
 * App icon, generated from text (Wave 51).
 *
 * The snapshot push path is text-only (see docs/RTL-TEXT.md and the
 * godlevel manifest rule: all text, no binaries), so the PWA icons
 * cannot ship as committed PNG files — a text push would drop or
 * corrupt them and silently break installability. Instead the artwork
 * lives here as SVG markup (plain text) and each icon URL is a route
 * handler (src/app/app-icon-*.png/route.ts) that rasterizes it to a
 * PNG at build time (force-static) with sharp, already a dependency
 * for the template renderer. URLs are unchanged, so
 * manifest.webmanifest, sw.js, offline.html and the layout metadata
 * keep pointing at /app-icon-{192,512,maskable-512,1024}.png.
 *
 * The drawing recreates the previous binary icon: cream block "A"
 * with a teal offset edge, teal/yellow four-point spark and dot, on
 * a dark teal-to-warm gradient with a hairline rounded frame. The
 * "A" is a polygon path, not text, so rendering needs no font.
 */

const A_PATH =
  "M188 140 H302 L338 402 H284 V364 H226 V402 H152 Z " +
  "M240 208 L260 326 H221 Z";
const SPARK_PATH =
  "M388 88 C391 130 398 150 464 168 C398 186 391 206 388 248 " +
  "C385 206 378 186 312 168 C378 150 385 130 388 88 Z";

export function appIconSvg(maskable = false): string {
  // Maskable icons get cropped to a circle/squircle by launchers, so
  // the artwork shrinks into the central safe zone on a solid ground
  // (the previous maskable PNG was padded the same way).
  const open = maskable
    ? `<rect width="512" height="512" fill="#0b0c10"/>` +
      `<g transform="translate(51.2 51.2) scale(0.8)">`
    : `<g>`;
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">`,
    `<defs>`,
    `<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">`,
    `<stop offset="0" stop-color="#07332b"/>`,
    `<stop offset="0.55" stop-color="#0b0c10"/>`,
    `<stop offset="1" stop-color="#241a08"/>`,
    `</linearGradient>`,
    `<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">`,
    `<stop offset="0" stop-color="#06d6a0" stop-opacity="0.55"/>`,
    `<stop offset="1" stop-color="#06d6a0" stop-opacity="0"/>`,
    `</radialGradient>`,
    `</defs>`,
    open,
    `<rect width="512" height="512" fill="url(#bg)"/>`,
    `<circle cx="388" cy="168" r="98" fill="url(#glow)"/>`,
    `<rect x="20" y="20" width="472" height="472" rx="44" fill="none" ` +
      `stroke="#ffffff" stroke-opacity="0.16" stroke-width="2"/>`,
    `<path d="${A_PATH}" fill="#06d6a0" fill-rule="evenodd" ` +
      `transform="translate(7 7)"/>`,
    `<path d="${A_PATH}" fill="#f5f2ea" fill-rule="evenodd"/>`,
    `<path d="${SPARK_PATH}" fill="#06d6a0"/>`,
    `<path d="${SPARK_PATH}" fill="#ffd166" ` +
      `transform="translate(388 168) scale(0.42) translate(-388 -168)"/>`,
    `<circle cx="443" cy="280" r="9" fill="#ffd166"/>`,
    `</g></svg>`,
  ].join("");
}

/** Rasterize the icon to an exact-size PNG response for a route handler. */
export async function appIconPngResponse(
  size: number,
  maskable = false,
): Promise<Response> {
  const png = await sharp(Buffer.from(appIconSvg(maskable)))
    .resize(size, size)
    .png()
    .toBuffer();
  return new Response(new Uint8Array(png), {
    headers: {
      "Content-Type": "image/png",
      // Same week-long cache the static 1024 icon had in next.config;
      // the service worker stale-while-revalidates stable-name assets,
      // so a replaced icon still lands without a version bump.
      "Cache-Control": "public, max-age=604800",
    },
  });
}
