import Link from "next/link";
import { InfluencerEditor } from "@/components/InfluencerEditor";
import { InfluencerDetailSections } from "@/components/InfluencerDetailSections";
import { DT } from "@/components/LocalizedDeep";
import { TopBar } from "@/components/TopBar";
import { apiGetJson } from "@/lib/server-api";
import { cleanRows, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Edit influencer · Agentic Panel" };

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
  const [rawInfluencer, rawRuns, rawAssets, rawPages, rawTemplates] = await Promise.all([
    apiGetJson<unknown>(`/influencers/${encodeURIComponent(id)}`),
    apiGetJson<unknown>(`/influencers/${encodeURIComponent(id)}/runs`).catch(() => null),
    apiGetJson<unknown>(`/influencers/${encodeURIComponent(id)}/assets`).catch(() => null),
    apiGetJson<unknown>("/pages?user_id=1").catch(() => null),
    apiGetJson<unknown>("/templates").catch(() => null),
  ]);
  // Wave 69: the influencer itself wrong shape = honest error +
  // Try again (no white screen); bad runs/assets/pages/templates
  // drop + count, good rows render.
  if (!isRec(rawInfluencer) || idNum(rawInfluencer.id) === null) {
    return (
      <div className="space-y-7">
        <TopBar title={<DT k="editInfluencer" en={"Edit influencer"} />} right={
          <Link className="action" href="/influencers"><DT k="backToInfluencers" en={"Back to influencers"} /></Link>} />
        <p role="alert" className="panel text-sm text-danger">
          <DT k="influencerLoadFailed" en={"This influencer could not be loaded — the server sent an incomplete answer."} />{" "}
          <Link className="underline" href={`/influencers/${encodeURIComponent(id)}`}>
            <DT k="tryAgain" en={"Try again"} />
          </Link>
        </p>
      </div>
    );
  }
  const influencer: Influencer = {
    id: idNum(rawInfluencer.id) ?? 0,
    name: str(rawInfluencer.name, "Influencer", 200),
    niche: str(rawInfluencer.niche, "", 200),
    description: str(rawInfluencer.description, "", 2000),
    page_ids: Array.isArray(rawInfluencer.page_ids)
      ? rawInfluencer.page_ids.map((v) => idNum(v))
        .filter((v): v is number => v !== null)
      : [],
    pages: [],
    preferred_templates: Array.isArray(rawInfluencer.preferred_templates)
      ? rawInfluencer.preferred_templates
        .filter((v): v is string => typeof v === "string")
        .map((v) => v.slice(0, 200))
      : [],
    posting_frequency: num(rawInfluencer.posting_frequency, 1) || 1,
    status: str(rawInfluencer.status, "paused", 50),
    instagram_crosspost_enabled:
      typeof rawInfluencer.instagram_crosspost_enabled === "boolean"
        ? rawInfluencer.instagram_crosspost_enabled : null,
    persona: isRec(rawInfluencer.persona) ? rawInfluencer.persona : {},
    personality: str(rawInfluencer.personality, "", 500),
    tone: str(rawInfluencer.tone, "", 200),
    writing_style: str(rawInfluencer.writing_style, "", 500),
  };
  const runsClean = cleanRows(
    isRec(rawRuns) ? rawRuns.items : rawRuns, (row) => {
      const runId = idNum(row.id);
      return runId === null ? null : {
        id: runId, thread_id: str(row.thread_id, "", 200),
        status: str(row.status, "unknown", 50),
        judge_score: numOrNull(row.judge_score),
        created_at: typeof row.created_at === "string" ? row.created_at : null,
      } satisfies Run;
    }, (row) => row.id);
  const assetsClean = cleanRows(
    isRec(rawAssets) ? rawAssets.items : rawAssets, (row) => {
      const assetId = idNum(row.id);
      return assetId === null ? null : {
        id: assetId, platform: str(row.platform, "", 50),
        form: str(row.form, "", 50),
        template_id: typeof row.template_id === "string" ? row.template_id : null,
        text: str(row.text, "", 10000),
        series_id: typeof row.series_id === "string" ? row.series_id : null,
        series_part: numOrNull(row.series_part),
        series_total: numOrNull(row.series_total),
        source: str(row.source, "", 100), status: str(row.status, "", 50),
      } satisfies Asset;
    }, (row) => row.id);
  const pagesClean = cleanRows(rawPages, (row) => {
    const pageId = idNum(row.id);
    return pageId === null ? null : {
      id: pageId, platform: str(row.platform, "facebook", 50),
      page_name: str(row.page_name, "", 200),
      page_id: str(row.page_id, "", 200),
    } satisfies Page;
  }, (row) => row.id);
  const templatesClean = cleanRows(
    isRec(rawTemplates) ? rawTemplates.templates : rawTemplates, (row) => {
      const tplId = str(row.id, "", 200);
      return tplId ? {
        id: tplId, name: str(row.name, tplId, 200),
        form: str(row.form, "", 50),
        description: str(row.description, "", 1000),
      } satisfies Template : null;
    }, (row) => row.id);
  const runs = { items: runsClean.rows };
  const assets = { items: assetsClean.rows };
  const pages = pagesClean.rows;
  const templates = { templates: templatesClean.rows };
  const dropped = runsClean.dropped + assetsClean.dropped
    + pagesClean.dropped + templatesClean.dropped;
  return (
    <div className="space-y-7">
      <TopBar
        title={influencer.name}
        right={
          <Link className="action" href="/influencers">
            <DT k="backToInfluencers" en={"Back to influencers"} />
          </Link>
        }
      />
      <InfluencerDetailSections
        influencerId={influencer.id}
        dropped={dropped}
        niche={influencer.niche}
        status={influencer.status}
        description={influencer.description}
        runs={runs.items}
        assets={assets.items}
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
      />
    </div>
  );
}
