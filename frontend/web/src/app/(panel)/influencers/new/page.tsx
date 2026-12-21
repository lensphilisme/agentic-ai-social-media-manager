import { InfluencerForm } from "@/components/InfluencerForm";
import { TopBar } from "@/components/TopBar";
import { DT } from "@/components/LocalizedDeep";
import { apiGetJson } from "@/lib/server-api";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Create influencer · Agentic Panel" };

type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };

export default async function NewInfluencerPage() {
  const [pages, templates] = await Promise.all([
    apiGetJson<Page[]>("/pages?user_id=1"),
    apiGetJson<{ templates: Template[] }>("/templates"),
  ]);
  return (
    <div className="space-y-7">
      <TopBar title={<DT k="createInfluencer" en={"Create influencer"} />} />
      <InfluencerForm pages={pages} templates={templates.templates} />
    </div>
  );
}
