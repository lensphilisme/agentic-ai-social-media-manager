import Link from "next/link";
import { AgentListClient } from "@/components/AgentListClient";
import { DT } from "@/components/LocalizedDeep";
import { AgentWorkflow } from "@/components/AgentWorkflow";
import { TopBar } from "@/components/TopBar";
import { apiGetJson } from "@/lib/server-api";
import { asArr, bool, cleanRows, idNum, isRec, num, str } from "@/lib/api-shape";
import type { AgentSummary } from "@/lib/agent-types";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Agents · Agentic Panel" };
type Page = { id: number; page_name?: string; page_id: string };
export default async function AgentsPage({ searchParams }: { searchParams: Promise<{ created?: string }> }) {
  const justCreated = (await searchParams).created === "1";
  const [agentsRaw, pagesRaw] = await Promise.all([
    apiGetJson<unknown>("/agents?user_id=1&summary=true"),
    apiGetJson<unknown>("/pages?user_id=1"),
  ]);
  // Wave 66: bad rows are dropped and counted, never a white screen
  // (`agents.filter` on an object, a name that is an object, …).
  const agentsClean = cleanRows<AgentSummary>(agentsRaw, (row) => {
    const id = idNum(row.id);
    const name = str(row.name, "", 200);
    if (id === null || !name) return null;
    return {
      id, name,
      user_id: idNum(row.user_id) ?? 0,
      page_id: idNum(row.page_id) ?? 0,
      page_ids: asArr(row.page_ids).map((v) => idNum(v)).filter((v): v is number => v !== null),
      description: str(row.description, "", 2000),
      niche: str(row.niche, "", 120),
      personality: str(row.personality, "", 500),
      tone: str(row.tone, "", 200),
      posting_frequency: Math.max(0, num(row.posting_frequency, 0)),
      posting_schedule: isRec(row.posting_schedule)
        ? { timezone: str(row.posting_schedule.timezone, "", 80) || undefined }
        : {},
      auto_reply_enabled: bool(row.auto_reply_enabled),
      dm_automation_enabled: bool(row.dm_automation_enabled),
      guardrails: isRec(row.guardrails) ? { preview_mode: bool(row.guardrails.preview_mode) } : {},
      story_enabled: bool(row.story_enabled),
      story_share_all_posts: bool(row.story_share_all_posts),
      status: str(row.status, "paused", 60) || "paused",
    };
  }, (a) => a.id);
  const pagesClean = cleanRows<Page>(pagesRaw, (row) => {
    const id = idNum(row.id);
    const pageId = str(row.page_id, "", 120);
    if (id === null || !pageId) return null;
    return { id, page_id: pageId, page_name: str(row.page_name, "", 200) || undefined };
  }, (p) => p.id);
  const agents = agentsClean.rows;
  const pages = pagesClean.rows;
  const dropped = agentsClean.dropped + pagesClean.dropped;
  const pageNames: Record<number, string> = {};
  for (const p of pages) pageNames[p.id] = p.page_name || p.page_id;
  return (
    <div className="space-y-5 sm:space-y-7">
      <TopBar title={<DT k="agentsManager" en={"Agents Manager"} />} subtitle={<DT k="agentsSubtitle" en={"An agent runs one connected Page. New agents begin paused — review the Page, publishing mode, schedule and limits before starting."} />} right={pages.length ? <Link className="action action-primary" href="/agents/new"><DT k="createAgent" en={"Create agent"} /></Link> : <span className="flex flex-col items-end gap-1"><span aria-disabled="true" className="action action-primary cursor-not-allowed opacity-50"><DT k="createAgent" en={"Create agent"} /></span><span className="text-xs text-muted"><DT k="connectPageFirstLink" en={"Connect a Page first —"} /> <Link href="/pages/connect" className="underline"><DT k="connectNow" en={"connect now"} /></Link></span></span>} />
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          <DT k="agentsDropped" en={"{count} records could not be shown because their data was incomplete. The rest are shown below."} vars={{ count: String(dropped) }} /> <Link className="underline" href="/agents"><DT k="tryAgain" en={"Try again"} /></Link>
        </p>
      ) : null}
      {justCreated && agents.length ? (
        <section aria-label="Next step" className="panel flex flex-wrap items-center justify-between gap-3">
          <p className="min-w-0 text-sm">
            <strong className="font-medium"><DT k="agentCreatedPaused" en={"Agent created — it starts paused."} /></strong>{" "}
            <span className="text-muted"><DT k="agentCreatedBody" en={"Review its Page, schedule and limits below, start it when ready, or make one test post first and check it with your own eyes."} /></span>
          </p>
          <span className="flex flex-wrap gap-2">
            <Link href="/studio?tab=ai" className="action action-primary min-h-11"><DT k="makeFirstPost" en={"Make your first post"} /></Link>
            <Link href="/scheduler" className="action min-h-11"><DT k="seeCalendar" en={"See the calendar"} /></Link>
          </span>
        </section>
      ) : null}
      <AgentWorkflow />
      <AgentListClient agents={agents} pageNames={pageNames} hasPages={pages.length > 0} />
    </div>
  );
}
