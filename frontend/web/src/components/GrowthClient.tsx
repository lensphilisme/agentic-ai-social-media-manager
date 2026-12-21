"use client";
import { useCallback, useEffect, useState } from "react";
import {
  apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson,
  setWorkspaceOwnerId, workspaceOwnerId,
} from "@/lib/api";
import { SearchableSelect } from "@/components/FormKit";
import { useConfirm } from "@/components/FormKitConfirm";
import { ToastStack, useToasts } from "@/components/FormKitToast";
import { ErrorRetry, ListSkeleton } from "@/components/Skeleton";
import dynamic from "next/dynamic";
import type { Agent, Competitor, Competitors, DmStatus } from "./GrowthSections";

// Wave 113: DM + competitor sections are below the Team fold on
// /growth and /team — lazy chunks (ssr:false, Wave 80/96 precedent:
// they render from client-fetched data) instead of sync JS. The
// loading fallback keeps each section heading + panel shape so the
// page does not jump or lose its outline while the chunk lands.
const GrowthDmSection = dynamic(
  () => import("./GrowthSections").then((m) => m.GrowthDmSection),
  { ssr: false, loading: () => (
    <section className="panel space-y-4">
      <h2 className="font-semibold">Comment-to-DM automation</h2>
      <ListSkeleton label="Loading DM automation…" rows={2} />
    </section>
  ) },
);
const GrowthCompetitorSection = dynamic(
  () => import("./GrowthSections").then((m) => m.GrowthCompetitorSection),
  { ssr: false, loading: () => (
    <section className="panel space-y-4">
      <h2 className="font-semibold">Competitor tracking</h2>
      <ListSkeleton label="Loading competitor tracking…" rows={2} />
    </section>
  ) },
);
import { copyText, inviteExpiryLabel, roleDescription } from "@/lib/account-ux";
import {
  bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str,
  type Rec,
} from "@/lib/api-shape";

type Team = {
  workspace_owner_id: number; workspace_owner_email: string | null;
  your_role: string; your_permissions: Record<string, boolean>;
  members: { member_id: number; email: string | null; role: string }[];
  pending_invites: { id: number; role: string; invited_email: string | null; expires_at: string; expired: boolean }[];
  workspaces: { owner_id: number; owner_email: string | null; role: string }[];
};
const ROLES = ["admin", "editor", "viewer"];

/**
 * Wave 70: Growth/Team payloads sanitised at the fetch boundary
 * (api-shape contract). Core identity wrong (team owner/role) =
 * honest load error; bad member/invite/keyword/competitor rows
 * drop + count; permissions fail closed (non-object = no rights,
 * never a `.manage_team` crash or a phantom admin).
 */
const optEmail = (v: unknown): string | null =>
  typeof v === "string" && v ? v.slice(0, 320) : null;

function cleanTeam(raw: unknown): { team: Team; dropped: number } {
  if (!isRec(raw)) throw new Error("Team details could not be loaded — try again in a moment.");
  const ownerId = idNum(raw.workspace_owner_id);
  const yourRole = str(raw.your_role, "", 50);
  if (ownerId === null || !yourRole) {
    throw new Error("Team details could not be loaded — try again in a moment.");
  }
  const permissions: Record<string, boolean> = {};
  if (isRec(raw.your_permissions)) {
    for (const [k, v] of Object.entries(raw.your_permissions)) permissions[k] = v === true;
  }
  const members = cleanRows(raw.members, (row) => {
    const memberId = idNum(row.member_id);
    const role = str(row.role, "", 50);
    if (memberId === null || !ROLES.includes(role)) return null;
    return { member_id: memberId, email: optEmail(row.email), role };
  }, (m) => m.member_id);
  const invites = cleanRows(raw.pending_invites, (row) => {
    const id = idNum(row.id);
    const role = str(row.role, "", 50);
    if (id === null || !role) return null;
    return {
      id, role, invited_email: optEmail(row.invited_email),
      expires_at: str(row.expires_at, "", 100), expired: bool(row.expired),
    };
  }, (i) => i.id);
  const workspaces = cleanRows(raw.workspaces, (row) => {
    const owner = idNum(row.owner_id);
    const role = str(row.role, "", 50);
    if (owner === null || !role) return null;
    return { owner_id: owner, owner_email: optEmail(row.owner_email), role };
  }, (w) => w.owner_id);
  return {
    dropped: members.dropped + invites.dropped + workspaces.dropped,
    team: {
      workspace_owner_id: ownerId,
      workspace_owner_email: optEmail(raw.workspace_owner_email),
      your_role: yourRole, your_permissions: permissions,
      members: members.rows, pending_invites: invites.rows,
      workspaces: workspaces.rows,
    },
  };
}

