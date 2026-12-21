import { TopBar } from "@/components/TopBar";
import { AgentHealthDashboard } from "@/components/AgentHealthDashboard";
import { currentSessionUser } from "@/lib/server-api";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Agent health · Agentic Panel" };

export default async function AgentHealthPage() {
  const user = await currentSessionUser();
  return (
    <div className="space-y-5">
      <TopBar title="Agent health" />
      <p className="text-sm text-muted">
        One plain status per agent: last run, queue depth, failures, Page
        connection, daily-limit use and what is scheduled next — with pause, resume
        and run-now in one click.
      </p>
      <AgentHealthDashboard zone={user?.timezone || "America/New_York"} />
    </div>
  );
}
