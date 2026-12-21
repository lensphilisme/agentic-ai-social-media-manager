import { TopBar } from "@/components/TopBar";
import { DT } from "@/components/LocalizedDeep";
import { currentSessionUser } from "@/lib/server-api";
import { CommentsClient } from "./DeferredComments";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Comments · Agentic Panel" };

export default async function CommentsPage({ searchParams }: {
  searchParams: Promise<{
    status?: string; category?: string; sentiment?: string;
    agent_id?: string; sort?: string; q?: string;
  }>;
}) {
  const [user, params] = await Promise.all([currentSessionUser(), searchParams]);
  // Wave 60: the whole filter view is deep-linkable, not just status.
  // Validation against the allowed values happens in CommentsClient;
  // invalid params fall back to the unfiltered inbox there.
  const urlFilters = {
    status: params.status || "",
    category: params.category || "",
    sentiment: params.sentiment || "",
    agent_id: params.agent_id || "",
    sort: params.sort || "",
    q: params.q || "",
  };
  return (
    <div className="space-y-7">
      <TopBar title={<DT k="commentsCenter" en={"Comments Center"} />} />
      <CommentsClient
        zone={user?.timezone || "America/New_York"}
        initialStatus={urlFilters.status}
        urlFilters={urlFilters}
      />
    </div>
  );
}