function cleanAgents(raw: unknown): { agents: Agent[]; dropped: number } {
  const cleaned = cleanRows(raw, (row) => {
    const id = idNum(row.id);
    const name = str(row.name, "", 200);
    if (id === null || !name) return null;
    return { id, name, dm_automation_enabled: bool(row.dm_automation_enabled) };
  }, (a) => a.id);
  return { agents: cleaned.rows, dropped: cleaned.dropped };
}

function cleanDm(raw: unknown): { dm: DmStatus; dropped: number } {
  if (!isRec(raw) || !isRec(raw.capability)) {
    throw new Error("DM automation status could not be loaded — try again in a moment.");
  }
  const keywords = cleanRows(raw.keywords, (row) => {
    const id = idNum(row.id);
    const keyword = str(row.keyword, "", 50);
    if (id === null || !keyword) return null;
    return {
      id, keyword, reply_text: str(row.reply_text, "", 2000),
      dm_text: str(row.dm_text, "", 2000), active: bool(row.active),
    };
  }, (k) => k.id);
  const attempts = cleanRows(raw.attempts, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    return {
      id, keyword: str(row.keyword, "", 50), status: str(row.status, "unknown", 50),
      detail: str(row.detail, "", 1000), created_at: str(row.created_at, "", 100),
    };
  }, (a) => a.id);
  return {
    dropped: keywords.dropped + attempts.dropped,
    dm: {
      enabled: bool(raw.enabled),
      capability: {
        capable: bool(raw.capability.capable),
        permission: typeof raw.capability.permission === "string"
          ? raw.capability.permission.slice(0, 100) : null,
        reason: str(raw.capability.reason, "Capability could not be verified.", 500),
      },
      keywords: keywords.rows, attempts: attempts.rows,
    },
  };
}

function cleanCompetitor(row: Rec): Competitor | null {
  const id = idNum(row.id);
  if (id === null) return null;
  const latest = isRec(row.latest) ? {
    status: str(row.latest.status, "", 50),
    fan_count: numOrNull(row.latest.fan_count),
    followers_count: numOrNull(row.latest.followers_count),
    talking_about_count: numOrNull(row.latest.talking_about_count),
    engagement: isRec(row.latest.engagement)
      ? Object.fromEntries(Object.entries(row.latest.engagement).map(([k, v]) =>
          [k, typeof v === "string" ? v.slice(0, 50) : numOrNull(v)]))
      : {},
  } : null;
  const history = cleanRows(row.history, (h) => ({
    captured_at: str(h.captured_at, "", 100),
    followers_count: numOrNull(h.followers_count),
    fan_count: numOrNull(h.fan_count),
  }), (_h, i) => i);
  const growth = isRec(row.growth) ? {
    snapshots: Math.max(0, Math.floor(num(row.growth.snapshots))),
    measured: bool(row.growth.measured),
    followers_delta: numOrNull(row.growth.followers_delta),
    followers_delta_pct: numOrNull(row.growth.followers_delta_pct),
    span_days: numOrNull(row.growth.span_days),
    followers_per_day: numOrNull(row.growth.followers_per_day),
    stale: bool(row.growth.stale),
    latest_captured_at: typeof row.growth.latest_captured_at === "string"
      ? row.growth.latest_captured_at.slice(0, 100) : null,
  } : undefined;
  return {
    id,
    label: str(row.label, "", 200) || str(row.platform_page_id, "Competitor", 100),
    platform_page_id: str(row.platform_page_id, "", 100),
    last_status: str(row.last_status, "unknown", 50),
    last_status_detail: str(row.last_status_detail, "", 1000),
    last_checked_at: typeof row.last_checked_at === "string"
      ? row.last_checked_at.slice(0, 100) : null,
    latest, history: history.rows, growth,
  };
}

