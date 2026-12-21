import { TopBar } from "@/components/TopBar";
import { EmptyState } from "@/components/EmptyState";
import { PagesClient, type PageConn, type PageHealth } from "@/components/PagesClient";
import { apiGetJson } from "@/lib/server-api";
import { cleanRows, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";
import Link from "next/link";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Pages · Agentic Panel" };

export default async function PagesPage({ searchParams }: { searchParams: Promise<{ connected?: string }> }) {
  const justConnected = (await searchParams).connected === "1";
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const connectionsRaw = await apiGetJson<unknown>(`/pages?user_id=${userId}`);
  // Wave 66: bad rows are dropped and counted, never a white screen
  // (`connections.filter` on an object, health components that are
  // not an array, a score that is a string, …).
  const connectionsClean = cleanRows<PageConn>(connectionsRaw, (row) => {
    const id = idNum(row.id);
    const pageId = str(row.page_id, "", 120);
    if (id === null || !pageId) return null;
    const opt = (v: unknown, max = 200) => (typeof v === "string" ? v.slice(0, max) : null);
    return {
      id, page_id: pageId,
      user_id: idNum(row.user_id) ?? 0,
      platform: str(row.platform, "", 60),
      page_name: opt(row.page_name),
      instagram_id: opt(row.instagram_id, 120),
      instagram_username: opt(row.instagram_username, 120),
      credential_issue_at: opt(row.credential_issue_at, 80),
      caption_language: opt(row.caption_language, 20),
      token_stored: typeof row.token_stored === "boolean" ? row.token_stored : undefined,
      connection_status: opt(row.connection_status, 60) ?? undefined,
      instagram_status: opt(row.instagram_status, 60) ?? undefined,
    };
  }, (p) => p.id);
  const connections = connectionsClean.rows;
  // Health scores are best-effort: an older backend / transient failure
  // shows "insufficient data", never a made-up score.
  let health: PageHealth[] = [];
  const healthDrops: number[] = [];
  try {
    const raw = await apiGetJson<unknown>(`/pages/health?user_id=${userId}`);
    const cleaned = cleanRows<PageHealth>(isRec(raw) ? raw.pages : null, (row) => {
      const pageId = idNum(row.page_id);
      if (pageId === null) return null;
      const components = cleanRows(row.components, (c) => {
        const key = str(c.key, "", 80);
        if (!key) return null;
        return {
          key,
          label: str(c.label, key, 200),
          score: numOrNull(c.score),
          status: str(c.status, "", 60),
          detail: str(c.detail, "", 1000),
        };
      }, (c) => c.key);
      healthDrops.push(components.dropped);
      return {
        page_id: pageId,
        score: numOrNull(row.score),
        status: str(row.status, "", 60),
        summary: str(row.summary, "", 1000),
        window_days: Math.max(0, num(row.window_days, 0)),
        components: components.rows,
      };
    }, (h) => h.page_id);
    health = cleaned.rows;
    healthDrops.push(cleaned.dropped);
  } catch { /* cards render the honest insufficient-data state */ }
  const pages = connections.filter((connection) => connection.platform === "facebook");
  const retired = connections.filter((connection) => connection.platform === "facebook_group").length;
  const dropped = connectionsClean.dropped + healthDrops.reduce((a, b) => a + b, 0);

  return (
    <div className="space-y-7">
      <TopBar
        title="Page Connections"
        right={
          <Link href="/pages/connect" className="action action-primary">
            Connect
          </Link>
        }
      />
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {dropped} record{dropped === 1 ? "" : "s"} could not be shown because{" "}
          {dropped === 1 ? "its" : "their"} data was incomplete. The rest are shown below.{" "}
          <Link className="underline" href="/pages">Try again</Link>
        </p>
      ) : null}
      {retired > 0 ? <p className="panel text-sm text-warning">{retired} earlier {retired === 1 ? "connection is" : "connections are"} unavailable because Meta retired the Groups API.</p> : null}
      {justConnected && pages.length ? (
        <section aria-label="Next step" className="panel flex flex-wrap items-center justify-between gap-3">
          <p className="min-w-0 text-sm">
            <strong className="font-medium">Page connected.</strong>{" "}
            <span className="text-muted">Next: create an influencer or agent to feed it — connecting alone publishes nothing. You can set caption language and Story/Instagram defaults below any time.</span>
          </p>
          <span className="flex flex-wrap gap-2">
            <Link href="/influencers/new" className="action action-primary min-h-11">Create your first influencer</Link>
            <Link href="/agents/new" className="action min-h-11">Create an agent instead</Link>
          </span>
        </section>
      ) : null}
      {pages.length ? (
        <PagesClient initialPages={pages} health={health} />
      ) : (
        <EmptyState
          icon="page"
          title="No Pages connected"
          message="Pages are the Facebook and Instagram accounts everything else works on. Connect one to create agents and influencers and schedule posts."
          ctaHref="/pages/connect"
          ctaLabel="Connect a Page"
        />
      )}
    </div>
  );
}
