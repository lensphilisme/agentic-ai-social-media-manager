"use client";

import { useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiPatchJson, apiPostJson } from "@/lib/api";
import { CaptionStylesPanel } from "@/components/CaptionStylesPanel";
import { TabScroller } from "@/components/TabScroller";
import { useRovingTabs } from "@/components/useRovingTabs";
import { TemplatePicker, useTemplateCatalog } from "@/components/TemplatePicker";

type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };

const SUB_TABS = [
  { id: "identity", label: "Identity" },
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
  idPrefix,
}: {
  tabs: readonly { id: string; label: string }[];
  active: string;
  onChange: (id: string) => void;
  label: string;
  /** Unique per tab bar on the page; panels use `${idPrefix}-panel-${id}`. */
  idPrefix: string;
}) {
  const roving = useRovingTabs(tabs.length, (i) => onChange(tabs[i].id));
  return (
    <TabScroller label={label}>
      {tabs.map((t, index) => (
        <button
          key={t.id}
          ref={roving.tabRef(index)}
          id={`${idPrefix}-tab-${t.id}`}
          type="button"
          role="tab"
          aria-selected={t.id === active}
          aria-controls={`${idPrefix}-panel-${t.id}`}
          tabIndex={t.id === active ? 0 : -1}
          onKeyDown={(e) => roving.onKeyDown(e, index)}
          onClick={() => onChange(t.id)}
          className={`min-h-11 shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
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
      <EditorTabBar tabs={DETAIL_TABS} active={active} onChange={setActive} label="Influencer sections" idPrefix="influencer-detail" />
      <div id="influencer-detail-panel-settings" role="tabpanel" aria-labelledby="influencer-detail-tab-settings" className={active === "settings" ? "" : "hidden"}>{settings}</div>
      <div id="influencer-detail-panel-runs" role="tabpanel" aria-labelledby="influencer-detail-tab-runs" className={active === "runs" ? "" : "hidden"}>{runs}</div>
      <div id="influencer-detail-panel-assets" role="tabpanel" aria-labelledby="influencer-detail-tab-assets" className={active === "assets" ? "" : "hidden"}>{assets}</div>
    </div>
  );
}

export type InfluencerIdentity = {
  name: string;
  niche: string;
  description: string;
  persona: Record<string, unknown>;
  personality: string;
  tone: string;
  writingStyle: string;
  status: string;
};

const STATUS_LABEL: Record<string, string> = {
  active: "Running",
  paused: "Paused",
  inactive: "Off",
};

export function InfluencerEditor({
  influencerId,
  pages,
  templates,
  currentPageIds,
  currentTemplates,
  postingFrequency,
  instagramCrosspostEnabled,
  identity,
}: {
  influencerId: number;
  pages: Page[];
  templates: Template[];
  currentPageIds: number[];
  currentTemplates: string[];
  postingFrequency: number;
  instagramCrosspostEnabled?: boolean | null;
  identity: InfluencerIdentity;
}) {
  const router = useRouter();
  const [status, setStatus] = useState(identity.status);
  const personaText = (key: string) =>
    typeof identity.persona?.[key] === "string" ? (identity.persona[key] as string) : "";
  const [name, setName] = useState(identity.name);
  const [handle, setHandle] = useState(personaText("username"));
  const [adjectives, setAdjectives] = useState(
    Array.isArray(identity.persona?.adjectives)
      ? (identity.persona.adjectives as unknown[]).map(String).join(", ")
      : "",
  );
  const [niche, setNiche] = useState(identity.niche);
  const [description, setDescription] = useState(identity.description);
  const [personality, setPersonality] = useState(identity.personality);
  const [tone, setTone] = useState(identity.tone);
  const [writingStyle, setWritingStyle] = useState(identity.writingStyle);
  const [nameError, setNameError] = useState("");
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
  const [activeTab, setActiveTab] = useState<SubTabId>("identity");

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

  const identityDirty =
    name !== identity.name || handle !== personaText("username") ||
    niche !== identity.niche || description !== identity.description ||
    personality !== identity.personality || tone !== identity.tone ||
    writingStyle !== identity.writingStyle ||
    adjectives !== (Array.isArray(identity.persona?.adjectives)
      ? (identity.persona.adjectives as unknown[]).map(String).join(", ") : "");

  async function saveIdentity() {
    if (!name.trim()) {
      setNameError("Give the influencer a name.");
      return;
    }
    setNameError("");
    await run("Identity", async () => {
      await apiPatchJson(`/influencers/${influencerId}`, {
        name: name.trim(),
        niche: niche.trim(),
        description: description.trim(),
        personality: personality.trim(),
        tone: tone.trim(),
        writing_style: writingStyle.trim(),
        // Keep any other persona keys the system stored; only the
        // handle and adjectives are edited here.
        persona: {
          ...(identity.persona || {}),
          username: handle.trim(),
          adjectives: adjectives.split(",").map((a) => a.trim()).filter(Boolean),
        },
      });
      setName(name.trim()); setHandle(handle.trim()); setNiche(niche.trim());
      setDescription(description.trim()); setPersonality(personality.trim());
      setTone(tone.trim()); setWritingStyle(writingStyle.trim());
      router.refresh();
    });
  }

  async function toggleStatus() {
    const next = status === "active" ? "paused" : "active";
    if (next === "active" && !window.confirm(
      "Start this influencer? It will create and post on its schedule using its pages, templates and daily limits.")) return;
    await run(next === "active" ? "Started — now running" : "Paused", async () => {
      const updated = await apiPatchJson<{ status: string }>(`/influencers/${influencerId}`, { status: next });
      setStatus(updated.status || next);
      router.refresh();
    });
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
      <section className="panel flex flex-wrap items-center justify-between gap-3" aria-label="Influencer on/off">
        <div className="min-w-0">
          <p className="text-sm font-medium">
            {STATUS_LABEL[status] || status}
            {status === "active"
              ? " — creating and posting on its schedule."
              : " — not creating or posting. Its pages, templates and drafts are kept."}
          </p>
          {status !== "active" ? (
            <p className="mt-1 text-xs text-muted">Starting needs a connected Page, a daily limit above zero, and an AI provider set up in Account.</p>
          ) : null}
        </div>
        <button
          type="button"
          className={status === "active" ? "action" : "action action-primary"}
          disabled={busy !== ""}
          onClick={() => void toggleStatus()}
        >
          {busy.startsWith("Started") ? "Starting…" : busy === "Paused" ? "Pausing…" : status === "active" ? "Pause influencer" : "Start influencer"}
        </button>
      </section>
      <EditorTabBar
        tabs={SUB_TABS}
        active={activeTab}
        onChange={(id) => setActiveTab(id as SubTabId)}
        label="Influencer settings"
        idPrefix="influencer-settings"
      />
      {/* All sections stay mounted (hidden when inactive) so switching
          sub-tabs never discards unsaved edits; each keeps its own save. */}
      <section id="influencer-settings-panel-identity" role="tabpanel" aria-labelledby="influencer-settings-tab-identity" className={`panel space-y-4 ${activeTab === "identity" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Identity</h2>
        <p className="text-sm text-muted">Who this influencer is. Changes apply to new posts; posts already published stay as they are.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-sm">
            Name
            <input
              className="field mt-1"
              value={name}
              maxLength={255}
              aria-invalid={nameError ? true : undefined}
              aria-describedby={nameError ? "influencer-name-error" : undefined}
              onChange={(e) => { setName(e.target.value); if (nameError) setNameError(""); }}
              placeholder="Anna"
            />
            {nameError ? <span id="influencer-name-error" role="alert" className="mt-1 block text-sm text-danger">{nameError}</span> : null}
          </label>
          <label className="block text-sm">
            Handle
            <input className="field mt-1" value={handle} onChange={(e) => setHandle(e.target.value)} placeholder="@anna" />
          </label>
          <label className="block text-sm">
            Niche
            <input className="field mt-1" value={niche} onChange={(e) => setNiche(e.target.value)} placeholder="e.g. science, finance — or leave blank" />
            <span className="mt-1 block text-xs text-muted">A niche from the bank sets pacing and caption style. Blank means the general defaults.</span>
          </label>
          <label className="block text-sm">
            Personality traits (comma-separated)
            <input className="field mt-1" value={adjectives} onChange={(e) => setAdjectives(e.target.value)} placeholder="witty, warm, direct" />
          </label>
          <label className="block text-sm">
            Personality
            <input className="field mt-1" value={personality} onChange={(e) => setPersonality(e.target.value)} placeholder="e.g. bold and funny" />
          </label>
          <label className="block text-sm">
            Tone
            <input className="field mt-1" value={tone} onChange={(e) => setTone(e.target.value)} placeholder="e.g. short and punchy" />
          </label>
          <label className="block text-sm sm:col-span-2">
            Writing style
            <input className="field mt-1" value={writingStyle} onChange={(e) => setWritingStyle(e.target.value)} placeholder="e.g. one idea per post, ends with a question" />
          </label>
          <label className="block text-sm sm:col-span-2">
            Description
            <textarea className="field mt-1" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className="action action-primary" disabled={busy !== "" || !identityDirty} onClick={() => void saveIdentity()}>
            {busy === "Identity" ? "Saving…" : "Save identity"}
          </button>
          {identityDirty ? <span role="status" className="text-sm font-medium text-warning">Unsaved changes</span> : null}
        </div>
      </section>
      <section id="influencer-settings-panel-pages" role="tabpanel" aria-labelledby="influencer-settings-tab-pages" className={`panel space-y-4 ${activeTab === "pages" ? "" : "hidden"}`}>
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
      <section id="influencer-settings-panel-templates" role="tabpanel" aria-labelledby="influencer-settings-tab-templates" className={`panel space-y-4 ${activeTab === "templates" ? "" : "hidden"}`}>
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
      <section id="influencer-settings-panel-captions" role="tabpanel" aria-labelledby="influencer-settings-tab-captions" className={`panel space-y-4 ${activeTab === "captions" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Caption styles</h2>
        <p className="text-sm text-muted">
          The AI picks each video template&apos;s caption font, colours and stroke by default. Change
          any of them per template — your choice wins for this influencer.
        </p>
        <CaptionStylesPanel influencerId={influencerId} />
      </section>
      <section id="influencer-settings-panel-schedule" role="tabpanel" aria-labelledby="influencer-settings-tab-schedule" className={`panel space-y-4 ${activeTab === "schedule" ? "" : "hidden"}`}>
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
            {busy === "Ingest" ? "Fetching…" : "Fetch topics from feeds now"}
          </button>
        </div>
      </section>
      <section id="influencer-settings-panel-screenshot" role="tabpanel" aria-labelledby="influencer-settings-tab-screenshot" className={`panel space-y-4 ${activeTab === "screenshot" ? "" : "hidden"}`}>
        <h2 className="font-semibold">Screenshot post</h2>
        <p className="text-sm text-muted">
          Snapshot a post or a comment from a public URL and repost it with your own caption. The
          caption passes a quality check first — a failing caption is held and nothing is captured. The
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
