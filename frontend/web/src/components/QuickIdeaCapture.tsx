"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { extractTags, firstUrl } from "@/lib/idea-ux";

type AgentRow = { id: number; name: string };

/**
 * Wave 33 idea capture from anywhere: one button in the panel chrome
 * opens a small dialog — type or paste (a pasted link is detected,
 * #hashtags become tags), Ctrl+Enter saves, "Save + another" keeps
 * capturing. Nothing publishes; it lands on the Ideas board.
 */
export function QuickIdeaCapture() {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [agentId, setAgentId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const navigatingRef = useRef(false);

  const openDialog = useCallback(() => {
    setOpen(true);
    setError("");
    setNotice("");
    apiGetJson<AgentRow[]>("/agents?user_id=1&summary=true")
      .then((rows) => {
        setAgents(rows || []);
        setAgentId((prev) => prev || (rows?.[0] ? String(rows[0].id) : ""));
      })
      .catch(() => setAgents([]));
  }, []);

  useEffect(() => {
    const onOpen = () => openDialog();
    window.addEventListener("agentic:capture-idea", onOpen);
    return () => window.removeEventListener("agentic:capture-idea", onOpen);
  }, [openDialog]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
      textareaRef.current?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
      // Navigating away (Open Ideas link): leave focus alone so
      // RouteFocus can land on the new page heading instead.
      if (!navigatingRef.current) {
        // Wave 73: trigger is desktop-only; on phones the dialog is
        // opened from the Create sheet, so land focus on Create.
        if (triggerRef.current?.offsetParent) triggerRef.current?.focus();
        else document.querySelector<HTMLButtonElement>('[aria-controls="mobile-create"]')?.focus();
      }
      navigatingRef.current = false;
    }
  }, [open ]);

  const url = firstUrl(text);
  const { tags } = extractTags(text.replace(url || "", ""));
  const canSave = text.trim().length > 0 && !busy;

  async function save(keepOpen: boolean) {
    if (!canSave) return;
    setBusy(true);
    setError("");
    try {
      const withoutUrl = url ? text.replace(url, "").trim() : text.trim();
      const { text: cleaned, tags: foundTags } = extractTags(withoutUrl);
      const [firstLine, ...rest] = cleaned.split(/\r?\n/);
      const data = await apiPostJson<{ idea: { title: string }; duplicate_of?: number | null }>(
        "/ideas",
        {
          title: (firstLine || "").slice(0, 300),
          body: rest.join("\n").trim(),
          source_type: url ? "link" : "text",
          source_url: url,
          tags: foundTags,
          niche: "",
          agent_id: agentId ? Number(agentId) : null,
        },
      );
      setText("");
      if (keepOpen) {
        setNotice(
          data.duplicate_of
            ? `Saved “${data.idea.title}” — note: a similar idea already exists.`
            : `Saved “${data.idea.title}”. Keep going.`,
        );
        textareaRef.current?.focus();
      } else {
        setOpen(false);
        setNotice("");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "That idea could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="action hidden min-h-11 md:inline-flex"
        onClick={openDialog}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="quick-idea-dialog"
        aria-label="Capture an idea"
      >
        + Idea
      </button>
      <dialog
          ref={dialogRef}
          id="quick-idea-dialog"
          aria-labelledby="quick-idea-title"
          className="m-auto w-[min(94vw,32rem)] rounded-2xl border border-stroke bg-popover p-0 text-foreground shadow-2xl backdrop:bg-[var(--overlay)]"
          onCancel={(e) => { e.preventDefault(); setOpen(false); }}
          onClose={() => setOpen(false)}
          onClick={(e) => { if (e.target === dialogRef.current) setOpen(false); }}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
              e.preventDefault();
              void save(e.shiftKey);
            }
          }}
        >
          <div className="space-y-3 p-5">
            <div className="flex items-center justify-between gap-2">
              <h2 id="quick-idea-title" className="font-semibold">Capture an idea</h2>
              <button type="button" className="action min-h-11" onClick={() => setOpen(false)}>
                Close
              </button>
            </div>
            <label className="block text-xs text-muted">
              Idea — first line is the title; paste a link and add #tags inline
              <textarea
                ref={textareaRef}
                className="field mt-1 min-h-11"
                rows={4}
                maxLength={10000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={"3 mistakes killing boiler efficiency #hvac\nhttps://example.com/article"}
              />
            </label>
            <p className="text-xs text-muted" role="status">
              {url ? "Link detected — saved as a link idea. " : ""}
              {tags.length ? `Tags: ${tags.map((t) => `#${t}`).join(" ")}. ` : ""}
              Ctrl+Enter saves, Ctrl+Shift+Enter saves and adds another.
            </p>
            {agents.length ? (
              <label className="block text-xs text-muted">
                Agent (for converting later)
                <select
                  className="field mt-1 min-h-11"
                  value={agentId}
                  onChange={(e) => setAgentId(e.target.value)}
                >
                  <option value="">No agent yet</option>
                  {agents.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </label>
            ) : null}
            {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
            {notice ? (
              <p role="status" className="text-sm text-success">
                {notice} <Link href="/ideas" className="underline" onClick={() => { navigatingRef.current = true; setOpen(false); }}>Open Ideas</Link>
              </p>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="action action-primary min-h-11"
                disabled={!canSave}
                onClick={() => void save(false)}
              >
                {busy ? "Saving…" : "Save idea"}
              </button>
              <button
                type="button"
                className="action min-h-11"
                disabled={!canSave}
                onClick={() => void save(true)}
              >
                Save + another
              </button>
              {!text.trim() ? (
                <span className="self-center text-xs text-muted">Type or paste something first.</span>
              ) : null}
            </div>
          </div>
      </dialog>
    </>
  );
}
