import Link from "next/link";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { TopBar } from "@/components/TopBar";
import { apiGetJson, apiPostJson } from "@/lib/server-api";
import { EngagementTabs, type EngagementTab } from "./EngagementTabs";
import { EngagementQueueClient } from "./EngagementQueueClient";
import { BulkImportClient } from "./BulkImportClient";
import { cleanRows, droppedNote, idNum, num, str } from "@/lib/api-shape";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Engagement · Agentic Panel" };

type AgentRow = { id: number; name: string; page_id: number };

const VALID_TABS: EngagementTab[] = ["queue", "create", "bulk"];

export default async function EngagementPage({ searchParams }: { searchParams: Promise<{ tab?: string; notice?: string; error?: string }> }) {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);

  const [rawAgents, params] = await Promise.all([
    apiGetJson<unknown>(`/agents?user_id=${userId}&summary=true`).catch(() => null),
    searchParams,
  ]);
  // Wave 69: agents payload wrong shape / bad rows must not crash
  // agents.length/.map in the create form or queue filters.
  const cleanedAgents = cleanRows(rawAgents, (row) => {
    const id = idNum(row.id);
    return id === null ? null
      : { id, name: str(row.name, `Agent #${id}`, 200), page_id: num(row.page_id) };
  }, (row) => row.id);
  const agents: AgentRow[] = cleanedAgents.rows;
  const agentsDropped = rawAgents === null ? 0 : cleanedAgents.dropped;
  const initialTab: EngagementTab = VALID_TABS.includes(params.tab as EngagementTab)
    ? (params.tab as EngagementTab)
    : "queue";

  async function createTask(formData: FormData) {
    "use server";
    const agentId = Number(formData.get("agent_id") || 0);
    const actionType = String(formData.get("action_type") || "comment");
    const url = String(formData.get("target_url") || "").trim();
    const label = String(formData.get("target_label") || "").trim();
    const priority = Number(formData.get("priority") || 1);
    if (!agentId || !url) redirect("/engagement?tab=create&error=" + encodeURIComponent("Pick an agent and enter a target URL."));
    try { await apiPostJson("/engagement/tasks", {
      user_id: userId,
      agent_id: agentId,
      platform: "facebook",
      action_type: actionType,
      target_url: url,
      target_label: label || null,
      priority: [0, 1, 2, 3].includes(priority) ? priority : 1,
    }); } catch (e) { redirect("/engagement?tab=create&error=" + encodeURIComponent(e instanceof Error ? e.message : "Could not add the task.")); }
    revalidatePath("/engagement");
    redirect("/engagement?tab=queue&notice=" + encodeURIComponent("Task added to the queue."));
  }

  // One walkthrough per tab. Queue is a client component (priority
  // sorting, bulk actions, fail/retry); Create/Bulk stay server forms.
  // All panels stay mounted (hidden, not unmounted) so tab switches
  // never lose typed input.
  const queuePanel = <EngagementQueueClient agents={agents} />;

  const createPanel = (
    <div className="max-w-xl">
      <form action={createTask} className="rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">Create Task</div>
        <div className="mt-4 space-y-3">
          {agents.length === 0 ? (
            <div className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] px-3 py-2 text-sm text-warning">
              No agent exists yet, so there is nothing to queue outreach for.{" "}
              <Link href="/agents/new" className="underline">Create an agent</Link> first (it needs a connected Page).
            </div>
          ) : null}
          <label className="block text-xs text-muted">
            Agent
            <select
              name="agent_id"
              disabled={agents.length === 0}
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              defaultValue={agents[0]?.id || ""}
            >
              {agents.length ? (
                agents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} (#{a.id})
                  </option>
                ))
              ) : (
                <option value="">No agents yet</option>
              )}
            </select>
          </label>

          <label className="block text-xs text-muted">
            Action
            <select
              name="action_type"
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              defaultValue="comment"
            >
              <option value="comment">Comment</option>
              <option value="like">Like</option>
              <option value="follow">Follow</option>
              <option value="share">Share</option>
            </select>
          </label>

          <label className="block text-xs text-muted">
            Target URL
            <input
              name="target_url" required type="url"
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              placeholder="https://www.facebook.com/..."
            />
          </label>

          <label className="block text-xs text-muted">
            Label (optional)
            <input
              name="target_label"
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              placeholder="Creator name or post topic"
            />
          </label>


          <label className="block text-xs text-muted">
            Priority
            <select
              name="priority"
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              defaultValue="1"
            >
              <option value="0">Low</option>
              <option value="1">Normal</option>
              <option value="2">High</option>
              <option value="3">Urgent</option>
            </select>
          </label>

          <button
            type="submit"
            disabled={agents.length === 0}
            title={agents.length === 0 ? "Create an agent first" : undefined}
            className="w-full rounded-xl border border-stroke bg-surface px-4 py-2 text-sm font-medium transition hover:bg-surface-2"
          >
            Add to Queue
          </button>
        </div>
      </form>
    </div>
  );

  const bulkPanel = <BulkImportClient agents={agents} />;

  return (
    <div className="space-y-7">
      <TopBar title="Engagement Queue" />

      <div className="rounded-2xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-4 text-sm text-warning">
        This queue prepares outreach for you to review and execute in Facebook. Group posting is not supported.
      </div>

      {agentsDropped > 0 ? <div role="alert" className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm text-warning">{droppedNote(agentsDropped, "agent")} <Link className="underline" href="/engagement">Try again</Link></div> : null}
      {params.notice ? <div className="rounded-xl border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] p-3 text-sm text-success">{params.notice}</div> : null}
      {params.error ? <div className="rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger">{params.error}</div> : null}
      <EngagementTabs queue={queuePanel} create={createPanel} bulk={bulkPanel} initialTab={initialTab} />

      <div className="rounded-2xl border border-stroke bg-surface p-5 text-sm text-foreground/70">
        This queue is designed for human-in-the-loop engagement: the agent drafts comments and schedules tasks, and you
        execute them in Facebook. This avoids brittle automation and keeps engagement safer.
      </div>
    </div>
  );
}
