import { TopBar } from "@/components/TopBar";
import { EvergreenPanel } from "@/components/EvergreenPanel";
import { currentSessionUser } from "@/lib/server-api";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Evergreen · Agentic Panel" };

export default async function EvergreenPage() {
  const user = await currentSessionUser();
  return (
    <div className="space-y-5">
      <TopBar title="Evergreen recycling" />
      <EvergreenPanel zone={user?.timezone || "America/New_York"} />
    </div>
  );
}
