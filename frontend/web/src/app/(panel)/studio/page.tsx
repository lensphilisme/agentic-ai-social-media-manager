import { TopBar } from "@/components/TopBar";
import { workspaceData } from "@/lib/workspace";
import { StudioWorkspace, type StudioTab } from "./StudioWorkspace";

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
  return (
    <div className="space-y-7">
      <TopBar title="Content Studio" />
      <StudioWorkspace {...data} initialTab={initialTab} initialPostId={hasPost ? postId : undefined} />
    </div>
  );
}
