import Link from "next/link";
import { workspaceData } from "@/lib/workspace";
import { StudioWorkspace, type StudioTab } from "./StudioWorkspace";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Studio · Agentic Panel" };

const VALID_TABS: StudioTab[] = ["saved", "manual", "ai"];

export default async function StudioPage({ searchParams }: { searchParams: Promise<{ post?: string; tab?: string }> }) {
  const [data, params] = await Promise.all([workspaceData(), searchParams]);
  const postId = Number(params.post);
  const hasPost = Number.isSafeInteger(postId) && postId > 0;
  // A ?post= deep link always opens the Saved tab with that post.
  const initialTab: StudioTab = hasPost
    ? "saved"
    : VALID_TABS.includes(params.tab as StudioTab)
      ? (params.tab as StudioTab)
      : "saved";
  const { dropped, ...workspace } = data;
  return (
    <div className="space-y-7">
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {dropped} agent/Page record{dropped === 1 ? "" : "s"} could not be shown because{" "}
          {dropped === 1 ? "its" : "their"} data was incomplete. The rest are shown below.{" "}
          <Link className="underline" href="/studio">Try again</Link>
        </p>
      ) : null}
      {/* Wave 55: localized header renders inside StudioWorkspace. */}
      <StudioWorkspace {...workspace} initialTab={initialTab} initialPostId={hasPost ? postId : undefined} />
    </div>
  );
}
