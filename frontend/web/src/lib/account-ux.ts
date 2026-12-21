/**
 * Wave 31: pure helpers for account / settings / team / security UX.
 * Kept framework-free so the finder ranking, role wording, key/webhook
 * status, backup preview and session labels are unit-testable without
 * rendering (node asserts in the wave proof, same pattern as
 * lib/studio-speed.ts).
 */

export { copyText, webhookEventLabel, webhookHealth, WEBHOOK_EVENT_LABELS, type DeliveryLike } from "./webhook-ux";

// ---------------------------------------------------------------- finder

export type SettingsEntry = {
  label: string;
  /** Account tab id, when the setting lives on /account. */
  tab?: string;
  /** Route to leave /account for (webhooks, team, legal…). */
  href?: string;
  where: string;
  keywords: string;
};

/**
 * Every account-adjacent setting a person might hunt for, including the
 * ones that do NOT live on /account (webhooks are under Notifications,
 * team under Team) — "where is X?" should answer even when X moved.
 */
export const SETTINGS_INDEX: SettingsEntry[] = [
  { label: "Timezone", tab: "profile", where: "Profile & usage", keywords: "timezone time zone clock schedule hours local midnight" },
  { label: "Daily generation limits", tab: "profile", where: "Profile & usage", keywords: "limits quota daily text image generations cap raise lower" },
  { label: "Usage today", tab: "profile", where: "Profile & usage", keywords: "usage used quota remaining today reset" },
  { label: "Appearance (light / dark)", tab: "profile", where: "Profile & usage", keywords: "theme dark light appearance colour color mode" },
  { label: "AI provider & API key", tab: "ai", where: "AI writing", keywords: "ai provider key gemini groq openai anthropic muse model writing test connection" },
  { label: "AI gateway health", tab: "ai", where: "AI writing", keywords: "gateway muse health queue offline generation stuck" },
  { label: "API keys (scoped)", tab: "api-keys", where: "API keys", keywords: "api key token scoped access automation script bearer rotate revoke expiry" },
  { label: "Webhooks", href: "/notifications", where: "Notifications", keywords: "webhook notify slack discord zapier signing secret delivery events callback" },
  { label: "Team members, invites & roles", href: "/team", where: "Team", keywords: "team invite member role admin editor viewer workspace share access remove" },
  { label: "Backup, export & restore", tab: "backup", where: "Backup & app", keywords: "backup export import restore download data json parts media" },
  { label: "Install the app", tab: "backup", where: "Backup & app", keywords: "install app pwa phone home screen download" },
  { label: "Getting-started checklist", tab: "backup", where: "Backup & app", keywords: "onboarding checklist setup getting started reopen" },
  { label: "Change password", tab: "security", where: "Security", keywords: "password change reset login credentials" },
  { label: "Two-step verification (authenticator)", tab: "security", where: "Security", keywords: "2fa totp authenticator two step verification mfa" },
  { label: "Recovery codes", tab: "security", where: "Security", keywords: "recovery codes backup codes lost phone authenticator" },
  { label: "Active sessions & devices", tab: "sessions", where: "Sessions & activity", keywords: "sessions devices signed in revoke logout sign out everywhere" },
  { label: "Recent security activity", tab: "sessions", where: "Sessions & activity", keywords: "security activity events sign-ins history audit log" },
  { label: "Notifications", href: "/notifications", where: "Notifications", keywords: "notifications alerts approvals failures bell" },
  { label: "Connected Pages", href: "/pages", where: "Pages", keywords: "pages facebook instagram connect reconnect token disconnect" },
  { label: "Privacy, terms & data deletion", href: "/data-deletion", where: "Legal", keywords: "privacy terms data deletion delete account gdpr legal" },
];

const fold = (s: string) =>
  s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

/**
 * Multi-term AND search ("ai key", "sign out", "team role") with
 * label hits ranked above keyword-only hits. The old finder did a
 * single substring test, so "AI key" matched nothing.
 */
export function searchSettings(query: string): SettingsEntry[] {
  const terms = fold(query).split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  const scored: { entry: SettingsEntry; score: number }[] = [];
  for (const entry of SETTINGS_INDEX) {
    const label = fold(entry.label);
    const hay = `${label} ${fold(entry.where)} ${fold(entry.keywords)}`;
    if (!terms.every((t) => hay.includes(t))) continue;
    let score = 0;
    for (const t of terms) {
      if (label.startsWith(t)) score += 4;
      else if (label.includes(t)) score += 3;
      else score += 1;
    }
    scored.push({ entry, score });
  }
  return scored.sort((a, b) => b.score - a.score).map((s) => s.entry);
}

