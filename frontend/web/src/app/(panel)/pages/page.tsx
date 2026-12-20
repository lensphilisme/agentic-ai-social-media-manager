import { TopBar } from "@/components/TopBar";
import { EmptyState } from "@/components/EmptyState";
import { apiGetJson } from "@/lib/server-api";
import Link from "next/link";
import { DisconnectPageButton } from "@/components/DisconnectPageButton";
import { PageLanguageSelect } from "@/components/PageLanguageSelect";
import { formatWhen, DEFAULT_TIMEZONE } from "@/lib/display-time";

type PageConn = {
  id: number;
  user_id: number;
  platform: string;
  page_id: string;
  page_name?: string | null;
  instagram_id?: string | null;
  instagram_username?: string | null;
  /** When Facebook last rejected this Page's access; null = no known
   * problem, absent (older backend) = unknown. No expiry date is stored,
   * so there is no honest "expiring soon" state to show. */
  credential_issue_at?: string | null;
  caption_language?: string | null;
};

type PageHealth = {
  page_id: number;
  score: number | null;
  status: string;
  summary: string;
  window_days: number;
  components: { key: string; label: string; score: number | null; status: string; detail: string }[];
};

function healthBadge(page: PageConn) {
  if (page.credential_issue_at) {
    return <span className="status-pill font-medium text-danger">Needs reconnect</span>;
  }
  if (page.credential_issue_at === null) {
    return <span className="status-pill font-medium text-success">Connected</span>;
  }
  return <span className="status-pill text-muted">Connection status unknown</span>;
}

export default async function PagesPage() {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const connections = await apiGetJson<PageConn[]>(`/pages?user_id=${userId}`);
  // Health scores are best-effort: an older backend / transient failure
  // shows "insufficient data", never a made-up score.
  const healthByPage = new Map<number, PageHealth>();
  try {
    const health = await apiGetJson<{ pages: PageHealth[] }>(`/pages/health?user_id=${userId}`);
    for (const entry of health.pages) healthByPage.set(entry.page_id, entry);
  } catch { /* card below renders the honest insufficient-data state */ }
  const pages = connections.filter((connection) => connection.platform === "facebook");
  const retired = connections.filter((connection) => connection.platform === "facebook_group").length;

  return (
    <div className="space-y-7">
      <TopBar
        title="Page Connections"
        right={
          <Link
            href="/pages/connect"
            className="action action-primary"
          >
            Connect
          </Link>
        }
      />

      <p className="text-sm text-muted">{pages.length} Facebook {pages.length === 1 ? "Page" : "Pages"} connected</p>
      {retired > 0 ? <p className="panel text-sm text-warning">{retired} earlier {retired === 1 ? "connection is" : "connections are"} unavailable because Meta retired the Groups API.</p> : null}
      {pages.length ? (
        <ul className="grid gap-4 md:grid-cols-2">
          {pages.map((page) => (
            <li key={page.id} className="panel min-w-0">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="min-w-0 break-words text-base font-medium">{page.page_name || "Unnamed Page"}</h2>
                {healthBadge(page)}
              </div>
              <p className="mt-2 break-all text-sm text-muted">Facebook Page ID {page.page_id}</p>
              {page.instagram_username ? <p className="mt-1 break-all text-sm text-muted">Instagram @{page.instagram_username}</p> : null}
              {page.credential_issue_at ? (
                <div className="mt-3 space-y-3">
                  <p role="alert" className="break-words text-sm text-danger">
                    Facebook rejected this Page&apos;s access on {formatWhen(page.credential_issue_at, DEFAULT_TIMEZONE)}.
                    Posting and comment sync are paused for it until you reconnect — your agents and drafts stay linked.
                  </p>
                  <Link
                    href={`/pages/connect?reconnect=${encodeURIComponent(page.page_id)}&name=${encodeURIComponent(page.page_name || "")}`}
                    className="action action-primary"
                  >
                    Reconnect this Page
                  </Link>
                </div>
              ) : null}
              {(() => {
                const health = healthByPage.get(page.id);
                return (
                  <section aria-label="Page health" className="mt-4 rounded-xl border border-stroke bg-inset p-3">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-sm font-medium">Page health</h3>
                      {health && health.score != null ? (
                        <p className="text-sm">
                          <span className="text-xl font-semibold">{Math.round(health.score)}</span>
                          <span className="text-muted"> / 100 · {health.status.replace("_", " ")} · last {health.window_days} days</span>
                        </p>
                      ) : (
                        <p className="text-sm text-muted">Insufficient data</p>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      {health?.summary ?? "Not enough measured data yet to score this Page honestly."}
                    </p>
                    {health ? (
                      <ul className="mt-2 space-y-1">
                        {health.components.map((component) => (
                          <li key={component.key} className="flex flex-wrap justify-between gap-2 text-xs text-muted">
                            <span>{component.label}</span>
                            <span>{component.score != null ? `${Math.round(component.score)} / 100` : "insufficient data"}</span>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </section>
                );
              })()}
              <PageLanguageSelect pageId={page.id} initial={page.caption_language} />
              <DisconnectPageButton pageId={page.id} pageName={page.page_name || "this Page"} />
            </li>
          ))}
        </ul>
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
