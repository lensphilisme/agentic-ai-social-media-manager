import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { EmptyState } from "@/components/EmptyState";
import { apiGetJson } from "@/lib/server-api";

type Influencer = {
  id: number;
  name: string;
  niche: string;
  description: string;
  page_ids: number[];
  pages: { id: number; platform: string; page_name?: string; page_id?: string }[];
  preferred_templates: string[];
  posting_frequency: number;
  status: string;
};
type Page = { id: number; platform: string; page_name?: string; page_id: string };

export default async function InfluencersPage() {
  const [influencers, pages] = await Promise.all([
    apiGetJson<Influencer[]>("/influencers"),
    apiGetJson<Page[]>("/pages?user_id=1"),
  ]);
  const names = new Map(pages.map((p) => [p.id, `${p.page_name || p.page_id} (${p.platform})`]));
  return (
    <div className="space-y-7">
      <TopBar
        title="Influencers"
        right={
          pages.length ? (
            <Link className="action action-primary" href="/influencers/new">
              Create influencer
            </Link>
          ) : (
            <span className="flex flex-col items-end gap-1">
              <span aria-disabled="true" title="Connect a Facebook Page first" className="action action-primary cursor-not-allowed opacity-50">
                Create influencer
              </span>
              <span className="text-xs text-white/60">
                Connect a Page first — <Link href="/pages/connect" className="underline">connect now</Link>
              </span>
            </span>
          )
        }
      />
      <p className="text-sm text-white/65">
        An influencer is a persona with its own niche. Pick the pages it feeds — the same
        brand can run on Facebook, Instagram and TikTok at once — and the AI adapts every
        post to each channel&apos;s own form. New influencers begin paused.
      </p>
      <div className="grid gap-4 xl:grid-cols-2">
        {influencers.map((inf) => (
          <article className="panel space-y-4" key={inf.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="break-words text-lg font-semibold">{inf.name}</h2>
                <p className="mt-1 text-sm text-white/60">
                  {inf.niche ? `Niche: ${inf.niche}` : "No niche set yet"}
                </p>
              </div>
              <span className="status-pill">{inf.status}</span>
            </div>
            <p className="break-words text-sm text-white/70">{inf.description}</p>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-xs text-white/60">Feeds</dt>
                <dd>
                  {inf.pages.length
                    ? inf.pages.map((p) => names.get(p.id) || `${p.platform} #${p.id}`).join(", ")
                    : "No pages selected"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-white/60">Posting</dt>
                <dd>{inf.posting_frequency} per day</dd>
              </div>
              <div>
                <dt className="text-xs text-white/60">Templates</dt>
                <dd>{inf.preferred_templates.length ? inf.preferred_templates.join(", ") : "Defaults"}</dd>
              </div>
            </dl>
            <Link className="action" href={`/influencers/${inf.id}`}>
              Open influencer
            </Link>
          </article>
        ))}
      </div>
      {!influencers.length ? (
        <EmptyState
          icon="influencer"
          title="No influencers yet"
          message="An influencer is a persona with its own niche that feeds the Pages you pick. Connect a Page, then create your first one."
          ctaHref={pages.length ? "/influencers/new" : "/pages/connect"}
          ctaLabel={pages.length ? "Create influencer" : "Connect a Page"}
        />
      ) : null}
    </div>
  );
}