// ------------------------------------------------------------------ roles

export const ROLE_DESCRIPTIONS: Record<string, string> = {
  owner: "Everything, including account, security and AI settings.",
  admin: "Everything an editor can do, plus connect Pages, manage the team and webhooks. Cannot change the owner's account or security settings.",
  editor: "Create and edit content, agents and schedules. Cannot connect Pages, manage the team, or change account settings.",
  viewer: "Read-only. Can look at everything in the workspace, change nothing.",
};

export function roleDescription(role: string): string {
  return ROLE_DESCRIPTIONS[role] ?? role;
}

/** Plain-language summary of what an API key can actually do. */
export function apiKeyAccessSummary(role: string, scopes: string[]): string {
  const read = scopes.includes("read");
  const write = scopes.includes("write");
  if (!read && !write) return "No scopes picked — this key would be able to do nothing.";
  if (role === "viewer" && write)
    return "Viewer role is read-only, so the write scope has no effect — pick Editor or Admin if this key must change things.";
  const base = write
    ? "Can read and change workspace content"
    : "Can only read workspace content";
  const rolePart =
    role === "admin"
      ? ", including Pages and team-level actions"
      : role === "editor"
        ? ", but not Pages, team or account settings"
        : "";
  return `${base}${rolePart}. Never account settings, keys, webhooks or the team.`;
}

export type ApiKeyStatus = "active" | "revoked" | "expired" | "expiring-soon" | "never-used";

export function apiKeyStatus(
  key: { revoked: boolean; expires_at: string | null; last_used_at: string | null },
  now: Date = new Date(),
): { status: ApiKeyStatus; label: string } {
  if (key.revoked) return { status: "revoked", label: "Revoked" };
  if (key.expires_at) {
    const ms = new Date(key.expires_at).getTime() - now.getTime();
    if (Number.isFinite(ms) && ms <= 0) return { status: "expired", label: "Expired" };
    if (Number.isFinite(ms) && ms < 14 * 86400_000) {
      const days = Math.max(1, Math.ceil(ms / 86400_000));
      return { status: "expiring-soon", label: `Expires in ${days} day${days === 1 ? "" : "s"} — rotate soon` };
    }
  }
  if (!key.last_used_at) return { status: "never-used", label: "Never used yet" };
  return { status: "active", label: "Active" };
}

// ------------------------------------------------------------- AI provider

/**
 * Soft format check so a pasted-wrong-provider key is caught before a
 * round-trip test. Returns a warning string or "" — never blocks,
 * providers change formats.
 */
export function providerKeyWarning(provider: string, key: string): string {
  const k = key.trim();
  if (!k) return "";
  if (/\s/.test(k)) return "This key contains spaces — it was probably copied with extra text. Paste only the key itself.";
  const looks: Record<string, { re: RegExp; hint: string }> = {
    gemini: { re: /^AIza[\w-]{10,}$/, hint: "Gemini keys usually start with “AIza”" },
    groq: { re: /^gsk_[\w-]{10,}$/, hint: "Groq keys usually start with “gsk_”" },
    openai: { re: /^sk-[\w-]{10,}$/, hint: "OpenAI keys usually start with “sk-”" },
    anthropic: { re: /^sk-ant-[\w-]{10,}$/, hint: "Anthropic keys usually start with “sk-ant-”" },
  };
  const rule = looks[provider];
  if (rule && !rule.re.test(k)) return `${rule.hint} — double-check you pasted the right provider's key. You can still test it.`;
  return "";
}

// ----------------------------------------------------------------- backup

export type BackupPreview = {
  agents: number; pages: number; posts: number; comments: number;
  mediaIncluded: number; mediaOmitted: number;
  postsTruncated: boolean; isPart: boolean; partInfo: string;
  warnings: string[];
};

type BackupShape = {
  agents?: unknown[]; pages?: unknown[]; posts?: unknown[]; comments?: unknown[];
  media?: { data_b64?: string | null; omitted_reason?: string | null }[];
  posts_truncated?: boolean;
  media_chunk?: { offset: number; next_offset: number | null; total_entries: number };
  [key: string]: unknown;
};

