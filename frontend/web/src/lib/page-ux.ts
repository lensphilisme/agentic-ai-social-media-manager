/** Wave 34: pure helpers for Pages / connect / Instagram UX.
 * No React, no fetch — node-assertable. Status derivation mirrors
 * backend/api/routes/pages.py (connection_status / instagram_status) so an
 * older backend without the additive fields still renders honestly. */

export type ConnectionStatus = "connected" | "needs_reconnect" | "disconnected" | "unknown";
export type InstagramStatus = "linked" | "linked_paused" | "not_recorded" | "disconnected";

export type PageLike = {
  id: number;
  page_id: string;
  page_name?: string | null;
  instagram_id?: string | null;
  instagram_username?: string | null;
  credential_issue_at?: string | null;
  caption_language?: string | null;
  token_stored?: boolean;
  connection_status?: string;
  instagram_status?: string;
};

export const LANGUAGE_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Use agent language" },
  { value: "en", label: "English" },
  { value: "es", label: "Español (Spanish)" },
  { value: "ht", label: "Kreyòl ayisyen (Haitian Creole)" },
  { value: "fr", label: "Français (French)" },
  { value: "pt", label: "Português (Portuguese)" },
];

export function languageLabel(code?: string | null): string {
  if (!code) return "Agent language";
  return LANGUAGE_OPTIONS.find((o) => o.value === code)?.label ?? code;
}

export function connectionStatus(page: PageLike): ConnectionStatus {
  const known = page.connection_status;
  if (known === "connected" || known === "needs_reconnect" || known === "disconnected") return known;
  // Older backend: token_stored absent means we cannot tell a disconnect
  // (token deleted + issue stamp) from a rejection — say unknown rather
  // than blaming Facebook.
  if (page.token_stored === false) return "disconnected";
  if (page.credential_issue_at) return page.token_stored ? "needs_reconnect" : "unknown";
  if (page.credential_issue_at === null) return "connected";
  return "unknown";
}

export function instagramStatus(page: PageLike): InstagramStatus {
  const known = page.instagram_status;
  if (known === "linked" || known === "linked_paused" || known === "not_recorded" || known === "disconnected") return known;
  const status = connectionStatus(page);
  const linked = Boolean(page.instagram_id || page.instagram_username);
  if (status === "disconnected") return "disconnected";
  if (linked && status === "needs_reconnect") return "linked_paused";
  if (linked) return "linked";
  return "not_recorded";
}

export function connectionLabel(page: PageLike): string {
  switch (connectionStatus(page)) {
    case "connected": return "Connected";
    case "needs_reconnect": return "Needs reconnect";
    case "disconnected": return "Disconnected";
    default: return "Connection status unknown";
  }
}

/** One honest line about Instagram for a Page card. */
export function instagramLine(page: PageLike): string {
  const handle = page.instagram_username ? `@${page.instagram_username}` : null;
  switch (instagramStatus(page)) {
    case "linked":
      return handle ? `Instagram ${handle} linked` : "Instagram account linked";
    case "linked_paused":
      return `${handle ? `Instagram ${handle}` : "Instagram"} linked but paused until this Page is reconnected`;
    case "disconnected":
      return "Instagram link removed when this Page was disconnected";
    default:
      // Manual-token connects never checked Instagram: absence of a
      // recorded link is not proof there is none.
      return "No Instagram recorded — reconnect with Facebook Login to check for a linked professional account";
  }
}

export function reconnectHref(page: PageLike): string {
  return `/pages/connect?reconnect=${encodeURIComponent(page.page_id)}&name=${encodeURIComponent(page.page_name || "")}`;
}

export type PageFilter = "all" | "connected" | "needs_reconnect" | "disconnected" | "instagram" | "no_instagram";

export function pageMatchesFilter(page: PageLike, filter: PageFilter): boolean {
  switch (filter) {
    case "all": return true;
    case "instagram": return instagramStatus(page) === "linked" || instagramStatus(page) === "linked_paused";
    case "no_instagram": return instagramStatus(page) === "not_recorded";
    default: return connectionStatus(page) === filter;
  }
}

