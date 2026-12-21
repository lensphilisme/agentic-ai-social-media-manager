import { appIconPngResponse } from "@/lib/app-icon";

/**
 * /app-icon-maskable-512.png — generated from the text SVG in src/lib/app-icon.ts (Wave 51).
 * No binary icon ships in the repo: the snapshot push is text-only.
 * force-static prerenders the PNG at build time.
 */
export const dynamic = "force-static";

export function GET() {
  return appIconPngResponse(512, true);
}