function cleanCompetitors(raw: unknown): { data: Competitors; dropped: number } {
  if (!isRec(raw) || !Array.isArray(raw.competitors)) {
    throw new Error("Competitor tracking could not be loaded — try again in a moment.");
  }
  const competitors = cleanRows(raw.competitors, cleanCompetitor, (c) => c.id);
  const ownPages = cleanRows(raw.own_pages, (row) => {
    const pageId = idNum(row.page_id);
    if (pageId === null) return null;
    return {
      page_id: pageId, label: str(row.label, "Page", 200),
      fan_count: numOrNull(row.fan_count),
      followers_count: numOrNull(row.followers_count),
    };
  }, (p) => p.page_id);
  return {
    dropped: competitors.dropped + ownPages.dropped,
    data: { competitors: competitors.rows, own_pages: ownPages.rows },
  };
}

export function GrowthClient() {
  const [team, setTeam] = useState<Team | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [agentId, setAgentId] = useState<number | null>(null);
  const [dm, setDm] = useState<DmStatus | null>(null);
  const [competitors, setCompetitors] = useState<Competitors | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [dropped, setDropped] = useState(0);
  const [competitorError, setCompetitorError] = useState("");
  const [dmError, setDmError] = useState("");
  const [inviteRole, setInviteRole] = useState("editor");
  const [inviteLink, setInviteLink] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [memberQuery, setMemberQuery] = useState("");
  const [copied, setCopied] = useState("");
  const { ask, confirmElement } = useConfirm();
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();

  const load = useCallback(async () => {
    // Team is the core of this page; agents/competitors are sections
    // — one bad section answer must not blank the team (or vice versa).
    const [teamRaw, agentsRaw, competitorsRaw] = await Promise.allSettled([
      apiGetJson<unknown>("/team"),
      apiGetJson<unknown>("/agents?user_id=1&summary=true"),
      apiGetJson<unknown>("/competitors"),
    ]);
    let droppedTotal = 0;
    if (agentsRaw.status === "fulfilled") {
      const cleaned = cleanAgents(agentsRaw.value);
      droppedTotal += cleaned.dropped;
      setAgents(cleaned.agents);
      setAgentId((cur) => cur ?? (cleaned.agents[0]?.id ?? null));
    } else {
      setAgents([]);
    }
    if (competitorsRaw.status === "fulfilled") {
      try {
        const cleaned = cleanCompetitors(competitorsRaw.value);
        droppedTotal += cleaned.dropped;
        setCompetitors(cleaned.data);
        setCompetitorError("");
      } catch (e) {
        setCompetitors(null);
        setCompetitorError(e instanceof Error ? e.message : "Competitor tracking could not be loaded.");
      }
    } else {
      setCompetitors(null);
      setCompetitorError(competitorsRaw.reason instanceof Error
        ? competitorsRaw.reason.message : "Competitor tracking could not be loaded.");
    }
    if (teamRaw.status === "fulfilled") {
      try {
        const cleaned = cleanTeam(teamRaw.value);
        droppedTotal += cleaned.dropped;
        setTeam(cleaned.team);
        setError("");
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not load Growth.");
      }
    } else {
      setError(teamRaw.reason instanceof Error
        ? teamRaw.reason.message : "Could not load Growth.");
    }
    setDropped(droppedTotal);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  // Invite acceptance: /team?invite=... or /growth?invite=...
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("invite");
    if (!token) return;
    apiPostJson<unknown>("/team/invites/accept", { token })
      .then((raw) => {
        const ownerId = isRec(raw) ? idNum(raw.workspace_owner_id) : null;
        const role = isRec(raw) ? str(raw.role, "", 50) : "";
        if (ownerId === null || !role) {
          // Never store a malformed workspace id or reload into a
          // phantom workspace.
          setError("The invite answer could not be read — check Team below to see whether you joined, then reload.");
          return;
        }
        setWorkspaceOwnerId(ownerId);
        setNotice(`You joined that workspace as ${role}. Reloading…`);
        window.history.replaceState(null, "", window.location.pathname);
        window.setTimeout(() => window.location.reload(), 800);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Invite could not be accepted."));
  }, []);

  const loadDm = useCallback(async (id: number) => {
    try {
      const cleaned = cleanDm(await apiGetJson<unknown>(`/dm-automation/agents/${id}`));
      setDm(cleaned.dm);
      setDmError("");
      if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
    } catch (e) {
      setDm(null);
      setDmError(e instanceof Error ? e.message : "DM automation status could not be loaded.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (!agentId) { setDm(null); setDmError(""); return; }
      void loadDm(agentId);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [agentId, loadDm]);

  async function act(fn: () => Promise<unknown>, ok: string) {
    setError(""); setNotice("");
    try { await fn(); setNotice(ok); await load();
      if (agentId) await loadDm(agentId);
    } catch (e) { setError(e instanceof Error ? e.message : "That did not work."); }
  }

  const canManageTeam = Boolean(team?.your_permissions.manage_team);
  const readOnly = team?.your_role === "viewer";

  return (
    <div className="space-y-7">
      {confirmElement}
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
      {error ? <ErrorRetry message={error} onRetry={() => { setError(""); void load(); }} retryLabel="Reload" /> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="status" className="panel text-sm text-warning">{droppedNote(dropped, "record")}</p> : null}
      {readOnly ? <p className="panel text-sm text-warning">You are a viewer in this workspace — everything here is read-only for you.</p> : null}

      <section className="panel space-y-4">
        <h2 className="font-semibold">Team &amp; workspace</h2>
        {team ? (
          <>
            <p className="text-sm text-muted">
              Workspace of {team.workspace_owner_email || team.workspace_owner_id} — your role:{" "}
              <strong>{team.your_role}</strong>. {roleDescription(team.your_role)}
            </p>
            <SearchableSelect label="Act in workspace"
              value={String(workspaceOwnerId() ?? "")}
              options={team.workspaces.map((w) => ({
                value: w.role === "owner" ? "" : String(w.owner_id),
                label: `${w.owner_email || w.owner_id} (${w.role})`,
              }))}
              onChange={(v) => { setWorkspaceOwnerId(v ? Number(v) : null); window.location.reload(); }} />
            {team.members.length > 3 ? (
              <label className="block text-sm">Search members
                <input type="search" className="field mt-1 min-h-11" value={memberQuery} onChange={(e) => setMemberQuery(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Escape") setMemberQuery(""); }}
                  placeholder="Email or role… (Esc clears)" />
              </label>
            ) : null}
            {team.members.length ? (
              <ul className="space-y-2">
                {team.members.filter((m) => !memberQuery.trim() || `${m.email ?? ""} ${m.role}`.toLowerCase().includes(memberQuery.trim().toLowerCase())).map((m) => (
                  <li key={m.member_id} className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="min-w-0 break-all">{m.email || m.member_id}</span>
                    <select aria-label={`Role for ${m.email || m.member_id}`} className="field min-h-11 w-auto" value={m.role} disabled={!canManageTeam}
                      onChange={(e) => { const next = e.target.value; e.target.value = m.role; ask({
                        title: `Change ${m.email || m.member_id} to ${next}?`,
                        body: roleDescription(next),
                        confirmLabel: `Make ${next}`,
                        onConfirm: () => void act(() => apiPatchJson(`/team/members/${m.member_id}`, { role: next }), "Role updated."),
                      }); }}>
                      {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                    {canManageTeam ? (
                      <button type="button" className="action" aria-label={`Remove ${m.email || m.member_id} from the team`} onClick={() => ask({
                        title: `Remove ${m.email || m.member_id} from the team?`,
                        body: "They lose access to this workspace immediately.",
                        confirmLabel: "Remove member", danger: true,
                        onConfirm: () => void act(() => apiDeleteJson(`/team/members/${m.member_id}`), "Member removed."),
                      })}>Remove</button>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted">No team members yet — it is just you. Invite someone below to share this workspace.</p>}
            {canManageTeam ? (
              <div className="space-y-2">
                <div className="flex flex-wrap items-end gap-2">
                  <label className="text-sm">Invite as
                    <select className="field mt-1 min-h-11" value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
                      {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                  </label>
                  <label className="min-w-0 flex-1 basis-56 text-sm">Only for this email (optional)
                    <input type="email" className="field mt-1 min-h-11" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} placeholder="teammate@example.com" autoComplete="off" />
                  </label>
                  <button type="button" className="action action-primary" onClick={() => void act(async () => {
                    const raw: unknown = await apiPostJson("/team/invites", { role: inviteRole, ...(inviteEmail.trim() ? { invited_email: inviteEmail.trim() } : {}) });
                    const path = isRec(raw) && typeof raw.invite_path === "string"
                      ? raw.invite_path : "";
                    if (!path.startsWith("/") || path.startsWith("//")) {
                      throw new Error("The invite may have been created, but its link could not be read. Check pending invites below — revoke it and create a new one to get a link you can share.");
                    }
                    setInviteLink(window.location.origin + path);
                  }, "Invite link created — share it yourself; no email was sent.")}>Create invite link</button>
                </div>
                <p className="text-sm text-muted" role="status">
                  {roleDescription(inviteRole)}{" "}
                  {inviteEmail.trim()
                    ? `Only someone signed in as ${inviteEmail.trim()} can accept this invite.`
                    : "Without an email, anyone signed in who opens the link joins — add an email to lock it to one person."}
                </p>
              </div>
            ) : null}
            {inviteLink ? (
              <div className="space-y-2 text-sm">
                <p className="break-all">Invite link (single use, expires in 7 days):<br />
                  <span className="font-mono text-xs">{inviteLink}</span></p>
                <button type="button" className="action" onClick={() => void copyText(inviteLink).then((ok) => setCopied(ok ? "Invite link copied — send it to your teammate yourself; no email was sent." : "Copy failed — select the link and copy it manually."))}>Copy invite link</button>
                {copied ? <p className="text-muted" role="status">{copied}</p> : null}
              </div>
            ) : null}
            {team.pending_invites.length ? (
              <ul className="space-y-1 text-sm text-muted">
                {team.pending_invites.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center gap-2">
                    <span>Pending {i.role} invite{i.invited_email ? ` for ${i.invited_email}` : " (anyone with the link)"} · {inviteExpiryLabel(i.expires_at, i.expired)}</span>
                    {canManageTeam ? <button type="button" className="action" onClick={() => ask({
                      title: "Revoke this invite?",
                      body: "The invite link stops working immediately.",
                      confirmLabel: "Revoke invite", danger: true,
                      onConfirm: () => void act(() => apiDeleteJson(`/team/invites/${i.id}`), "Invite revoked."),
                    })}>Revoke</button> : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </>
        ) : <p className="text-sm text-muted">Loading team…</p>}
      </section>

      <GrowthDmSection agents={agents} agentId={agentId} setAgentId={setAgentId}
        dm={dm} dmError={dmError} readOnly={readOnly} act={act} loadDm={loadDm} />

      <GrowthCompetitorSection competitors={competitors} setCompetitors={setCompetitors}
        competitorError={competitorError} readOnly={readOnly} act={act} load={load}
        undoable={undoable} setError={setError} />
    </div>
  );
}
