import { TopBar } from "@/components/TopBar";
import { ResilienceDashboard } from "@/components/ResilienceDashboard";

/** Wave 38 per-route tab/history title. */
export const metadata = { title: "AI resilience · Agentic Panel" };

export default function ResiliencePage() {
  return (
    <div className="space-y-5">
      <TopBar title="AI resilience" />
      <p className="text-sm text-muted">
        Which AI providers generation will try, in what order, how much of
        today&apos;s quota is left, and whether the generation queue is keeping
        up — in plain language, with no made-up numbers.
      </p>
      <ResilienceDashboard />
    </div>
  );
}
