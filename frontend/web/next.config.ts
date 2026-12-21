import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // OneDrive/AV can occasionally lock files inside `.next` on Windows, causing EBUSY during builds.
  // Using a custom output directory avoids collisions with an existing locked `.next` folder.
  distDir: ".next-build",
  poweredByHeader: false,
  compress: true,
  images: {
    // Modern formats first when next/image optimizes (MediaPreview);
    // unoptimized private previews are unaffected.
    formats: ["image/avif", "image/webp"],
    minimumCacheTTL: 60 * 60 * 24 * 30,
  },
  async headers() {
    const development = process.env.NODE_ENV !== "production";
    const csp = [
      "default-src 'self'", "base-uri 'self'", "object-src 'none'", "frame-ancestors 'none'", "form-action 'self'",
      `script-src 'self' 'unsafe-inline'${development ? " 'unsafe-eval'" : ""}`,
      "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob: https:", "font-src 'self' data:",
      "media-src 'self' blob: https:", "connect-src 'self'",
    ].join("; ");
    return [
      // Wave 21: versioned-by-content public assets cache hard.
      // Fonts are read by the satori template route and never change
      // in place; the icon/manifest change only with a redeploy.
      // (Hashed /_next/static already gets immutable from Next.)
      {
        source: "/fonts/:path*",
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
      {
        source: "/app-icon-1024.png",
        headers: [{ key: "Cache-Control", value: "public, max-age=604800" }],
      },
      {
        source: "/manifest.webmanifest",
        headers: [{ key: "Cache-Control", value: "public, max-age=3600" }],
      },
      { source: "/:path*", headers: [
      { key: "Content-Security-Policy", value: csp },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "same-origin" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ] }];
  },
};

export default nextConfig;
