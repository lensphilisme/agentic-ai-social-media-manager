"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { SearchableSelect } from "@/components/FormKit";
import { ToastStack, useToasts } from "@/components/FormKitToast";
import { extractTags, firstUrl, parseIdeaImport } from "@/lib/idea-ux";
import {
  cleanRows, droppedNote, idNum, isRec, num, numOrNull, str,
} from "@/lib/api-shape";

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

/**
 * Wave 70: ideas payload sanitised at the fetch boundary
 * (api-shape contract). Whole payload wrong shape = honest error;
 * bad idea/tag/niche rows drop + count; source_url only ever an
 * http(s) link (a javascript: URL must never render as an anchor).
 */
function cleanIdea(row: Record<string, unknown>): Idea | null {
  const id = idNum(row.id);
  const title = str(row.title, "", 300);
  const body = str(row.body, "", 10000);
  const transcript = str(row.transcript, "", 20000);
  if (id === null || (!title && !body && !transcript)) return null;
  const sourceUrl = typeof row.source_url === "string"
    && /^https?:\/\//i.test(row.source_url)
    ? row.source_url.slice(0, 2048) : null;
  return {
    id, agent_id: idNum(row.agent_id),
    title: title || (body || transcript).slice(0, 120),
    body, transcript,
    source_type: str(row.source_type, "text", 50),
    source_url: sourceUrl,
    tags: Array.isArray(row.tags)
      ? [...new Set(row.tags.filter((t): t is string =>
          typeof t === "string" && Boolean(t.trim()))
          .slice(0, 30).map((t) => t.slice(0, 100)))]
      : [],
    niche: str(row.niche, "", 128),
    status: str(row.status, "active", 50),
    converted_kind: typeof row.converted_kind === "string" && row.converted_kind
      ? row.converted_kind.slice(0, 50) : null,
    converted_id: idNum(row.converted_id),
    created_at: typeof row.created_at === "string" && row.created_at
      ? row.created_at.slice(0, 100) : null,
  };
}

const cleanStringList = (raw: unknown): { rows: string[]; dropped: number } => {
  if (!Array.isArray(raw)) return { rows: [], dropped: raw == null ? 0 : 1 };
  const rows = [...new Set(raw.filter((x): x is string =>
    typeof x === "string" && Boolean(x.trim()))
    .slice(0, 200).map((x) => x.slice(0, 128)))];
  return { rows, dropped: raw.length - rows.length };
};

