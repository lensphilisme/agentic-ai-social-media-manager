"use client";

import { useRef, useState, useSyncExternalStore } from "react";
import { apiPatchJson, apiPostJson, friendlyNetworkError } from "@/lib/api";
import { InstallAppButton } from "@/components/PwaManager";
import { previewBackup, type BackupPreview } from "@/lib/account-ux";
import { bool, isRec, num, numOrNull, str } from "@/lib/api-shape";

type ImportResult = {
  agents_created: number; agents_skipped: number;
  caption_presets_created: number; settings_applied: string[];
  media_restored?: number; media_skipped?: number;
  media_deduped?: number; media_omitted?: number;
  posts_created?: number; posts_skipped?: number; posts_deduped?: number;
  comments_created?: number; comments_skipped?: number;
  comments_deduped?: number; restore_posts?: boolean;
  errors: string[]; warnings: string[]; note: string;
};

type MediaEntry = {
  key?: string; size_bytes?: number; sha256?: string;
  data_b64?: string | null; omitted_reason?: string | null;
};
type ExportData = {
  agents?: unknown[]; pages?: unknown[]; posts?: unknown[];
  comments?: unknown[]; media?: MediaEntry[];
  posts_truncated?: boolean;
  manifest?: { media_omitted?: number; media_entries?: number };
  media_chunk?: { offset: number; next_offset: number | null; total_entries: number };
  [key: string]: unknown;
};

const MAX_IMPORT_BYTES = 5 * 1024 * 1024;
const MAX_PARTS = 100;