/** Summarise a chosen backup file BEFORE anything is imported. */
export function previewBackup(data: BackupShape): BackupPreview {
  // Wave 69: a hand-edited/corrupt backup file must preview honestly,
  // not crash the panel (media as a string, chunk fields as objects).
  const rec = (v: unknown): Record<string, unknown> | null =>
    typeof v === "object" && v !== null && !Array.isArray(v)
      ? (v as Record<string, unknown>) : null;
  const body = rec(data) ?? {};
  const arrLen = (v: unknown) => (Array.isArray(v) ? v.length : 0);
  const media = (Array.isArray(body.media) ? body.media : [])
    .map((m) => rec(m) ?? {});
  const omitted = media.filter((m) => m.omitted_reason || !m.data_b64).length;
  const chunkRec = rec(body.media_chunk);
  const chunkNum = (v: unknown) =>
    typeof v === "number" && Number.isFinite(v) ? v : 0;
  const chunk = chunkRec ? {
    offset: chunkNum(chunkRec.offset),
    next_offset: typeof chunkRec.next_offset === "number" ? chunkRec.next_offset : null,
    total_entries: chunkNum(chunkRec.total_entries),
  } : undefined;
  const warnings: string[] = [];
  if (!arrLen(body.agents)) warnings.push("No agents in this file — importing would only apply settings/presets it carries.");
  if (body.posts_truncated) warnings.push("The post list was truncated at export time; older posts are not in this file.");
  if (omitted) warnings.push(`${omitted} media file${omitted === 1 ? " is" : "s are"} named in the file but not included (over the size cap) — they will not come back from this file alone.`);
  if (chunk && chunk.offset > 0) warnings.push("This looks like a later part of a split backup. Import part 1 first, then the rest in order.");
  if (chunk && chunk.next_offset !== null) warnings.push("More media parts exist after this one — import them in order to get every file.");
  return {
    agents: arrLen(body.agents),
    pages: arrLen(body.pages),
    posts: arrLen(body.posts),
    comments: arrLen(body.comments),
    mediaIncluded: media.length - omitted,
    mediaOmitted: omitted,
    postsTruncated: Boolean(body.posts_truncated),
    isPart: Boolean(chunk),
    partInfo: chunk
      ? `Media entries ${chunk.offset + 1}–${chunk.offset + media.length} of ${chunk.total_entries}`
      : "",
    warnings,
  };
}

// ---------------------------------------------------------------- sessions

/** "in 3 days" / "tomorrow" / "today" for a session expiry. */
export function relativeExpiry(iso: string, now: Date = new Date()): string {
  if (typeof iso !== "string" || !iso) return "";
  const t = new Date(iso.replace(" ", "T") + (/(?:Z|[+-]\d\d:?\d\d)$/i.test(iso) ? "" : "Z")).getTime();
  if (!Number.isFinite(t)) return "";
  const days = Math.floor((t - now.getTime()) / 86400_000);
  if (days < 0) return "expired";
  if (days === 0) return "expires today";
  if (days === 1) return "expires tomorrow";
  if (days < 30) return `expires in ${days} days`;
  const months = Math.round(days / 30);
  return `expires in about ${months} month${months === 1 ? "" : "s"}`;
}

const EVENT_LABELS: Record<string, string> = {
  login: "Signed in",
  login_failed: "Failed sign-in attempt",
  logout: "Signed out",
  password_changed: "Password changed",
  totp_setup_started: "Authenticator setup started",
  totp_enabled: "Authenticator enabled",
  totp_disabled: "Authenticator disabled",
  session_revoked: "Session revoked",
  sessions_revoked_others: "Other sessions signed out",
  account_settings_updated: "Account settings updated",
  api_key_created: "API key created",
  api_key_revoked: "API key revoked",
  api_key_rotated: "API key rotated",
  webhook_created: "Webhook added",
  webhook_updated: "Webhook updated",
  webhook_deleted: "Webhook deleted",
  team_invite_created: "Team invite created",
  team_invite_accepted: "Team invite accepted",
  team_member_removed: "Team member removed",
  team_member_role_changed: "Team member role changed",
};

export function securityEventLabel(eventType: string): string {
  return EVENT_LABELS[eventType] ??
    eventType.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
}

/** Invite expiry countdown label. */
export function inviteExpiryLabel(expiresAt: string, expired: boolean, now: Date = new Date()): string {
  if (expired) return "expired — create a new invite";
  const rel = relativeExpiry(expiresAt, now);
  return rel ? rel.replace("expires", "expires") : "";
}

// ------------------------------------------------------------------ misc

/** Rough password strength for the change-password meter (0–4). */
export function passwordStrength(pw: string): { score: number; label: string } {
  if (!pw) return { score: 0, label: "" };
  let score = 0;
  if (pw.length >= 12) score += 1;
  if (pw.length >= 16) score += 1;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score += 1;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score += 1;
  const labels = ["Too short — at least 12 characters", "Okay", "Good", "Strong", "Very strong"];
  return { score, label: pw.length < 12 ? labels[0] : labels[Math.max(1, score)] };
}
