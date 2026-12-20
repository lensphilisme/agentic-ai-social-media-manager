"use client";
import { useCallback, useEffect, useState } from "react";
import {
  apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson,
  setWorkspaceOwnerId, workspaceOwnerId,
} from "@/lib/api";

type Team = {
  workspace_owner_id: number; workspace_owner_email: string | null;
  your_role: string; your_permissions: Record<string, boolean>;
  members: { member_id: number; email: string | null; role: string }[];
  pending_invites: { id: number; role: string; invited_email: string | null; expires_at: string; expired: boolean }[];
  workspaces: { owner_id: number; owner_email: string | null; role: string }[];
};
type Agent = { id: number; name: string; dm_automation_enabled?: boolean };
type DmStatus = {
  enabled: boolean;
  capability: { capable: boolean; permission: string | null; reason: string };
  keywords: { id: number; keyword: string; reply_text: string; dm_text: string; active: boolean }[];
  attempts: { id: number; keyword: string; status: string; detail: string; created_at: string }[];
};
type Competitor = {
  id: number; label: string; platform_page_id: string; last_status: string;
  last_status_detail: string; last_checked_at: string | null;
  latest: null | { status: string; fan_count: number | null; followers_count: number | null;
    talking_about_count: number | null; engagement: Record<string, number | string | null> };
  history: { captured_at: string; followers_count: number | null; fan_count: number | null }[];
};
type Competitors = { competitors: Competitor[];
  own_pages: { page_id: number; label: string; fan_count: number | null; followers_count: number | null }[] };

const ROLES = ["admin", "editor", "viewer"];
const fmt = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString());

