"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";

type Idea = {
  id: number;
  agent_id: number | null;
  title: string;
  body: string;
  source_type: string;
  source_url: string | null;
  transcript: string;
  tags: string[];
  niche: string;
  status: string;
  converted_kind: string | null;
  converted_id: number | null;
  created_at: string | null;
};
type AgentRow = { id: number; name: string; niche?: string };

const SOURCE_LABELS: Record<string, string> = {
  text: "Text note",
  link: "Link",
  voice_note: "Voice-note transcript",
  rss: "RSS",
  viral: "Viral bank",
};

/**
 * Wave 4 content ideas board: capture text/link/voice-note-transcript
 * ideas (RSS + viral-bank saves land here too), tag/niche them, convert
 * to a draft post, carousel draft or topic, and archive.
 */
export default function IdeasPage() {
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [allTags, setAllTags] = useState<string[]>([]);
  const [allNiches, setAllNiches] = useState<string[]>([]);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [status, setStatus] = useState("active");
  const [tag, setTag] = useState("");
  const [nicheFilter, setNicheFilter] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  // Capture form
  const [sourceType, setSourceType] = useState("text");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [url, setUrl] = useState("");
  const [transcript, setTranscript] = useState("");
  const [tags, setTags] = useState("");
  const [niche, setNiche] = useState("");
  const [agentId, setAgentId] = useState("");

  // Inline edit
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editBody, setEditBody] = useState("");
  const [editTags, setEditTags] = useState("");
  const [editNiche, setEditNiche] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ status, tag, niche: nicheFilter, q: query });
      const data = await apiGetJson<{ ideas: Idea[]; tags: string[]; niches: string[] }>(
        `/ideas?${params}`);
      setIdeas(data.ideas || []);
      setAllTags(data.tags || []);
      setAllNiches(data.niches || []);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your ideas.");
    } finally {
      setLoading(false);
    }
  }, [status, tag, nicheFilter, query]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 250);
    return () => window.clearTimeout(timer);
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    apiGetJson<AgentRow[]>("/agents?user_id=1")
      .then((rows) => {
        if (cancelled) return;
        setAgents(rows || []);
        setAgentId((prev) => prev || (rows?.[0] ? String(rows[0].id) : ""));
      })
      .catch(() => { if (!cancelled) setAgents([]); });
    return () => { cancelled = true; };
  }, []);

  async function run(label: string, action: () => Promise<string>) {
    setBusy(label); setError(""); setNotice("");
    try {
      setNotice(await action());
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work. Try again.");
    } finally {
      setBusy("");
    }
  }

  const capture = () => run("capture", async () => {
    const data = await apiPostJson<{ idea: Idea }>("/ideas", {
      title: title.trim(), body: body.trim(), source_type: sourceType,
      source_url: url.trim() || null,
      transcript: sourceType === "voice_note" ? transcript.trim() : "",
      tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
      niche: niche.trim(),
      agent_id: agentId ? Number(agentId) : null,
    });
    setTitle(""); setBody(""); setUrl(""); setTranscript(""); setTags("");
    setStatus("active");
    return `Saved “${data.idea.title}” to your ideas board.`;
  });

  const convert = (idea: Idea, kind: string, label: string) =>
    run(`convert-${idea.id}-${kind}`, async () => {
      const target = idea.agent_id ? String(idea.agent_id) : agentId;
      if (!target) throw new Error("Create an agent first, then convert ideas for it.");
      const data = await apiPostJson<{ note?: string; href: string }>(
        `/ideas/${idea.id}/convert`, { kind, agent_id: Number(target) });
      return data.note || `Converted to ${label}. Open ${data.href} to review it.`;
    });

  const setIdeaStatus = (idea: Idea, next: string) =>
    run(`status-${idea.id}`, async () => {
      await apiPatchJson(`/ideas/${idea.id}`, { status: next });
      return next === "archived" ? `Archived “${idea.title}”.` : `Restored “${idea.title}”.`;
    });

  const remove = (idea: Idea) => run(`delete-${idea.id}`, async () => {
    await apiDeleteJson(`/ideas/${idea.id}`);
    return `Deleted “${idea.title}”.`;
  });

  const saveEdit = (idea: Idea) => run(`edit-${idea.id}`, async () => {
    await apiPatchJson(`/ideas/${idea.id}`, {
      title: editTitle.trim(), body: editBody.trim(),
      tags: editTags.split(",").map((t) => t.trim()).filter(Boolean),
      niche: editNiche.trim(),
    });
    setEditingId(null);
    return `Updated “${editTitle.trim()}”.`;
  });

  function startEdit(idea: Idea) {
    setEditingId(idea.id);
    setEditTitle(idea.title);
    setEditBody(idea.body || idea.transcript || "");
    setEditTags(idea.tags.join(", "));
    setEditNiche(idea.niche || "");
  }

  return (
    <div className="space-y-5">
      <TopBar title="Ideas" />
      <p className="max-w-3xl text-sm text-muted">
        Capture an idea the moment it hits — a note, a link, or a voice-note
        transcript — tag it, then turn it into a draft post, a carousel, or a
        topic for an agent. Saves from Inspiration and RSS land here too.
      </p>

      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}

      <section className="panel space-y-3" aria-label="Capture an idea">
        <h2 className="font-semibold">Capture an idea</h2>
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="min-w-0 flex-1 text-xs text-muted">
            Kind
            <select className="field mt-1 min-h-11" value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}>
              {Object.entries(SOURCE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="min-w-0 flex-[2] text-xs text-muted">
            Title
            <input className="field mt-1 min-h-11" value={title} maxLength={300}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. 3 mistakes killing your boiler efficiency" />
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Agent (for converting)
            <select className="field mt-1 min-h-11" value={agentId}
              onChange={(e) => setAgentId(e.target.value)}>
              {agents.length === 0 ? <option value="">No agents yet</option> : null}
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </label>
        </div>
        {sourceType === "voice_note" ? (
          <label className="block text-xs text-muted">
            Voice-note transcript (paste or type what you said — audio is not uploaded)
            <textarea className="field mt-1 min-h-11" rows={3} maxLength={20000}
              value={transcript} onChange={(e) => setTranscript(e.target.value)}
              placeholder="Transcript placeholder: “Idea — film the before/after…”" />
          </label>
        ) : (
          <label className="block text-xs text-muted">
            Notes
            <textarea className="field mt-1 min-h-11" rows={3} maxLength={10000}
              value={body} onChange={(e) => setBody(e.target.value)}
              placeholder="Hook, angle, key points — one point per line makes a good carousel." />
          </label>
        )}
        {(sourceType === "link" || sourceType === "rss" || sourceType === "viral") ? (
          <label className="block text-xs text-muted">
            Link
            <input className="field mt-1 min-h-11" value={url} inputMode="url"
              onChange={(e) => setUrl(e.target.value)} placeholder="https://…" />
          </label>
        ) : null}
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="min-w-0 flex-1 text-xs text-muted">
            Tags (comma-separated)
            <input className="field mt-1 min-h-11" value={tags}
              onChange={(e) => setTags(e.target.value)} placeholder="boiler, tips, winter" />
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Niche
            <input className="field mt-1 min-h-11" value={niche} maxLength={128}
              onChange={(e) => setNiche(e.target.value)} placeholder="e.g. HVAC" />
          </label>
          <button type="button" className="action action-primary min-h-11 self-end"
            disabled={busy === "capture"} onClick={() => void capture()}>
            {busy === "capture" ? "Saving…" : "Save idea"}
          </button>
        </div>
        {agents.length === 0 ? (
          <p className="text-xs text-warning">
            No agents yet — ideas still save; <Link href="/agents/new" className="underline">create an agent</Link> to convert them.
          </p>
        ) : null}
      </section>

      <section className="panel space-y-3" aria-label="Filter ideas">
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="min-w-0 flex-1 text-xs text-muted">
            Search
            <input className="field mt-1 min-h-11" value={query}
              onChange={(e) => setQuery(e.target.value)} placeholder="Title, notes, tag…" />
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Status
            <select className="field mt-1 min-h-11" value={status}
              onChange={(e) => setStatus(e.target.value)}>
              <option value="active">Active</option>
              <option value="archived">Archived</option>
              <option value="converted">Converted</option>
              <option value="all">All</option>
            </select>
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Tag
            <select className="field mt-1 min-h-11" value={tag}
              onChange={(e) => setTag(e.target.value)}>
              <option value="">All tags</option>
              {allTags.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
          <label className="min-w-0 flex-1 text-xs text-muted">
            Niche
            <select className="field mt-1 min-h-11" value={nicheFilter}
              onChange={(e) => setNicheFilter(e.target.value)}>
              <option value="">All niches</option>
              {allNiches.map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        </div>
        <p className="text-xs text-muted" role="status">
          {loading ? "Loading ideas…" : `${ideas.length} idea${ideas.length === 1 ? "" : "s"}`}
        </p>
      </section>

      {!loading && ideas.length === 0 ? (
        <div className="panel text-sm text-muted">
          Nothing here yet. Capture your first idea above, or save one from{" "}
          <Link href="/inspiration" className="underline">Inspiration</Link>.
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {ideas.map((idea) => (
          <article key={idea.id} className="panel flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <span className="status-pill">{SOURCE_LABELS[idea.source_type] || idea.source_type}</span>
              {idea.niche ? <span className="status-pill">{idea.niche}</span> : null}
              {idea.status !== "active" ? <span className="status-pill">{idea.status}</span> : null}
              {idea.tags.map((t) => <span key={t} className="status-pill">#{t}</span>)}
            </div>
            {editingId === idea.id ? (
              <div className="space-y-2">
                <label className="block text-xs text-muted">
                  Title
                  <input className="field mt-1 min-h-11" value={editTitle} maxLength={300}
                    onChange={(e) => setEditTitle(e.target.value)} />
                </label>
                <label className="block text-xs text-muted">
                  Notes
                  <textarea className="field mt-1 min-h-11" rows={3}
                    value={editBody} onChange={(e) => setEditBody(e.target.value)} />
                </label>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <label className="min-w-0 flex-1 text-xs text-muted">
                    Tags
                    <input className="field mt-1 min-h-11" value={editTags}
                      onChange={(e) => setEditTags(e.target.value)} />
                  </label>
                  <label className="min-w-0 flex-1 text-xs text-muted">
                    Niche
                    <input className="field mt-1 min-h-11" value={editNiche}
                      onChange={(e) => setEditNiche(e.target.value)} />
                  </label>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="action action-primary min-h-11"
                    disabled={Boolean(busy)} onClick={() => void saveEdit(idea)}>Save</button>
                  <button type="button" className="action min-h-11"
                    onClick={() => setEditingId(null)}>Cancel</button>
                </div>
              </div>
            ) : (
              <>
                <h2 className="break-words font-semibold leading-snug">{idea.title}</h2>
                {(idea.body || idea.transcript) ? (
                  <p className="whitespace-pre-line break-words text-sm text-muted">
                    {(idea.body || idea.transcript).slice(0, 400)}
                  </p>
                ) : null}
                {idea.source_url ? (
                  <a href={idea.source_url} target="_blank" rel="noopener noreferrer"
                    className="break-all text-xs text-muted underline">
                    {idea.source_url}
                  </a>
                ) : null}
                {idea.status === "converted" ? (
                  <p className="text-xs text-success">
                    Converted to {idea.converted_kind?.replace("_", " ")} —{" "}
                    <Link href={idea.converted_kind === "topic" ? "/topics" : "/studio"}
                      className="underline">open it</Link>
                  </p>
                ) : null}
                <div className="mt-auto flex flex-wrap gap-2 pt-2">
                  {idea.status === "active" ? (
                    <>
                      <button type="button" className="action action-primary min-h-11"
                        disabled={Boolean(busy)}
                        onClick={() => void convert(idea, "draft_post", "a draft post")}>
                        Draft post
                      </button>
                      <button type="button" className="action min-h-11"
                        disabled={Boolean(busy)}
                        onClick={() => void convert(idea, "carousel", "a carousel draft")}>
                        Carousel
                      </button>
                      <button type="button" className="action min-h-11"
                        disabled={Boolean(busy)}
                        onClick={() => void convert(idea, "topic", "a topic")}>
                        Topic
                      </button>
                    </>
                  ) : null}
                  <button type="button" className="action min-h-11" onClick={() => startEdit(idea)}>
                    Edit
                  </button>
                  {idea.status === "active" ? (
                    <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                      onClick={() => void setIdeaStatus(idea, "archived")}>Archive</button>
                  ) : idea.status === "archived" ? (
                    <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                      onClick={() => void setIdeaStatus(idea, "active")}>Restore</button>
                  ) : null}
                  <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                    onClick={() => void remove(idea)}>Delete</button>
                </div>
              </>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
