import { TopBar } from "@/components/TopBar";
import { ActionButton } from "@/components/ActionButton";
import { PostWorkspace } from "@/components/PostWorkspace";
import { workspaceData } from "@/lib/workspace";

export default async function SchedulerPage() {
  const { zone, agentNames, pageNames } = await workspaceData();
  return (
    <div className="space-y-7">
      <TopBar title="Scheduler" right={<ActionButton label="Run scheduler" endpoint="/scheduler/tick" />} />
      <p className="text-sm text-white/60">
        Posts scheduled by hand from the Manual Studio (typed posts, approved AI drafts, link drafts) appear here
        alongside autonomous ones — same scheduled-post queue, published by the same scheduler.{" "}
        <a className="underline" href="/studio?tab=manual">Schedule something manually in the Studio →</a>
      </p>
      <PostWorkspace initialView="scheduled" calendar zone={zone} agentNames={agentNames} pageNames={pageNames} />
    </div>
  );
}
