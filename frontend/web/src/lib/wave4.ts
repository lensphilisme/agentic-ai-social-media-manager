/** Wave 4 types: global search, agent health, evergreen recycling. */

export type SearchItem = {
  type: string;
  id: number | string;
  title: string;
  subtitle: string;
  href: string;
  status: string | null;
};

export type SearchGroups = Record<
  "agents" | "pages" | "posts" | "topics" | "templates" | "comments",
  SearchItem[]
>;

export type SearchResponse = { query: string; groups: SearchGroups; total: number };

export const SEARCH_GROUP_LABELS: [keyof SearchGroups, string][] = [
  ["agents", "Agents"],
  ["pages", "Pages"],
  ["posts", "Posts"],
  ["topics", "Topics"],
  ["templates", "Templates"],
  ["comments", "Comments"],
];

export type AgentHealthItem = {
  agent_id: number;
  name: string;
  status: string;
  plain_status: "healthy" | "idle" | "paused" | "needs_attention";
  plain_detail: string;
  // Wave 50 summary=true omits nulls and the per-agent quota copy
  // (read the top-level quota), queue draft/published, Page
  // id/platform and token_status (derivable from pages).
  last_run_at?: string | null;
  last_run_status?: string | null;
  queue_depth: number;
  queue: {
    scheduled: number;
    queued: number;
    draft?: number;
    published?: number;
    overdue: number;
  };
  failures: {
    failed_posts: number;
    failed_runs_7d: number;
    last_error?: string | null;
  };
  pages: { id?: number; name: string; platform?: string; token_status: string }[];
  token_status?: string;
  quota?: {
    scope: string;
    day: string;
    timezone: string;
    text_used: number;
    text_limit: number;
    image_used: number;
    image_limit: number;
  };
  next_scheduled_post_at?: string | null;
  next_posting_slot_at?: string | null;
};

export type AgentQuota = NonNullable<AgentHealthItem["quota"]>;

export type AgentHealthResponse = {
  generated_at: string;
  quota: AgentQuota;
  summary: {
    agents: number;
    healthy: number;
    idle: number;
    paused: number;
    needs_attention: number;
    queue_depth: number;
  };
  agents: AgentHealthItem[];
};

export type EvergreenItem = {
  post_id: number;
  agent_id: number;
  agent_name: string;
  page_id: number;
  content: string;
  content_truncated?: boolean;
  remix_preview?: string | null;
  post_status: string;
  published_time: string | null;
  evergreen: boolean;
  cooldown_days: number;
  max_recycles: number;
  recycle_count: number;
  vary_caption: boolean;
  last_recycled_at: string | null;
  next_eligible_at: string | null;
  status: string;
  href: string;
  pending_variant?: {
    post_id: number;
    post_status: string;
    scheduled_time: string | null;
  } | null;
};

export type EvergreenResponse = {
  items: EvergreenItem[];
  candidates: EvergreenItem[];
};
