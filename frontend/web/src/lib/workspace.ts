import "server-only";

import { apiGetJson, currentSessionUser } from "./server-api";
import { bool, cleanRows, idNum, isRec, str } from "./api-shape";

export type WorkspaceAgent = {
  id: number;
  name: string;
  page_id: number;
  story_enabled?: boolean;
  story_share_all_posts?: boolean;
  posting_schedule?: { timezone?: string };
};
export type WorkspacePage = {
  id: number;
  page_id: string;
  platform: string;
  page_name?: string | null;
};

/**
 * Wave 66: agents/pages feed Studio + Scheduler pickers. A payload
 * that is not an array, or rows without a usable id/name, used to
 * crash the server render (`agents.map` on an object, a name that
 * is an object). Bad rows are dropped and counted so the page can
 * say so; good rows render normally.
 */
export async function workspaceData() {
  const [user, agentsRaw, pagesRaw] = await Promise.all([
    currentSessionUser(),
    apiGetJson<unknown>("/agents?user_id=1&summary=true"),
    apiGetJson<unknown>("/pages?user_id=1"),
  ]);
  const agentsClean = cleanRows<WorkspaceAgent>(agentsRaw, (row) => {
    const id = idNum(row.id);
    const name = str(row.name, "", 200);
    if (id === null || !name) return null;
    return {
      id, name,
      page_id: idNum(row.page_id) ?? 0,
      story_enabled: bool(row.story_enabled),
      story_share_all_posts: bool(row.story_share_all_posts),
      posting_schedule: isRec(row.posting_schedule)
        ? { timezone: str(row.posting_schedule.timezone, "", 80) || undefined }
        : undefined,
    };
  }, (a) => a.id);
  const pagesClean = cleanRows<WorkspacePage>(pagesRaw, (row) => {
    const id = idNum(row.id);
    const pageId = str(row.page_id, "", 120);
    if (id === null || !pageId) return null;
    return {
      id, page_id: pageId,
      platform: str(row.platform, "", 60),
      page_name: typeof row.page_name === "string" ? row.page_name.slice(0, 200) : null,
    };
  }, (p) => p.id);
  const agents = agentsClean.rows;
  const pages = pagesClean.rows;
  const agentNames = Object.fromEntries(agents.map((agent) => [agent.id, agent.name]));
  const pageNames = Object.fromEntries(pages.map((page) => [page.id, page.page_name || page.page_id]));
  const zone = typeof user?.timezone === "string" && user.timezone
    ? user.timezone.slice(0, 80) : "America/New_York";
  return {
    zone, agents, pages, agentNames, pageNames,
    dropped: agentsClean.dropped + pagesClean.dropped,
  };
}
