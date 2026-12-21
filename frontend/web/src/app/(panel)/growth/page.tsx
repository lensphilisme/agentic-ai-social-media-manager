import { TopBar } from "@/components/TopBar";
import { GrowthClient } from "@/components/GrowthClient";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Growth · Agentic Panel" };

export default function GrowthPage() {
  return (
    <div className="space-y-7">
      <TopBar title="Growth" />
      <GrowthClient />
    </div>
  );
}