const countOf = (raw: unknown, key: string): number | null => {
  if (!isRec(raw)) return null;
  const n = numOrNull(raw[key]);
  return n !== null && n >= 0 ? Math.floor(n) : null;
};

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
  const [dropped, setDropped] = useState(0);
  const [busy, setBusy] = useState("");
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();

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
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [selected, setSelected] = useState<Record<number, boolean>>({});
  const [importText, setImportText] = useState("");
  const [sort, setSort] = useState<"newest" | "oldest" | "title">("newest");
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editBody, setEditBody] = useState("");
  const [editTags, setEditTags] = useState("");
  const [editNiche, setEditNiche] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ status, tag, niche: nicheFilter, q: query });
      const raw: unknown = await apiGetJson(`/ideas?${params}`);
      if (!isRec(raw) || !Array.isArray(raw.ideas)) {
        throw new Error("Your ideas could not be loaded — try again in a moment.");
      }
      const ideasClean = cleanRows(raw.ideas, cleanIdea, (i) => i.id);
      const tagsClean = cleanStringList(raw.tags);
      const nichesClean = cleanStringList(raw.niches);
      const countsClean: Record<string, number> = {};
      if (isRec(raw.counts)) {
        for (const [k, v] of Object.entries(raw.counts)) {
          countsClean[k] = Math.max(0, Math.floor(num(v)));
        }
      }
      setIdeas(ideasClean.rows);
      setCounts(countsClean);
      setAllTags(tagsClean.rows);
      setAllNiches(nichesClean.rows);
      setDropped(ideasClean.dropped + tagsClean.dropped + nichesClean.dropped);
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
    apiGetJson<unknown>("/agents?user_id=1&summary=true")
      .then((raw) => {
        if (cancelled) return;
        const cleaned = cleanRows<AgentRow>(raw, (row) => {
          const id = idNum(row.id);
          const name = str(row.name, "", 200);
          if (id === null || !name) return null;
          return { id, name, niche: str(row.niche, "", 128) || undefined };
        }, (a) => a.id);
        if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
        setAgents(cleaned.rows);
        setAgentId((prev) => prev || (cleaned.rows[0] ? String(cleaned.rows[0].id) : ""));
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
    const inline = extractTags(`${title} ${body}`);
    const raw: unknown = await apiPostJson("/ideas", {
      title: extractTags(title).text, body: extractTags(body).text, source_type: sourceType,
      source_url: url.trim() || null,
      transcript: sourceType === "voice_note" ? transcript.trim() : "",
      tags: [...new Set([...tags.split(",").map((t) => t.trim().toLowerCase()).filter(Boolean), ...inline.tags])],
      niche: niche.trim(),
      agent_id: agentId ? Number(agentId) : null,
    });
    const idea = isRec(raw) && isRec(raw.idea) ? cleanIdea(raw.idea) : null;
    if (!idea) {
      // Keep the typed idea in the form: the save is unconfirmed.
      throw new Error("That idea may have been saved, but the result could not be read. Check the board below before saving it again — your text is still in the form.");
    }
    const duplicateOf = isRec(raw) ? idNum(raw.duplicate_of) : null;
    setTitle(""); setBody(""); setUrl(""); setTranscript(""); setTags("");
    setStatus("active");
    return duplicateOf
      ? `Saved “${idea.title}” — note: a similar active idea already exists (#${duplicateOf}).`
      : `Saved “${idea.title}” to your ideas board.`;
  });

  const convert = (idea: Idea, kind: string, label: string) =>
    run(`convert-${idea.id}-${kind}`, async () => {
      const target = idea.agent_id ? String(idea.agent_id) : agentId;
      if (!target) throw new Error("Create an agent first, then convert ideas for it.");
      const raw: unknown = await apiPostJson(
        `/ideas/${idea.id}/convert`, { kind, agent_id: Number(target) });
      const note = isRec(raw) ? str(raw.note, "", 500) : "";
      const href = isRec(raw) && typeof raw.href === "string"
        && raw.href.startsWith("/") && !raw.href.startsWith("//")
        ? raw.href.slice(0, 500) : "";
      return note || (href
        ? `Converted to ${label}. Open ${href} to review it.`
        : `Converted to ${label}.`);
    });

  const setIdeaStatus = (idea: Idea, next: string) =>
    run(`status-${idea.id}`, async () => {
      await apiPatchJson(`/ideas/${idea.id}`, { status: next });
      return next === "archived" ? `Archived “${idea.title}”.` : `Restored “${idea.title}”.`;
    });

  const remove = (idea: Idea) => {
    // Wave 17: optimistic remove + toast Undo; DELETE commits on expiry.
    const index = ideas.findIndex((row) => row.id === idea.id);
    const restore = () => setIdeas((cur) => {
      if (cur.some((row) => row.id === idea.id)) return cur;
      const next = [...cur];
      next.splice(Math.min(index, next.length), 0, idea);
      return next;
    });
    setIdeas((cur) => cur.filter((row) => row.id !== idea.id));
    undoable(
      `Deleted “${idea.title}”.`,
      () => {
        void apiDeleteJson(`/ideas/${idea.id}`)
          .then(() => setIdeas((cur) => cur.filter((row) => row.id !== idea.id)))
          .catch((e) => {
            restore();
            setError(e instanceof Error ? e.message : "Could not delete that idea.");
          });
      },
      restore,
    );
  };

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

  const importPreview = parseIdeaImport(importText);
  const selectedIds = Object.entries(selected).filter(([, v]) => v).map(([k]) => Number(k));
  const visibleIdeas = [...ideas].sort((a, b) =>
    sort === "title" ? a.title.localeCompare(b.title)
    : sort === "oldest" ? String(a.created_at || "").localeCompare(String(b.created_at || ""))
    : String(b.created_at || "").localeCompare(String(a.created_at || "")));
  const captureUrl = firstUrl(`${title} ${body}`);
  const captureTags = extractTags(`${title} ${body}`).tags;
  const duplicateHint = ideas.find((idea) => idea.status === "active" && (
    (url.trim() && idea.source_url === url.trim()) ||
    (title.trim() && idea.title.toLowerCase() === extractTags(title).text.toLowerCase())));

  const bulkImport = () => run("bulk-import", async () => {
    const raw: unknown = await apiPostJson(
      "/ideas/bulk",
      { items: importPreview.items.slice(0, 50).map((item) => ({
          ...item, transcript: "", niche: niche.trim(),
          agent_id: agentId ? Number(agentId) : null })) });
    const created = countOf(raw, "created");
    if (created === null) {
      throw new Error("That import may have run, but its result could not be read. Check the board before importing again — your list is still in the box.");
    }
    const duplicates = countOf(raw, "duplicates") ?? 0;
    const errors = countOf(raw, "errors") ?? 0;
    setImportText("");
    setStatus("active");
    return `Imported ${created} idea(s)${duplicates ? `, ${duplicates} already on the board` : ""}${errors ? `, ${errors} could not be saved` : ""}.`;
  });

  const bulkAction = (action: "archive" | "restore" | "delete") =>
    run(`bulk-${action}`, async () => {
      const raw: unknown = await apiPostJson(
        "/ideas/bulk-action", { ids: selectedIds, action });
      const succeeded = countOf(raw, "succeeded");
      if (succeeded === null) {
        throw new Error("That action may have run, but its result could not be read. Reload the page to check the board before trying again.");
      }
      const failed = countOf(raw, "failed") ?? 0;
      setSelected({});
      setConfirmBulkDelete(false);
      return `${action === "delete" ? "Deleted" : action === "archive" ? "Archived" : "Restored"} ${succeeded} idea(s)${failed ? `, ${failed} not found` : ""}.`;
    });

  return (
    <div className="space-y-5">
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
      <TopBar title="Ideas" />
      <p className="max-w-3xl text-sm text-muted">
        Capture an idea the moment it hits — a note, a link, or a voice-note
        transcript — tag it, then turn it into a draft post, a carousel, or a
        topic for an agent. Saves from Inspiration and RSS land here too.
      </p>

      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="status" className="panel text-sm text-warning">{droppedNote(dropped, "record")}</p> : null}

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
              onChange={(e) => {
                const pasted = firstUrl(e.target.value);
                if (pasted && e.target.value.trim() === pasted) {
                  setSourceType("link");
                  setUrl(pasted);
                  setTitle("");
                } else setTitle(e.target.value);
              }}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && (title.trim() || body.trim() || url.trim())) {
                  e.preventDefault(); void capture();
                }
              }}
              placeholder="e.g. 3 mistakes killing your boiler efficiency #hvac" />
          </label>
          <div className="min-w-0 flex-1">
            <SearchableSelect label="Agent (for converting)" value={agentId}
              options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
              placeholder={agents.length ? "Type to search agents…" : "No agents yet"}
              onChange={setAgentId} />
          </div>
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
            disabled={busy === "capture" || !(title.trim() || body.trim() || transcript.trim() || url.trim())}
            title={title.trim() || body.trim() || transcript.trim() || url.trim() ? "Ctrl+Enter" : "Type a title, notes, transcript, or link first"}
            onClick={() => void capture()}>
            {busy === "capture" ? "Saving…" : "Save idea"}
          </button>
        </div>
        <p className="text-xs text-muted" role="status">
          {captureUrl && !url ? "Link spotted in your text — add it in the Link field to save it as the source. " : ""}
          {captureTags.length ? `#tags become tags: ${captureTags.map((t) => `#${t}`).join(" ")}. ` : ""}
          {duplicateHint ? `Heads up: “${duplicateHint.title}” is already active on the board. ` : ""}
          Ctrl+Enter in the title saves.
        </p>
        {agents.length === 0 ? (
          <p className="text-xs text-warning">
            No agents yet — ideas still save; <Link href="/agents/new" className="underline">create an agent</Link> to convert them.
          </p>
        ) : null}
      </section>

      <section className="panel space-y-3" aria-label="Import many ideas">
        <h2 className="font-semibold">Import many ideas</h2>
        <p className="text-xs text-muted">
          One per line: <span className="font-mono">Title #tag</span>,{" "}
          <span className="font-mono">Title | https://… | #tag</span>, a bare link,
          or a markdown link. Duplicates of active ideas are skipped, not copied.
        </p>
        <label className="block text-xs text-muted">
          Ideas to import
          <textarea className="field mt-1 min-h-11" rows={4} value={importText}
            onChange={(e) => setImportText(e.target.value)}
            placeholder={"Boiler myths #hvac\nWinter checklist | https://example.com/checklist | #winter\nhttps://example.com/viral-post"} />
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="action action-primary min-h-11"
            disabled={busy === "bulk-import" || importPreview.items.length === 0}
            onClick={() => void bulkImport()}>
            {busy === "bulk-import" ? "Importing…" : `Import ${Math.min(importPreview.items.length, 50) || ""} idea${importPreview.items.length === 1 ? "" : "s"}`.trim()}
          </button>
          <span className="text-xs text-muted" role="status">
            {importText.trim()
              ? `${importPreview.items.length} ready${importPreview.duplicates ? `, ${importPreview.duplicates} duplicate line(s) dropped` : ""}${importPreview.items.length > 50 ? " — first 50 import now, the rest stay for the next batch" : ""}.`
              : "Paste a list to preview it here."}
          </span>
        </div>
        {importPreview.items.length ? (
          <ul className="space-y-1 text-xs text-muted" aria-label="Import preview">
            {importPreview.items.slice(0, 5).map((item, i) => (
              <li key={`${item.title}-${i}`} className="break-words">
                {item.title}{item.source_url ? ` — ${item.source_url}` : ""}
                {item.tags.length ? ` (${item.tags.map((t) => `#${t}`).join(" ")})` : ""}
              </li>
            ))}
            {importPreview.items.length > 5 ? <li>…and {importPreview.items.length - 5} more</li> : null}
          </ul>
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
          <div className="min-w-0 flex-1">
            <SearchableSelect label="Tag" value={tag} allowEmptyLabel="All tags"
              options={allTags.map((t) => ({ value: t, label: t }))} onChange={setTag} />
          </div>
          <div className="min-w-0 flex-1">
            <SearchableSelect label="Niche" value={nicheFilter} allowEmptyLabel="All niches"
              options={allNiches.map((n) => ({ value: n, label: n }))} onChange={setNicheFilter} />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {(["active", "archived", "converted", "all"] as const).map((value) => (
            <button key={value} type="button" aria-pressed={status === value}
              onClick={() => setStatus(value)}
              className={`min-h-11 rounded-full border px-3 py-1 text-xs capitalize ${status === value ? "border-stroke-2 bg-surface-2 text-foreground" : "border-stroke bg-surface text-muted"}`}>
              {value}{counts[value] !== undefined ? ` (${counts[value]})` : ""}
            </button>
          ))}
          <label className="text-xs text-muted">
            Sort
            <select aria-label="Sort ideas" value={sort}
              onChange={(e) => setSort(e.target.value as typeof sort)}
              className="ml-1 min-h-11 rounded-lg border border-stroke bg-inset px-2 py-1 text-xs text-foreground">
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="title">Title</option>
            </select>
          </label>
          <button type="button" className="action min-h-11" disabled={!visibleIdeas.length}
            onClick={() => setSelected(Object.fromEntries(visibleIdeas.map((idea) => [idea.id, true])))}>
            Select shown ({visibleIdeas.length})
          </button>
          {selectedIds.length ? (
            <>
              <span className="text-xs text-muted" role="status">{selectedIds.length} selected</span>
              <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                onClick={() => void bulkAction("archive")}>Archive selected</button>
              <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                onClick={() => void bulkAction("restore")}>Restore selected</button>
              {confirmBulkDelete ? (
                <>
                  <button type="button" className="action min-h-11 text-danger" disabled={Boolean(busy)}
                    onClick={() => void bulkAction("delete")}>
                    Confirm delete {selectedIds.length}
                  </button>
                  <button type="button" className="action min-h-11"
                    onClick={() => setConfirmBulkDelete(false)}>Keep them</button>
                </>
              ) : (
                <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                  onClick={() => setConfirmBulkDelete(true)}>Delete selected</button>
              )}
              <button type="button" className="min-h-11 px-2 text-xs text-muted underline"
                onClick={() => { setSelected({}); setConfirmBulkDelete(false); }}>Clear</button>
            </>
          ) : null}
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
        {visibleIdeas.map((idea) => (
          <article key={idea.id} className="panel flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <label className="-my-2.5 flex min-h-11 min-w-11 shrink-0 cursor-pointer items-center justify-center">
                <input type="checkbox" aria-label={`Select idea: ${idea.title}`}
                  checked={Boolean(selected[idea.id])}
                  onChange={() => setSelected((cur) => ({ ...cur, [idea.id]: !cur[idea.id] }))} />
              </label>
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
                    {idea.source_url} <span className="sr-only">(opens in a new tab)</span>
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
                    onClick={() => remove(idea)}>Delete</button>
                </div>
              </>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
