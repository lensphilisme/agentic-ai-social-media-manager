import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { DT } from "@/components/LocalizedDeep";
import { ActionButton } from "@/components/ActionButton";
import { ContentCalendar, PostWorkspace } from "./DeferredScheduler";
import { workspaceData } from "@/lib/workspace";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Scheduler · Agentic Panel" };

export default async function SchedulerPage() {
  const { zone, agentNames, pageNames } = await workspaceData();
  return (
    <div className="space-y-7">
      <TopBar title={<DT k="schedulerTitle" en={"Scheduler"} />} right={
        <div className="flex flex-wrap items-start justify-end gap-2">
          {/* Wave 53: scheduling something new was a paragraph link
              below the fold of actions; put it beside Run. */}
          <Link href="/studio?tab=manual" className="action action-primary min-h-11" aria-keyshortcuts="n"><DT k="scheduleAPost" en={"Schedule a post"} /></Link>
          <ActionButton label="Run scheduler" deepKey="runScheduler" endpoint="/scheduler/tick" />
        </div>
      } />
      <p className="text-sm text-muted">
        <DT k="schedulerIntro" en={"Posts scheduled by hand from the Manual Studio (typed posts, approved AI drafts, link drafts) appear here alongside autonomous ones — same scheduled-post queue, published by the same scheduler."} /> <a className="inline-flex min-h-11 items-center underline" href="/studio?tab=manual"><DT k="scheduleManuallyLink" en={"Schedule something manually in the Studio →"} /></a>
      </p>
      <ContentCalendar zone={zone} />
      <PostWorkspace initialView="scheduled" calendar zone={zone} agentNames={agentNames} pageNames={pageNames} />
    </div>
  );
}