function fold(value: string): string {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/** Accent-insensitive multi-term AND search over name / ids / IG handle / language. */
export function pageMatchesSearch(page: PageLike, query: string): boolean {
  const terms = fold(query).split(/\s+/).filter(Boolean);
  if (!terms.length) return true;
  const haystack = fold([
    page.page_name || "", page.page_id, String(page.id),
    page.instagram_username || "", page.instagram_id || "",
    page.caption_language || "", languageLabel(page.caption_language), connectionLabel(page),
  ].join(" "));
  return terms.every((term) => haystack.includes(term));
}

export type PageSort = "attention" | "name" | "language";

const ATTENTION_RANK: Record<ConnectionStatus, number> = {
  needs_reconnect: 0, disconnected: 1, unknown: 2, connected: 3,
};

export function sortPages<T extends PageLike>(pages: T[], sort: PageSort): T[] {
  const byName = (a: T, b: T) =>
    (a.page_name || a.page_id).localeCompare(b.page_name || b.page_id, undefined, { sensitivity: "base" });
  return [...pages].sort((a, b) => {
    if (sort === "name") return byName(a, b);
    if (sort === "language") {
      return languageLabel(a.caption_language).localeCompare(languageLabel(b.caption_language)) || byName(a, b);
    }
    return ATTENTION_RANK[connectionStatus(a)] - ATTENTION_RANK[connectionStatus(b)] || byName(a, b);
  });
}

export function pageSummary(pages: PageLike[]): {
  total: number; connected: number; needsReconnect: number; disconnected: number;
  instagramLinked: number; noInstagramRecorded: number;
} {
  return {
    total: pages.length,
    connected: pages.filter((p) => connectionStatus(p) === "connected").length,
    needsReconnect: pages.filter((p) => connectionStatus(p) === "needs_reconnect").length,
    disconnected: pages.filter((p) => connectionStatus(p) === "disconnected").length,
    instagramLinked: pages.filter((p) => pageMatchesFilter(p, "instagram")).length,
    noInstagramRecorded: pages.filter((p) => instagramStatus(p) === "not_recorded").length,
  };
}

export type BulkSettingsChoice = {
  /** undefined = leave languages alone; "" = clear to inherit; code = set. */
  language?: string;
  storyEnabled?: boolean;
  storyShareAll?: boolean;
  instagramCrosspost?: boolean;
};

/** Build the POST /pages/bulk-settings body, or null when nothing chosen. */
export function bulkSettingsBody(pageIds: number[], choice: BulkSettingsChoice): Record<string, unknown> | null {
  const ids = [...new Set(pageIds)];
  if (!ids.length) return null;
  const body: Record<string, unknown> = { page_ids: ids };
  if (choice.language !== undefined) body.caption_language = choice.language || null;
  if (choice.storyEnabled !== undefined) body.story_enabled = choice.storyEnabled;
  if (choice.storyShareAll !== undefined) body.story_share_all_posts = choice.storyShareAll;
  if (choice.instagramCrosspost !== undefined) body.instagram_crosspost_enabled = choice.instagramCrosspost;
  return Object.keys(body).length > 1 ? body : null;
}

/** Plain-language recap of a bulk apply, for the status line. */
export function bulkSettingsSummary(choice: BulkSettingsChoice, pageCount: number, agentsUpdated: number): string {
  const parts: string[] = [];
  if (choice.language !== undefined) {
    parts.push(choice.language ? `caption language ${languageLabel(choice.language)}` : "caption language back to agent default");
  }
  if (choice.storyEnabled !== undefined) parts.push(`Stories ${choice.storyEnabled ? "on" : "off"}`);
  if (choice.storyShareAll !== undefined) parts.push(`share every post to Stories ${choice.storyShareAll ? "on" : "off"}`);
  if (choice.instagramCrosspost !== undefined) parts.push(`Instagram cross-post ${choice.instagramCrosspost ? "on" : "off"}`);
  const agentNote = agentsUpdated
    ? ` ${agentsUpdated} agent${agentsUpdated === 1 ? "" : "s"} feeding ${pageCount === 1 ? "it" : "them"} updated.`
    : "";
  return `Applied ${parts.join(", ")} to ${pageCount} Page${pageCount === 1 ? "" : "s"}.${agentNote}`;
}
