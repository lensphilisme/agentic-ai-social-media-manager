import { NextResponse, type NextRequest } from "next/server";

/**
 * Wave 76: stamp the requested path+query on a request header so the
 * panel layout (a server component with no access to the URL) can send
 * a signed-out deep link to /login?next=<where they were headed>
 * instead of bare /login, which dropped the destination. The header is
 * always overwritten here, so a client-supplied value is never trusted;
 * the layout additionally validates it as an internal path.
 */
export function proxy(request: NextRequest) {
  const headers = new Headers(request.headers);
  headers.set(
    "x-agentic-path",
    request.nextUrl.pathname + request.nextUrl.search,
  );
  return NextResponse.next({ request: { headers } });
}

export const config = {
  // Page navigations only — API proxying, static assets and files with
  // an extension never need the stamp.
  matcher: ["/((?!api/|_next/|favicon.ico|.*\\..*).*)"],
};
