import { notFound } from "next/navigation";
import { TopBar } from "@/components/TopBar";
import { AgentEditor } from "@/components/AgentEditor";
import { apiGetJson } from "@/lib/server-api";
import type { ManagedAgent } from "@/lib/agent-types";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Edit agent · Agentic Panel" };

export default async function AgentEditPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  // Wave 46: fetch this agent's full config only — the page used to
  // download every agent's config and find one client-side.
  if (!/^\d+$/.test(id)) notFound();
  let agent: ManagedAgent;
  try {
    agent = await apiGetJson<ManagedAgent>(`/agents/${id}`);
  } catch (cause) {
    // apiGetJson maps a backend 404 to this copy (lib/api.ts).
    if (cause instanceof Error && cause.message.startsWith("That could not be found")) {
      notFound();
    }
    throw cause;
  }
  return (
    <div className="space-y-7">
      <TopBar title={"Edit " + agent.name} />
      <AgentEditor agent={agent} />
    </div>
  );
}
