import Link from "next/link";
import { InfluencerEditor, InfluencerDetailTabs } from "@/components/InfluencerEditor";
import { TopBar } from "@/components/TopBar";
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
  instagram_crosspost_enabled?: boolean | null;
  persona: Record<string, unknown>;
  personality?: string;
  tone?: string;
  writing_style?: string;
};
type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };
type Run = { id: number; thread_id: string; status: string; judge_score?: number | null; created_at?: string | null };
type Asset = {
  id: number;
  platform: string;
  form: string;
  template_id?: string | null;
  text: string;
  series_id?: string | null;
  series_part?: number | null;
  series_total?: number | null;
  source: string;
  status: string;
};

export default async function InfluencerDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [influencer, runs, assets, pages, templates] = await Promise.all([
    apiGetJson<Influencer>(`/influencers/${id}`),
    apiGetJson<{ items: Run[] }>(`/influencers/${id}/runs`),
    apiGetJson<{ items: Asset[] }>(`/influencers/${id}/assets`),
    apiGetJson<Page[]>("/pages?user_id=1"),
    apiGetJson<{ templates: Template[] }>("/templates"),
  ]);
  return (
    <div className="space-y-7">
      <TopBar
        title={influencer.name}
        right={
          <Link className="action" href="/influencers">
            Back to influencers
          </Link>
        }
      />
      <p className="text-sm text-muted">
        {influencer.niche ? `Niche: ${influencer.niche}` : "No niche set yet"} ·{" "}
        {influencer.status === "active" ? "Running" : influencer.status === "paused" ? "Paused" : "Off"} ·{" "}
        {influencer.description || "No description."}
      </p>
      <InfluencerDetailTabs
        settings={
          <InfluencerEditor
            influencerId={influencer.id}
            pages={pages}
            templates={templates.templates}
            currentPageIds={influencer.page_ids}
            currentTemplates={influencer.preferred_templates}
            postingFrequency={influencer.posting_frequency}
            instagramCrosspostEnabled={influencer.instagram_crosspost_enabled}
            identity={{
              name: influencer.name,
              niche: influencer.niche || "",
              description: influencer.description || "",
              persona: influencer.persona || {},
              personality: influencer.personality || "",
              tone: influencer.tone || "",
              writingStyle: influencer.writing_style || "",
              status: influencer.status,
            }}
          />
        }
        runs={
          <section className="panel space-y-4">
            <h2 className="font-semibold">Recent runs</h2>
            {!runs.items.length ? (
              <p className="text-sm text-muted">No automatic runs yet. Once this influencer is active, each run — what it drafted, checked, and posted — will be listed here.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {runs.items.map((r) => (
                  <li key={r.id} className="flex flex-wrap justify-between gap-2">
                    <span>Automatic run</span>
                    <span>
                      {r.status}
                      {r.judge_score !== null && r.judge_score !== undefined ? ` · judge ${r.judge_score}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        }
        assets={
          <section className="panel space-y-4">
            <h2 className="font-semibold">Versions by channel</h2>
            {!assets.items.length ? (
              <p className="text-sm text-muted">Nothing here yet. After a run, the version prepared for each channel (Facebook post, Instagram caption, story, and so on) will show here.</p>
            ) : (
              <ul className="space-y-3 text-sm">
                {assets.items.map((a) => (
                  <li key={a.id} className="space-y-1 border-b border-stroke pb-3 last:border-0">
                    <div className="flex flex-wrap justify-between gap-2">
                      <span>
                        {a.platform} · {a.form}
                        {a.template_id ? ` · ${a.template_id}` : ""}
                      </span>
                      <span>{a.status}</span>
                    </div>
                    <p className="break-words text-foreground/70">{a.text.slice(0, 280)}</p>
                    <p className="text-xs text-muted">
                      Source: {a.source}
                      {a.series_id ? ` · series ${a.series_id.slice(0, 8)}… part ${a.series_part} of ${a.series_total}` : ""}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        }
      />
    </div>
  );
}
