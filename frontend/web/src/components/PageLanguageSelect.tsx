"use client";
import { useState } from "react";
import { apiPatchJson } from "@/lib/api";
import { LANGUAGE_OPTIONS } from "@/lib/page-ux";

/** Per-Page caption-language override. Empty = inherit the agent's.
 * Wave 34: a failed save reverts the select (it used to keep showing the
 * unsaved language), and the control disables while saving. */
export function PageLanguageSelect({ pageId, initial, onSaved }: {
  pageId: number;
  initial?: string | null;
  onSaved?: (language: string | null) => void;
}) {
  const [value, setValue] = useState(initial || "");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  async function change(next: string) {
    const previous = value;
    setValue(next);
    setNote("");
    setBusy(true);
    try {
      await apiPatchJson(`/pages/${pageId}/language`, { caption_language: next || null });
      setNote(next ? "Saved — this Page overrides the agent language." : "Saved — using the agent language.");
      onSaved?.(next || null);
    } catch (e) {
      setValue(previous);
      setNote(e instanceof Error ? `${e.message} Language unchanged.` : "Could not save language. Language unchanged.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <label className="mt-3 block text-sm">
      Caption language for this Page
      <select
        className="field mt-1 min-h-11"
        value={value}
        disabled={busy}
        aria-busy={busy}
        onChange={(e) => void change(e.target.value)}
      >
        {LANGUAGE_OPTIONS.map((option) => (
          <option key={option.value || "inherit"} value={option.value}>{option.label}</option>
        ))}
      </select>
      {note ? <span role="status" className="mt-1 block text-xs text-muted">{note}</span> : null}
    </label>
  );
}
