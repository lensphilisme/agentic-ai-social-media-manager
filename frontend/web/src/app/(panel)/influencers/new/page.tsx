import { InfluencerForm } from "@/components/InfluencerForm";
import { TopBar } from "@/components/TopBar";
import { apiGetJson } from "@/lib/server-api";

type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };

export default async function NewInfluencerPage() {
  const [pages, templates] = await Promise.all([
    apiGetJson<Page[]>("/pages?user_id=1"),
    apiGetJson<{ templates: Template[] }>("/templates"),
  ]);
  return (
    <div className="space-y-7">
      <TopBar title="Create influencer" />
      <InfluencerForm pages={pages} templates={templates.templates} />
    </div>
  );
}
