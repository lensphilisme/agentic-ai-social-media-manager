import { TopBar } from "@/components/TopBar";
import { GrowthClient } from "@/components/GrowthClient";

export default function GrowthPage() {
  return (
    <div className="space-y-7">
      <TopBar title="Growth" />
      <GrowthClient />
    </div>
  );
}
