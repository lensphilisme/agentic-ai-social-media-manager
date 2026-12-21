import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { InfluencerListClient } from "@/components/InfluencerListClient";
import { DT } from "@/components/LocalizedDeep";
import { apiGetJson } from "@/lib/server-api";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Influencers · Agentic Panel" };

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
        title={<DT k="influencersTitle" en={"Influencers"} />}
        right={
          pages.length ? (
            <Link className="action action-primary" href="/influencers/new">
              <DT k="createInfluencer" en={"Create influencer"} />
            </Link>
          ) : (
            <span className="flex flex-col items-end gap-1">
              <span aria-disabled="true" className="action action-primary cursor-not-allowed opacity-50">
                <DT k="createInfluencer" en={"Create influencer"} />
              </span>
              <span className="text-xs text-muted">
                <DT k="connectPageFirstLink" en={"Connect a Page first —"} /> <Link href="/pages/connect" className="underline"><DT k="connectNow" en={"connect now"} /></Link>
              </span>
            </span>
          )
        }
      />
      <p className="text-sm text-muted">
        <DT k="influencersIntro" en={"An influencer is a persona with its own niche. Pick the pages it feeds — the same brand can run on Facebook, Instagram and TikTok at once — and the AI adapts every post to each channel's own form. New influencers begin paused."} />
      </p>
      <InfluencerListClient
        influencers={influencers}
        pageNames={Object.fromEntries(names)}
        hasPages={pages.length > 0}
      />
    </div>
  );
}
