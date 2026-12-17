"use client";

import { useState, type ReactNode } from "react";
import { apiPatchJson, apiPostJson } from "@/lib/api";
import { CaptionStylesPanel } from "@/components/CaptionStylesPanel";
import { TabScroller } from "@/components/TabScroller";
import { TemplatePicker, useTemplateCatalog } from "@/components/TemplatePicker";

type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };

const SUB_TABS = [
  { id: "pages", label: "Pages" },
  { id: "templates", label: "Templates" },
  { id: "captions", label: "Caption styles" },
  { id: "schedule", label: "Schedule & topics" },
  { id: "screenshot", label: "Screenshot post" },
] as const;

type SubTabId = (typeof SUB_TABS)[number]["id"];

/**
 * Tab bar shared by the influencer editor and the influencer detail page.
 * Same pill styling as components/SectionTabs.tsx, but panels are kept
 * mounted-but-hidden (not unmounted) so switching tabs never discards
 * unsaved edits inside a section.
 */
export function EditorTabBar({
  tabs,
  active,
  onChange,
  label,
}: {
  tabs: readonly { id: string; label: string }[];
  active: string;
  onChange: (id: string) => void;
  label: string;
}) {
  return (
    <TabScroller label={label}>
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          role="tab"
          aria-selected={t.id === active}
          onClick={() => onChange(t.id)}
          className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
            t.id === active
              ? "border-emerald-400/60 bg-emerald-400/15 text-success"
              : "border-stroke bg-white/[0.03] text-muted hover:bg-surface-2"
          }`}
        >
          {t.label}
        </button>
      ))}
    </TabScroller>
  );
}

const DETAIL_TABS = [
  { id: "settings", label: "Settings" },
  { id: "runs", label: "Recent runs" },
  { id: "assets", label: "Adapted assets" },
] as const;

/**
 * Top-level tabs for the influencer detail page. The Settings panel holds
 * the InfluencerEditor; all three panels stay mounted (hidden when
 * inactive) so unsaved editor state survives switching to Runs/Assets
 * and back. Rendered from the server page, which passes each panel as
 * a ReactNode.
 */
export function InfluencerDetailTabs({
  settings,
  runs,
  assets,
}: {
  settings: ReactNode;
  runs: ReactNode;
  assets: ReactNode;
}) {
  const [active, setActive] = useState("settings");
  return (
    <div className="space-y-5">
      <EditorTabBar tabs={DETAIL_TABS} active={active} onChange={setActive} label="Influencer sections" />
      <div className={active === "settings" ? "" : "hidden"}>{settings}</div>
      <div className={active === "runs" ? "" : "hidden"}>{runs}</div>
      <div className={active === "assets" ? "" : "hidden"}>{assets}</div>
    </div>
  );
}

export function InfluencerEditor({
  influencerId,
  pages,
  templates,
  currentPageIds,
  currentTemplates,
  postingFrequency,
  instagramCrosspostEnabled,
}: {
  influencerId: number;
  pages: Page[];
  templates: Template[];
  currentPageIds: number[];
  currentTemplates: string[];
  postingFrequency: number;
  instagramCrosspostEnabled?: boolean | null;
}) {
  const [pageIds, setPageIds] = useState<number[]>(currentPageIds);
  const [templateIds, setTemplateIds] = useState<string[]>(currentTemplates);
  const { families: templateFamilies, catalogError } = useTemplateCatalog();
  const [frequency, setFrequency] = useState(postingFrequency);
  const [instagramCrosspost, setInstagramCrosspost] = useState(instagramCrosspostEnabled === true);
  const [url, setUrl] = useState("");
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<SubTabId>("pages");

  async function run(label: string, fn: () => Promise<unknown>) {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await fn();
      setNotice(`${label} saved.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : `${label} failed`);
    } finally {
      setBusy("");
    }
  }

  function toggle<T>(list: T[], value: T, set: (v: T[]) => void) {
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
  }

  return (
    <div className="space-y-5">
      {error ? (
        <p role="alert" className="panel text-sm text-danger">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="panel text-sm text-success">
          {notice}
        </p>
      ) : null}
      <EditorTabBar
        tabs={SUB_TABS}
        active={activeTab}
        onChange={(id) => setActiveTab(id as SubTabId)}
        label="Influencer settings"
      />
      {/* All five sections stay mounted (hidden when inactive) so switching
          sub-tabs never discards unsaved edits; each keeps its own save. */}
      <section className={`panel space-y-4 ${activeTab === "pages" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Pages it feeds</h2>
        <div className="grid gap-2 sm:grid-cols-2">
          {pages.map((p) => (
            <label key={p.id} className="flex min-h-11 items-center gap-3 text-sm">
              <input type="checkbox" checked={pageIds.includes(p.id)} onChange={() => toggle(pageIds, p.id, setPageIds)} />
              {p.page_name || p.page_id} ({p.platform})
            </label>
          ))}
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            className="action"
            disabled={busy !== "" || !pageIds.length}
            onClick={() => void run("Pages", () => apiPostJson(`/influencers/${influencerId}/pages`, { page_ids: pageIds }))}
          >
            {busy === "Pages" ? "Saving…" : "Save pages"}
          </button>
        </div>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" checked={instagramCrosspost} onChange={(e) => setInstagramCrosspost(e.target.checked)} />
          Cross-post feed posts to the linked Instagram account
        </label>
        {instagramCrosspostEnabled == null ? (
          <p className="text-xs text-muted">Never chosen for this existing influencer, so it is off until you turn it on and save. New influencers start with it on.</p>
        ) : null}
        <button
          className="action"
          disabled={busy !== ""}
          onClick={() => void run("Instagram cross-post", () => apiPatchJson(`/influencers/${influencerId}`, { instagram_crosspost_enabled: instagramCrosspost }))}
        >
          {busy === "Instagram cross-post" ? "Saving…" : "Save Instagram setting"}
        </button>
      </section>
      <section className={`panel space-y-4 ${activeTab === "templates" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Preferred templates</h2>
        <p className="text-sm text-muted">
          Pick the templates this influencer may use — quote/image, carousel, video, motion and
          story. Leave a family empty for its defaults.
        </p>
        <TemplatePicker
          families={templateFamilies}
          catalogError={catalogError}
          selected={templateIds}
          onChange={setTemplateIds}
        />
        <button
          className="action"
          disabled={busy !== ""}
          onClick={() => void run("Templates", () => apiPostJson(`/influencers/${influencerId}/templates`, { preferred_templates: templateIds }))}
        >
          {busy === "Templates" ? "Saving…" : "Save templates"}
        </button>
      </section>
      <section className={`panel space-y-4 ${activeTab === "captions" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Caption styles</h2>
        <p className="text-sm text-muted">
          The AI picks each video template&apos;s caption font, colours and stroke by default. Change
          any of them per template — your choice wins for this influencer.
        </p>
        <CaptionStylesPanel influencerId={influencerId} />
      </section>
      <section className={`panel space-y-4 ${activeTab === "schedule" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Schedule &amp; topics</h2>
        <label className="block text-sm">
          Posts per day
          <input className="field mt-1" type="number" min={1} max={48} value={frequency} onChange={(e) => setFrequency(Number(e.target.value))} />
        </label>
        <div className="flex flex-wrap gap-3">
          <button
            className="action"
            disabled={busy !== ""}
            onClick={() => void run("Schedule", () => apiPostJson(`/influencers/${influencerId}/schedule`, { posting_frequency: frequency }))}
          >
            {busy === "Schedule" ? "Saving…" : "Save schedule"}
          </button>
          <button
            className="action"
            disabled={busy !== ""}
            onClick={() => void run("Ingest", () => apiPostJson(`/influencers/${influencerId}/ingest`, {}))}
          >
            {busy === "Ingest" ? "Ingesting…" : "Ingest RSS topics now"}
          </button>
        </div>
      </section>
      <section className={`panel space-y-4 ${activeTab === "screenshot" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Screenshot post</h2>
        <p className="text-sm text-muted">
          Snapshot a post or a comment from a public URL and repost it with your own caption. The
          caption is judge-scored first — a failing caption is held and nothing is captured. The
          snapshot goes only to channels that accept image posts or stories.
        </p>
        <label className="block text-sm">
          Post or comment URL
          <input className="field mt-1" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/post/123" />
        </label>
        <label className="block text-sm">
          Your caption
          <textarea className="field mt-1" rows={3} value={caption} onChange={(e) => setCaption(e.target.value)} />
        </label>
        <button
          className="action action-primary"
          disabled={busy !== "" || !url.trim() || !caption.trim()}
          onClick={() => void run("Screenshot", () => apiPostJson(`/influencers/${influencerId}/screenshot`, { url: url.trim(), caption: caption.trim() }))}
        >
          {busy === "Screenshot" ? "Capturing…" : "Capture & create screenshot post"}
        </button>
      </section>
    </div>
  );
}
