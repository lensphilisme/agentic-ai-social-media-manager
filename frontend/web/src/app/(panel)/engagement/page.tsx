import Link from "next/link";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { TopBar } from "@/components/TopBar";
import { apiGetJson, apiPostJson } from "@/lib/server-api";
import { EngagementTabs, type EngagementTab } from "./EngagementTabs";
import { EngagementQueueClient } from "./EngagementQueueClient";

type AgentRow = { id: number; name: string; page_id: number };

const VALID_TABS: EngagementTab[] = ["queue", "create", "bulk"];

export default async function EngagementPage({ searchParams }: { searchParams: Promise<{ tab?: string; notice?: string; error?: string }> }) {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);

  const [agents, params] = await Promise.all([
    apiGetJson<AgentRow[]>(`/agents?user_id=${userId}`).catch(() => []),
    searchParams,
  ]);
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

  async function bulkSchedule(formData: FormData) {
    "use server";
    const agentId = Number(formData.get("bulk_agent_id") || 0);
    const urlsRaw = String(formData.get("target_urls") || "");
    const intervalMinutes = Number(formData.get("interval_minutes") || 60);
    const priority = Number(formData.get("bulk_priority") || 1);
    if (!agentId) redirect("/engagement?tab=bulk&error=" + encodeURIComponent("Pick an agent first."));
    const targetUrls = urlsRaw
      .split(/\r?\n/g)
      .map((l) => l.trim())
      .filter(Boolean);
    if (!targetUrls.length) redirect("/engagement?tab=bulk&error=" + encodeURIComponent("Enter at least one target URL."));
    // The backend caps target_urls at 100 per request, so send sequential
    // batches of at most 100 and aggregate the created count. Later
    // batches start where the earlier ones left off (first batch's
    // start_at + offset * interval) so the spacing stays continuous
    // across the whole list instead of restarting at "now" per batch.
    const BATCH_SIZE = 100;
    let created = 0;
    let firstStartMs: number | null = null;
    let failure = "";
    for (let offset = 0; offset < targetUrls.length; offset += BATCH_SIZE) {
      const batch = targetUrls.slice(offset, offset + BATCH_SIZE);
      try {
        const out = await apiPostJson<{ created?: number; start_at?: string }>("/engagement/tasks/bulk-schedule", {
          user_id: userId,
          agent_id: agentId,
          platform: "facebook",
          action_type: "follow",
          target_urls: batch,
          interval_minutes: intervalMinutes,
          priority: [0, 1, 2, 3].includes(priority) ? priority : 1,
          ...(firstStartMs !== null && Number.isFinite(intervalMinutes)
            ? { start_at: new Date(firstStartMs + offset * intervalMinutes * 60_000).toISOString() }
            : {}),
        });
        created += typeof out?.created === "number" ? out.created : batch.length;
        if (firstStartMs === null && out?.start_at) {
          const parsed = Date.parse(out.start_at);
          if (!Number.isNaN(parsed)) firstStartMs = parsed;
        }
      } catch (e) {
        failure = e instanceof Error ? e.message : "Could not schedule those tasks.";
        break;
      }
    }
    if (created > 0) revalidatePath("/engagement");
    if (failure || created < targetUrls.length) {
      const remaining = targetUrls.length - created;
      const message = `Scheduled ${created} of ${targetUrls.length} task(s). ` +
        `The remaining ${remaining} were not confirmed as scheduled${failure ? `: ${failure}` : "."} ` +
        "Check the queue, then resubmit only the URL(s) that are missing so nothing is scheduled twice.";
      redirect(`/engagement?tab=${created > 0 ? "queue" : "bulk"}&error=` + encodeURIComponent(message));
    }
    redirect("/engagement?tab=queue&notice=" + encodeURIComponent(`Scheduled ${created} task(s).`));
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
            <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-warning">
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

  const bulkPanel = (
    <div className="max-w-xl">
      <form action={bulkSchedule} className="rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">Bulk Schedule Follows</div>
        <div className="mt-2 text-xs text-muted">
          Schedules 1 follow per hour (or your interval) as approved tasks. You still execute them manually in Facebook.
        </div>
        <div className="mt-4 space-y-3">
          {agents.length === 0 ? (
            <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-warning">
              No agent exists yet, so there is nothing to queue outreach for.{" "}
              <Link href="/agents/new" className="underline">Create an agent</Link> first (it needs a connected Page).
            </div>
          ) : null}
          <label className="block text-xs text-muted">
            Agent
            <select
              name="bulk_agent_id"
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
            Interval Minutes
            <input
              name="interval_minutes"
              defaultValue={60}
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
            />
          </label>

          <label className="block text-xs text-muted">
            Target URLs (one per line)
            <textarea
              name="target_urls" required
              rows={8}
              className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              placeholder={"https://www.facebook.com/somepage\nhttps://www.facebook.com/profile.php?id=..."}
            />
          </label>


          <label className="block text-xs text-muted">
            Priority
            <select
              name="bulk_priority"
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
            Schedule
          </button>
        </div>
      </form>
    </div>
  );

  return (
    <div className="space-y-7">
      <TopBar title="Engagement Queue" />

      <div className="rounded-2xl border border-amber-300/20 bg-amber-200/10 p-4 text-sm text-warning">
        This queue prepares outreach for you to review and execute in Facebook. Group posting is not supported.
      </div>

      {params.notice ? <div className="rounded-xl border border-emerald-300/20 bg-emerald-300/10 p-3 text-sm text-success">{params.notice}</div> : null}
      {params.error ? <div className="rounded-xl border border-rose-300/20 bg-rose-300/10 p-3 text-sm text-danger">{params.error}</div> : null}
      <EngagementTabs queue={queuePanel} create={createPanel} bulk={bulkPanel} initialTab={initialTab} />

      <div className="rounded-2xl border border-stroke bg-surface p-5 text-sm text-foreground/70">
        This queue is designed for human-in-the-loop engagement: the agent drafts comments and schedules tasks, and you
        execute them in Facebook. This avoids brittle automation and keeps engagement safer.
      </div>
    </div>
  );
}
