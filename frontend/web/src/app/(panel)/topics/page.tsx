import { TopBar } from "@/components/TopBar";
import { TopicsClient } from "./topicsClient";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Topics · Agentic Panel" };

export default function TopicsPage() {
  return (
    <div className="space-y-7">
      <TopBar title="Topics" />
      <TopicsClient />
    </div>
  );
}