function formatBytes(bytes: number | undefined): string {
  if (typeof bytes !== "number" || !Number.isFinite(bytes)) return "unknown size";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`;
}

function cleanMediaEntry(raw: unknown): MediaEntry {
  if (!isRec(raw)) return {};
  return {
    key: typeof raw.key === "string" ? raw.key.slice(0, 500) : undefined,
    size_bytes: numOrNull(raw.size_bytes) ?? undefined,
    sha256: typeof raw.sha256 === "string" ? raw.sha256.slice(0, 100) : undefined,
    data_b64: typeof raw.data_b64 === "string" ? raw.data_b64 : null,
    omitted_reason: typeof raw.omitted_reason === "string"
      ? raw.omitted_reason.slice(0, 500) : null,
  };
}

function omittedMedia(data: ExportData): MediaEntry[] {
  // Wave 69: media may arrive as a non-array / null entries from a
  // drifted export or a hand-edited import file.
  const media = Array.isArray(data.media) ? data.media : [];
  return media.map(cleanMediaEntry)
    .filter((entry) => entry.omitted_reason || !entry.data_b64);
}

function saveJson(data: unknown, filename: string) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Export/backup + import (Account → Backup & app). The export contains
 * agents, pages (never access tokens), posts, and settings as one JSON
 * file. Import restores agents (always paused, re-linked to pages already
 * connected here) and settings, with per-agent validation results.
 *
 * Wave 10: post/comment restore is an explicit opt-in checkbox that
 * sends `restore_posts` (published = history, queued/scheduled become
 * unapproved drafts, nothing posts automatically), the result summary
 * shows restored/skipped/deduped/media-omitted counts, media left out
 * of a file (over the 3 MiB cap) is listed by name with how to get it,
 * and a library over the cap can be downloaded in parts
 * (`?media_offset=…`) and imported part by part in order.
 */
export function BackupPanel() {
  const [busy, setBusy] = useState<"export" | "parts" | "import" | "onboarding" | "">("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);
  const [duplicatePolicy, setDuplicatePolicy] = useState<"skip" | "create">("skip");
  const [restorePosts, setRestorePosts] = useState(false);
  const [omitted, setOmitted] = useState<MediaEntry[]>([]);
  const [omittedFrom, setOmittedFrom] = useState<"export" | "import" | "">("");
  const fileRef = useRef<HTMLInputElement>(null);
  // Wave 31: choosing a file only PREVIEWS it; nothing imports until
  // the explicit button. Previously picking a file imported at once.
  const [pending, setPending] = useState<{ name: string; data: ExportData; preview: BackupPreview } | null>(null);
  const [lastBackupOverride, setLastBackupOverride] = useState("");
  const storedBackup = useSyncExternalStore(
    () => () => {},
    () => { try { return localStorage.getItem("agentic:last-backup") ?? ""; } catch { return ""; } },
    () => "",
  );
  const lastBackup = lastBackupOverride || storedBackup;
  function rememberBackup() {
    const stamp = new Date().toISOString().slice(0, 10);
    try { localStorage.setItem("agentic:last-backup", stamp); } catch { /* ignore */ }
    setLastBackupOverride(stamp);
  }

  async function fetchExport(mediaOffset?: number): Promise<ExportData> {
    const query = mediaOffset === undefined ? "" : `?media_offset=${mediaOffset}`;
    const res = await fetch(`/api/backend/workspace/export${query}`, {
      credentials: "same-origin", cache: "no-store",
      signal: AbortSignal.timeout(60000),
    }).catch((cause: unknown) => { throw friendlyNetworkError(cause); });
    if (!res.ok) throw new Error("Export failed. Try again in a moment.");
    const data: unknown = await res.json().catch(() => null);
    // Wave 69: a wrong-shape export must not download as a "backup".
    if (!isRec(data)) {
      throw new Error("Export failed — the server sent an incomplete answer. Try again in a moment.");
    }
    return data as ExportData;
  }

  async function downloadExport() {
    setBusy("export");
    setError("");
    setNotice("");
    setOmitted([]);
    setOmittedFrom("");
    try {
      const data = await fetchExport();
      const stamp = new Date().toISOString().slice(0, 10);
      saveJson(data, `agentic-panel-backup-${stamp}.json`);
      rememberBackup();
      const left = omittedMedia(data);
      setOmitted(left);
      setOmittedFrom(left.length ? "export" : "");
      setNotice(
        `Backup downloaded: ${data.agents?.length ?? 0} agents, ${data.pages?.length ?? 0} pages, ` +
        `${data.posts?.length ?? 0} posts${data.posts_truncated ? " (post list truncated at the export limit)" : ""}, ` +
        `${(Array.isArray(data.media) ? data.media.length : 0) - left.length} media files included` +
        `${left.length ? `, ${left.length} media file${left.length === 1 ? "" : "s"} left out (listed below)` : ""}. ` +
        "Page access tokens and API keys are never included.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed.");
    } finally {
      setBusy("");
    }
  }

  async function downloadInParts() {
    setBusy("parts");
    setError("");
    setNotice("");
    setOmitted([]);
    setOmittedFrom("");
    try {
      const stamp = new Date().toISOString().slice(0, 10);
      const left: MediaEntry[] = [];
      let offset: number | null = 0;
      let part = 0;
      let included = 0;
      while (offset !== null && part < MAX_PARTS) {
        const data = await fetchExport(offset);
        part += 1;
        // Posts/comments ride in part 1 only, so later parts stay
        // small; agents/settings repeat so each part can re-link
        // its media (duplicates are skipped on import).
        const payload: ExportData = part === 1
          ? data
          : { ...data, posts: [], comments: [] };
        saveJson(payload, `agentic-panel-backup-${stamp}-part-${part}.json`);
        included += (Array.isArray(data.media) ? data.media : [])
          .map(cleanMediaEntry).filter((entry) => entry.data_b64).length;
        left.push(...omittedMedia(data));
        offset = isRec(data.media_chunk)
          ? numOrNull(data.media_chunk.next_offset) : null;
        if (offset !== null) {
          // Give the browser a beat between downloads; it may ask
          // once to allow multiple downloads from this site.
          await new Promise((resolve) => setTimeout(resolve, 600));
        }
      }
      if (offset !== null) {
        throw new Error(
          `Stopped after ${MAX_PARTS} parts with media still remaining. ` +
          "Import the parts you have, then ask an operator about a database backup for the rest.");
      }
      setOmitted(left);
      setOmittedFrom(left.length ? "export" : "");
      rememberBackup();
      setNotice(
        `Backup downloaded in ${part} part${part === 1 ? "" : "s"}: ${included} media files included` +
        `${left.length ? `, ${left.length} left out (listed below)` : ""}. ` +
        "To restore, import the parts in order (part 1 first) into an account " +
        "where the Pages are already reconnected. Tick “Also restore posts " +
        "and comments” for part 1 only — later parts carry media only.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed.");
    } finally {
      setBusy("");
    }
  }

  async function chooseFile(file: File) {
    setError(""); setNotice(""); setResult(null); setPending(null);
    try {
      if (file.size > MAX_IMPORT_BYTES) {
        throw new Error("That file is over 5 MB. Export a fresh backup (in parts if the media library is large) and import that.");
      }
      let parsed: unknown;
      try { parsed = JSON.parse(await file.text()); }
      catch { throw new Error("That file is not valid JSON. Choose a backup exported from here."); }
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("That file is not a backup export object.");
      }
      const data = parsed as ExportData;
      setPending({ name: file.name, data, preview: previewBackup(data) });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read that file.");
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function importPending() {
    if (!pending) return;
    const { data } = pending;
    setBusy("import"); setError(""); setNotice(""); setResult(null);
    setOmitted([]); setOmittedFrom("");
    try {
      const left = omittedMedia(data);
      const rawOutcome: unknown = await apiPostJson("/workspace/import", {
        ...(data as Record<string, unknown>),
        duplicate_policy: duplicatePolicy,
        restore_posts: restorePosts,
      });
      if (!isRec(rawOutcome)) {
        throw new Error("Import could not be confirmed — check Agents before importing again, so nothing is duplicated.");
      }
      const strList = (v: unknown) => Array.isArray(v)
        ? v.filter((x): x is string => typeof x === "string").map((x) => x.slice(0, 1000))
        : [];
      const outcome: ImportResult = {
        agents_created: num(rawOutcome.agents_created),
        agents_skipped: num(rawOutcome.agents_skipped),
        caption_presets_created: num(rawOutcome.caption_presets_created),
        settings_applied: strList(rawOutcome.settings_applied),
        media_restored: numOrNull(rawOutcome.media_restored) ?? undefined,
        media_skipped: numOrNull(rawOutcome.media_skipped) ?? undefined,
        media_deduped: numOrNull(rawOutcome.media_deduped) ?? undefined,
        media_omitted: numOrNull(rawOutcome.media_omitted) ?? undefined,
        posts_created: numOrNull(rawOutcome.posts_created) ?? undefined,
        posts_skipped: numOrNull(rawOutcome.posts_skipped) ?? undefined,
        posts_deduped: numOrNull(rawOutcome.posts_deduped) ?? undefined,
        comments_created: numOrNull(rawOutcome.comments_created) ?? undefined,
        comments_skipped: numOrNull(rawOutcome.comments_skipped) ?? undefined,
        comments_deduped: numOrNull(rawOutcome.comments_deduped) ?? undefined,
        restore_posts: bool(rawOutcome.restore_posts),
        errors: strList(rawOutcome.errors),
        warnings: strList(rawOutcome.warnings),
        note: str(rawOutcome.note, "", 1000),
      };
      setResult(outcome);
      setOmitted(left);
      setOmittedFrom(left.length ? "import" : "");
      setPending(null);
      setNotice(
        `Import finished: ${outcome.agents_created} agent${outcome.agents_created === 1 ? "" : "s"} created (paused), ` +
        `${outcome.agents_skipped} skipped, ${outcome.caption_presets_created} caption presets restored` +
        `${restorePosts
          ? `, ${outcome.posts_created ?? 0} posts and ${outcome.comments_created ?? 0} comments restored`
          : ", posts/comments not restored (opt-in was off)"}.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed.");
    } finally { setBusy(""); }
  }

  async function showOnboarding() {
    setBusy("onboarding");
    setError("");
    try {
      await apiPatchJson("/workspace/onboarding", { dismissed: false });
      setNotice("The getting-started checklist will show on the Dashboard again.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not restore the checklist.");
    } finally {
      setBusy("");
    }
  }

  const summary: Array<[string, number | undefined]> = result ? [
    ["Agents restored (paused)", result.agents_created],
    ["Agents skipped", result.agents_skipped],
    ["Posts restored", result.posts_created],
    ["Posts skipped", result.posts_skipped],
    ["Posts already here (deduped)", result.posts_deduped],
    ["Comments restored", result.comments_created],
    ["Comments skipped", result.comments_skipped],
    ["Comments already here (deduped)", result.comments_deduped],
    ["Media files restored", result.media_restored],
    ["Media skipped", result.media_skipped],
    ["Media already here (deduped)", result.media_deduped],
    ["Media left out of the file", result.media_omitted],
    ["Caption presets restored", result.caption_presets_created],
  ] : [];

  return (
    <div className="space-y-4">
      <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="backup-heading">
        <h2 id="backup-heading" className="text-lg font-semibold">Backup &amp; restore</h2>
        <p className="text-sm text-muted">
          Download one JSON file with your agents, connected pages, posts, and
          settings. Page access tokens and AI keys are never exported, so a
          backup is safe to keep — and importing can never reconnect a page
          by itself. Media files travel inside the file up to 3 MiB total;
          if your library is bigger, download the backup in parts instead
          and every file that fits in a part is included.
        </p>
        {lastBackup ? <p className="text-sm text-muted" role="status">Last backup downloaded on this device: {lastBackup}. Backups are manual — download a fresh one after big changes.</p> : <p className="text-sm text-warning" role="status">No backup has been downloaded on this device yet.</p>}
        <div className="flex flex-wrap gap-2">
          <button type="button" className="action action-primary min-h-11" disabled={busy !== ""} onClick={() => void downloadExport()}>
            {busy === "export" ? "Preparing backup…" : "Download backup (JSON)"}
          </button>
          <button type="button" className="action min-h-11" disabled={busy !== ""} onClick={() => void downloadInParts()}>
            {busy === "parts" ? "Preparing parts…" : "Download backup in parts (large media library)"}
          </button>
        </div>
        <div className="space-y-3 border-t border-stroke pt-4">
          <p className="text-sm text-muted">
            Restore from a backup file. Agents are re-created <strong className="text-foreground/85">paused</strong> and
            re-linked to pages already connected to this account.
          </p>
          <label className="flex min-h-11 items-start gap-3 text-sm">
            <input
              type="checkbox"
              className="mt-1"
              checked={restorePosts}
              aria-describedby="restore-posts-help"
              onChange={(e) => setRestorePosts(e.target.checked)}
            />
            <span>
              Also restore posts and comments from this file
              <span id="restore-posts-help" className="mt-1 block text-muted">
                Off by default: posts in the file stay reference only. When on,
                already-published posts come back as history, and anything that
                was scheduled or queued comes back as an unapproved draft —
                nothing posts automatically after a restore. You review,
                approve, and reschedule drafts yourself. Importing the same
                file twice does not create duplicates.
              </span>
            </span>
          </label>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input
              type="checkbox"
              checked={duplicatePolicy === "create"}
              onChange={(e) => setDuplicatePolicy(e.target.checked ? "create" : "skip")}
            />
            Import agents even when an agent with the same name already exists
          </label>
          <label className="block text-sm">
            <span className="text-foreground/80">Backup file</span>
            <input
              ref={fileRef}
              type="file"
              accept="application/json,.json"
              disabled={busy !== ""}
              className="field mt-1 min-h-11"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void chooseFile(file);
              }}
            />
          </label>
          {busy === "import" ? <p role="status" className="text-sm text-muted">Importing…</p> : null}
          {pending ? (
            <div className="space-y-3 rounded-xl bg-inset p-3 text-sm" role="status">
              <p className="font-medium">Ready to import “{pending.name}” — nothing has been imported yet.</p>
              <p className="text-muted">
                {pending.preview.agents} agents · {pending.preview.pages} pages · {pending.preview.posts} posts · {pending.preview.comments} comments · {pending.preview.mediaIncluded} media files included
                {pending.preview.mediaOmitted ? ` · ${pending.preview.mediaOmitted} media left out` : ""}
                {pending.preview.partInfo ? ` · ${pending.preview.partInfo}` : ""}
              </p>
              {pending.preview.warnings.map((w) => <p key={w} className="text-warning">{w}</p>)}
              <p className="text-muted">
                Agents come back paused and re-link to Pages already connected here.
                {restorePosts ? " Posts/comments will be restored (scheduled ones as unapproved drafts)." : " Posts/comments stay reference-only (opt-in is off)."}
                {duplicatePolicy === "create" ? " Same-name agents will be duplicated." : " Same-name agents will be skipped."}
              </p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="action action-primary min-h-11" disabled={busy !== ""} onClick={() => void importPending()}>
                  {busy === "import" ? "Importing…" : "Import this backup"}
                </button>
                <button type="button" className="action min-h-11" disabled={busy !== ""} onClick={() => setPending(null)}>Cancel</button>
              </div>
            </div>
          ) : null}
        </div>
        {notice ? <p role="status" className="rounded-lg bg-[color-mix(in_srgb,var(--success)_10%,transparent)] p-3 text-sm text-success">{notice}</p> : null}
        {error ? <p role="alert" className="rounded-lg bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger">{error}</p> : null}
        {result ? (
          <div className="space-y-3 text-sm">
            <h3 className="font-semibold">Restore summary</h3>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
              {summary.map(([label, value]) => (
                <div key={label} className="flex items-baseline justify-between gap-2">
                  <dt className="text-muted">{label}</dt>
                  <dd className="font-semibold">{value ?? 0}</dd>
                </div>
              ))}
            </dl>
            {result.settings_applied.length ? (
              <p className="text-muted">Settings applied: {result.settings_applied.join(", ")}.</p>
            ) : null}
            {result.errors.map((line) => (
              <p key={line} className="text-warning">{line}</p>
            ))}
            {result.warnings.map((line) => (
              <p key={line} className="text-warning">{line}</p>
            ))}
            <p className="text-muted">{result.note}</p>
          </div>
        ) : null}
        {omitted.length ? (
          <div className="space-y-2 rounded-lg bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm">
            <h3 className="font-semibold text-warning">
              {omitted.length} media file{omitted.length === 1 ? "" : "s"}{" "}
              {omittedFrom === "import" ? (omitted.length === 1 ? "was not in this backup file" : "were not in this backup file") : "left out of this backup"}
            </h3>
            <p className="text-muted">
              Each backup file (or part) carries up to 3 MiB of media. To get
              these files back: download the backup <strong>in parts</strong> from
              the original account and import every part in order — that covers
              every file up to 3 MiB on its own. A single file bigger than
              3 MiB cannot ride in a backup part; retrieve it from the
              original account or from the operator&apos;s database backup,
              and check it against the SHA-256 fingerprint below.
            </p>
            <ul className="max-h-64 space-y-1 overflow-y-auto">
              {omitted.slice(0, 50).map((entry, index) => (
                <li key={`${entry.key ?? "media"}-${index}`} className="break-all">
                  <span className="font-medium">{entry.key ?? "(unnamed media)"}</span>{" "}
                  <span className="text-muted">
                    {formatBytes(entry.size_bytes)}
                    {entry.sha256 ? ` · sha256 ${entry.sha256.slice(0, 16)}…` : ""}
                    {entry.omitted_reason ? ` · ${entry.omitted_reason}` : ""}
                  </span>
                </li>
              ))}
            </ul>
            {omitted.length > 50 ? (
              <p className="text-muted">…and {omitted.length - 50} more, listed in the backup file itself.</p>
            ) : null}
          </div>
        ) : null}
      </section>

      <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="install-heading">
        <h2 id="install-heading" className="text-lg font-semibold">Install the app</h2>
        <InstallAppButton />
      </section>

      <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="checklist-heading">
        <h2 id="checklist-heading" className="text-lg font-semibold">Getting-started checklist</h2>
        <p className="text-sm text-muted">
          Bring back the Dashboard checklist (connect page → create agent →
          pick templates → first post → enable schedule).
        </p>
        <button type="button" className="action min-h-11" disabled={busy !== ""} onClick={() => void showOnboarding()}>
          {busy === "onboarding" ? "Restoring…" : "Show checklist again"}
        </button>
      </section>
    </div>
  );
}
