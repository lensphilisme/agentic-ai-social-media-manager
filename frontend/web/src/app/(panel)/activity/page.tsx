import { TopBar } from "@/components/TopBar";
import { currentSessionUser } from "@/lib/server-api";
import { ActivityClient } from "./ActivityClient";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Activity · Agentic Panel" };

export default async function ActivityPage({ searchParams }: { searchParams: Promise<{ status?: string; kind?: string; page?: string; agent?: string; from?: string; through?: string }> }) {
  const [user, params] = await Promise.all([currentSessionUser(), searchParams]);
  return <div className="space-y-7"><TopBar title="Activity & alerts" /><ActivityClient zone={user?.timezone || "America/New_York"} initialStatus={params.status ?? ""} initialKind={params.kind ?? ""} initialPage={params.page ?? ""} initialAgent={params.agent ?? ""} initialFrom={params.from ?? ""} initialThrough={params.through ?? ""} /></div>;
}
