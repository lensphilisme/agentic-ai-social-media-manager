"use client";

import { useRef, useState } from "react";
import { apiPatchJson, apiPostJson } from "@/lib/api";
import { InstallAppButton } from "@/components/PwaManager";

type ImportResult = {
  agents_created: number; agents_skipped: number;
  caption_presets_created: number; settings_applied: string[];
  errors: string[]; warnings: string[]; note: string;
};

const MAX_IMPORT_BYTES = 5 * 1024 * 1024;

/**
 * Export/backup + import (Account → Backup & app). The export contains
 * agents, pages (never access tokens), posts, and settings as one JSON
 * file. Import restores agents (always paused, re-linked to pages already
 * connected here) and settings, with per-agent validation results.
 */
export function BackupPanel() {
  const [busy, setBusy] = useState<"export" | "import" | "onboarding" | "">("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);
  const [duplicatePolicy, setDuplicatePolicy] = useState<"skip" | "create">("skip");
  const fileRef = useRef<HTMLInputElement>(null);

  async function downloadExport() {
    setBusy("export");
    setError("");
    setNotice("");
    try {
      const res = await fetch("/api/backend/workspace/export", {
        credentials: "same-origin", cache: "no-store",
        signal: AbortSignal.timeout(60000),
      });
      if (!res.ok) throw new Error("Export failed. Try again in a moment.");
      const data = await res.json() as {
        agents?: unknown[]; pages?: unknown[]; posts?: unknown[];
        posts_truncated?: boolean;
      };
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const stamp = new Date().toISOString().slice(0, 10);
      const link = document.createElement("a");
      link.href = url;
      link.download = `agentic-panel-backup-${stamp}.json`;
      link.click();
      URL.revokeObjectURL(url);
      setNotice(
        `Backup downloaded: ${data.agents?.length ?? 0} agents, ${data.pages?.length ?? 0} pages, ` +
        `${data.posts?.length ?? 0} posts${data.posts_truncated ? " (post list truncated at the export limit)" : ""}. ` +
        "Page access tokens and API keys are never included.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed.");
    } finally {
      setBusy("");
    }
  }

  async function importFile(file: File) {
    setBusy("import");
    setError("");
    setNotice("");
    setResult(null);
    try {
      if (file.size > MAX_IMPORT_BYTES) {
        throw new Error("That file is over 5 MB. Export a fresh backup and import that.");
      }
      let parsed: unknown;
      try {
        parsed = JSON.parse(await file.text());
      } catch {
        throw new Error("That file is not valid JSON. Choose a backup exported from here.");
      }
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("That file is not a backup export object.");
      }
      const outcome = await apiPostJson<ImportResult>("/workspace/import", {
        ...(parsed as Record<string, unknown>),
        duplicate_policy: duplicatePolicy,
      });
      setResult(outcome);
      setNotice(
        `Import finished: ${outcome.agents_created} agent${outcome.agents_created === 1 ? "" : "s"} created (paused), ` +
        `${outcome.agents_skipped} skipped, ${outcome.caption_presets_created} caption presets restored.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed.");
    } finally {
      setBusy("");
      if (fileRef.current) fileRef.current.value = "";
    }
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

  return (
    <div className="space-y-4">
      <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="backup-heading">
        <h2 id="backup-heading" className="text-lg font-semibold">Backup &amp; restore</h2>
        <p className="text-sm text-muted">
          Download one JSON file with your agents, connected pages, posts, and
          settings. Page access tokens and AI keys are never exported, so a
          backup is safe to keep — and importing can never reconnect a page
          by itself.
        </p>
        <button type="button" className="action action-primary min-h-11" disabled={busy !== ""} onClick={() => void downloadExport()}>
          {busy === "export" ? "Preparing backup…" : "Download backup (JSON)"}
        </button>
        <div className="space-y-3 border-t border-stroke pt-4">
          <p className="text-sm text-muted">
            Restore from a backup file. Agents are re-created <strong className="text-foreground/85">paused</strong> and
            re-linked to pages already connected to this account; posts in the
            file are reference only.
          </p>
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
                if (file) void importFile(file);
              }}
            />
          </label>
          {busy === "import" ? <p role="status" className="text-sm text-muted">Importing…</p> : null}
        </div>
        {notice ? <p role="status" className="rounded-lg bg-emerald-400/10 p-3 text-sm text-success">{notice}</p> : null}
        {error ? <p role="alert" className="rounded-lg bg-rose-400/10 p-3 text-sm text-danger">{error}</p> : null}
        {result ? (
          <div className="space-y-2 text-sm">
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
