"use client";
import { useState } from "react";
import { apiPatchJson } from "@/lib/api";

/** Per-Page caption-language override. Empty = inherit the agent's. */
export function PageLanguageSelect({ pageId, initial }: { pageId: number; initial?: string | null }) {
  const [value, setValue] = useState(initial || "");
  const [note, setNote] = useState("");
  async function change(next: string) {
    setValue(next);
    setNote("");
    try {
      await apiPatchJson(`/pages/${pageId}/language`, { caption_language: next || null });
      setNote(next ? "Saved — this Page overrides the agent language." : "Saved — using the agent language.");
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Could not save language.");
    }
  }
  return (
    <label className="mt-3 block text-sm">
      Caption language for this Page
      <select className="field mt-1 min-h-11" value={value} onChange={(e) => void change(e.target.value)}>
        <option value="">Use agent language</option>
        <option value="en">English</option>
        <option value="es">Español (Spanish)</option>
        <option value="ht">Kreyòl ayisyen (Haitian Creole)</option>
        <option value="fr">Français (French)</option>
        <option value="pt">Português (Portuguese)</option>
      </select>
      {note ? <span role="status" className="mt-1 block text-xs text-muted">{note}</span> : null}
    </label>
  );
}