export function GrowthClient() {
  const [team, setTeam] = useState<Team | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [agentId, setAgentId] = useState<number | null>(null);
  const [dm, setDm] = useState<DmStatus | null>(null);
  const [competitors, setCompetitors] = useState<Competitors | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [inviteRole, setInviteRole] = useState("editor");
  const [inviteLink, setInviteLink] = useState("");
  const [keyword, setKeyword] = useState("");
  const [dmText, setDmText] = useState("");
  const [competitorId, setCompetitorId] = useState("");
  const [competitorLabel, setCompetitorLabel] = useState("");

  const load = useCallback(async () => {
    try {
      const [t, a, c] = await Promise.all([
        apiGetJson<Team>("/team"),
        apiGetJson<Agent[]>("/agents?user_id=1").catch(() => [] as Agent[]),
        apiGetJson<Competitors>("/competitors"),
      ]);
      setTeam(t); setAgents(a); setCompetitors(c);
      setAgentId((cur) => cur ?? (a[0]?.id ?? null));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load Growth.");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  // Invite acceptance: /team?invite=... or /growth?invite=...
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("invite");
    if (!token) return;
    apiPostJson<{ workspace_owner_id: number; role: string }>("/team/invites/accept", { token })
      .then((r) => {
        setWorkspaceOwnerId(r.workspace_owner_id);
        setNotice(`You joined that workspace as ${r.role}. Reloading…`);
        window.history.replaceState(null, "", window.location.pathname);
        window.setTimeout(() => window.location.reload(), 800);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Invite could not be accepted."));
  }, []);

  useEffect(() => {
    if (!agentId) { setDm(null); return; }
    apiGetJson<DmStatus>(`/dm-automation/agents/${agentId}`).then(setDm).catch(() => setDm(null));
  }, [agentId]);

  async function act(fn: () => Promise<unknown>, ok: string) {
    setError(""); setNotice("");
    try { await fn(); setNotice(ok); await load();
      if (agentId) setDm(await apiGetJson<DmStatus>(`/dm-automation/agents/${agentId}`));
    } catch (e) { setError(e instanceof Error ? e.message : "That did not work."); }
  }

  const canManageTeam = Boolean(team?.your_permissions.manage_team);
  const readOnly = team?.your_role === "viewer";

  return (
    <div className="space-y-7">
      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}
      {readOnly ? <p className="panel text-sm text-warning">You are a viewer in this workspace — everything here is read-only for you.</p> : null}

      <section className="panel space-y-4">
        <h2 className="font-semibold">Team &amp; workspace</h2>
        {team ? (
          <>
            <p className="text-sm text-muted">
              Workspace of {team.workspace_owner_email || team.workspace_owner_id} — your role:{" "}
              <strong>{team.your_role}</strong>. Viewers are read-only; editors can create and edit
              content and agents; admins can also connect Pages and manage the team; only the owner
              can change account settings.
            </p>
            <label className="block text-sm">
              Act in workspace
              <select className="field mt-1 min-h-11" value={workspaceOwnerId() ?? ""}
                onChange={(e) => { setWorkspaceOwnerId(e.target.value ? Number(e.target.value) : null); window.location.reload(); }}>
                {team.workspaces.map((w) => (
                  <option key={w.owner_id} value={w.role === "owner" ? "" : w.owner_id}>
                    {w.owner_email || w.owner_id} ({w.role})
                  </option>
                ))}
              </select>
            </label>
            {team.members.length ? (
              <ul className="space-y-2">
                {team.members.map((m) => (
                  <li key={m.member_id} className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="min-w-0 break-all">{m.email || m.member_id}</span>
                    <select aria-label={`Role for ${m.email || m.member_id}`} className="field min-h-11 w-auto" value={m.role} disabled={!canManageTeam}
                      onChange={(e) => void act(() => apiPatchJson(`/team/members/${m.member_id}`, { role: e.target.value }), "Role updated.")}>
                      {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                    {canManageTeam ? (
                      <button type="button" className="action" aria-label={`Remove ${m.email || m.member_id} from the team`} onClick={() => void act(() => apiDeleteJson(`/team/members/${m.member_id}`), "Member removed.")}>Remove</button>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted">No team members yet — it is just you. Invite someone below to share this workspace.</p>}
            {canManageTeam ? (
              <div className="flex flex-wrap items-end gap-2">
                <label className="text-sm">Invite as
                  <select className="field mt-1 min-h-11" value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
                    {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                </label>
                <button type="button" className="action action-primary" onClick={() => void act(async () => {
                  const r = await apiPostJson<{ invite_path: string }>("/team/invites", { role: inviteRole });
                  setInviteLink(window.location.origin + r.invite_path);
                }, "Invite link created — share it yourself; no email was sent.")}>Create invite link</button>
              </div>
            ) : null}
            {inviteLink ? (
              <p className="break-all text-sm">Invite link (single use, 7 days — anyone signed in who opens it joins with that role):<br />
                <span className="font-mono text-xs">{inviteLink}</span></p>
            ) : null}
            {team.pending_invites.length ? (
              <ul className="space-y-1 text-sm text-muted">
                {team.pending_invites.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center gap-2">
                    <span>Pending {i.role} invite{i.expired ? " (expired)" : ""}</span>
                    {canManageTeam ? <button type="button" className="action" onClick={() => void act(() => apiDeleteJson(`/team/invites/${i.id}`), "Invite revoked.")}>Revoke</button> : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </>
        ) : <p className="text-sm text-muted">Loading team…</p>}
      </section>

      <section className="panel space-y-4">
        <h2 className="font-semibold">Comment-to-DM automation</h2>
        <p className="text-sm text-muted">
          When someone comments your keyword, the agent DMs them your text — only through Meta&apos;s
          official messaging API, only when the Page token verifiably carries a messaging permission,
          and only after the self-judge passes. It is OFF by default per agent. Blocked attempts are
          logged below, never faked.
        </p>
        <label className="block text-sm">Agent
          <select className="field mt-1 min-h-11" value={agentId ?? ""} onChange={(e) => setAgentId(Number(e.target.value) || null)}>
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </label>
        {dm ? (
          <>
            <p className={`text-sm ${dm.capability.capable ? "text-success" : "text-warning"}`}>
              {dm.capability.capable ? "Ready: " : "Not sendable yet: "}{dm.capability.reason}
            </p>
            <label className="flex min-h-11 items-center gap-3 text-sm">
              <input type="checkbox" checked={dm.enabled} disabled={readOnly}
                onChange={(e) => void act(() => apiPatchJson(`/dm-automation/agents/${agentId}`, { enabled: e.target.checked }),
                  e.target.checked ? "DM automation ON (still permission-gated)." : "DM automation OFF.")} />
              Enable DM automation for this agent
            </label>
            {dm.keywords.length ? (
              <ul className="space-y-1 text-sm">
                {dm.keywords.map((k) => <li key={k.id}><strong>{k.keyword}</strong> → {k.dm_text || "(no DM text)"} {k.active ? "" : "(inactive)"}</li>)}
              </ul>
            ) : <p className="text-sm text-muted">No keyword yet. Add one below, e.g. GUIDE.</p>}
            <div className="grid gap-2 sm:grid-cols-3">
              <label className="text-sm">Keyword
                <input className="field mt-1" value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="GUIDE" /></label>
              <label className="text-sm sm:col-span-2">DM text (one link allowed)
                <input className="field mt-1" value={dmText} onChange={(e) => setDmText(e.target.value)} placeholder="Here is your guide: https://…" /></label>
            </div>
            <button type="button" className="action action-primary" disabled={readOnly || !agentId}
              onClick={() => void act(() => apiPostJson("/manual/keywords",
                { agent_id: agentId, keyword, dm_text: dmText, reply_text: "Sent! Check your DMs." }),
                "Keyword saved.")}>Save keyword</button>
            {dm.attempts.length ? (
              <ul className="space-y-1 text-sm text-muted">
                {dm.attempts.map((a) => <li key={a.id}>{a.keyword}: <strong>{a.status}</strong> — {a.detail}</li>)}
              </ul>
            ) : null}
          </>
        ) : <p className="text-sm text-muted">{agents.length ? "Loading DM status…" : "Create an agent first."}</p>}
      </section>

      <section className="panel space-y-4">
        <h2 className="font-semibold">Competitor tracking</h2>
        <p className="text-sm text-muted">
          Public metrics from Meta&apos;s official API, refreshed about daily. Reading Pages you do not
          manage needs Meta&apos;s “Page Public Content Access” approval — until then a competitor shows
          as blocked with the exact reason instead of invented numbers.
        </p>
        {competitors?.own_pages.length ? (
          <p className="text-sm">Your Pages: {competitors.own_pages.map((p) =>
            `${p.label} — ${fmt(p.followers_count ?? p.fan_count)} followers`).join(" · ")}</p>
        ) : null}
        {competitors?.competitors.length ? (
          <ul className="space-y-3">
            {competitors.competitors.map((c) => (
              <li key={c.id} className="rounded-xl border border-stroke p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong className="break-all">{c.label}</strong>
                  <span className="status-pill">{c.last_status.replaceAll("_", " ")}</span>
                </div>
                {c.latest?.status === "ok" ? (
                  <p className="mt-1 text-muted">
                    {fmt(c.latest.followers_count ?? c.latest.fan_count)} followers ·{" "}
                    {fmt(c.latest.talking_about_count)} talking about · avg reactions{" "}
                    {String(c.latest.engagement.avg_reactions ?? "—")} · avg comments{" "}
                    {String(c.latest.engagement.avg_comments ?? "—")}
                    {c.history.length > 1 ? ` · ${c.history.length} snapshots` : ""}
                  </p>
                ) : <p className="mt-1 text-warning">{c.last_status_detail || "Not checked yet."}</p>}
                <div className="mt-2 flex gap-2">
                  <button type="button" className="action" disabled={readOnly}
                    onClick={() => void act(() => apiPostJson(`/competitors/${c.id}/refresh`, {}), "Competitor refreshed.")}>Refresh now</button>
                  <button type="button" className="action" disabled={readOnly}
                    onClick={() => void act(() => apiDeleteJson(`/competitors/${c.id}`), "Competitor removed.")}>Remove</button>
                </div>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted">No competitors tracked yet. Add a Facebook Page below to watch how its posts perform.</p>}
        <div className="grid gap-2 sm:grid-cols-3">
          <label className="text-sm">Competitor Facebook Page ID (numeric)
            <input className="field mt-1" inputMode="numeric" value={competitorId}
              onChange={(e) => setCompetitorId(e.target.value.replace(/\D/g, ""))} placeholder="1234567890" /></label>
          <label className="text-sm">Label (optional)
            <input className="field mt-1" value={competitorLabel} onChange={(e) => setCompetitorLabel(e.target.value)} /></label>
          <div className="flex items-end">
            <button type="button" className="action action-primary" disabled={readOnly || !competitorId}
              onClick={() => void act(() => apiPostJson("/competitors",
                { platform_page_id: competitorId, label: competitorLabel }), "Competitor added and checked.")}>
              Track competitor</button>
          </div>
        </div>
      </section>
    </div>
  );
}
