import { TopBar } from "@/components/TopBar";
import { GrowthClient } from "@/components/GrowthClient";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Team · Agentic Panel" };

/** Invite links land here (/team?invite=...); team tools live on Growth. */
export default function TeamPage() {
  return (
    <div className="space-y-7">
      <TopBar title="Team" />
      <GrowthClient />
    </div>
  );
}
