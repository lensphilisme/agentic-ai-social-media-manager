"use client";

import { useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiPatchJson, apiPostJson } from "@/lib/api";
import { CaptionStylesPanel } from "@/components/CaptionStylesPanel";
import { EditorTabBar } from "@/components/EditorTabBar";
export { EditorTabBar } from "@/components/EditorTabBar";
import { useTemplateCatalog } from "@/lib/template-catalog";
import { useUrlState } from "@/lib/url-state";
import dynamic from "next/dynamic";
import { CardGridSkeleton } from "@/components/Skeleton";

// Wave 21: picker UI loads when its wizard step/editor section opens.
const TemplatePicker = dynamic(
  () => import("@/components/TemplatePicker").then((m) => m.TemplatePicker),
  { loading: () => <TemplatePickerLoading /> },
);
function TemplatePickerLoading() {
  const [locale] = useLocale();
  return <CardGridSkeleton label={td(locale, "loadingTemplates", "Loading templates…")} cards={4} />;
}

import { useConfirm } from "@/components/FormKitConfirm";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };

// Wave 112: tab labels localize at render (td keys); ids stay stable
// for ?section= deep links.
const SUB_TABS = [
  { id: "identity", labelKey: "identityWord", labelEn: "Identity" },
  { id: "pages", labelKey: "pagesWord", labelEn: "Pages" },
  { id: "templates", labelKey: "templatesWord", labelEn: "Templates" },
  { id: "captions", labelKey: "captionStyles", labelEn: "Caption styles" },
  { id: "schedule", labelKey: "scheduleTopics", labelEn: "Schedule & topics" },
  { id: "screenshot", labelKey: "screenshotPost", labelEn: "Screenshot post" },
] as const;

type SubTabId = (typeof SUB_TABS)[number]["id"];

const DETAIL_TABS = [
  { id: "settings", labelKey: "tabSettings", labelEn: "Settings" },
  { id: "runs", labelKey: "recentRuns", labelEn: "Recent runs" },
  { id: "assets", labelKey: "tabAdaptedAssets", labelEn: "Adapted assets" },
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
  // Wave 60: ?tab=settings|runs|assets deep link + Back/Forward.
  const [locale] = useLocale();
  const [active, setActive] = useUrlState(
    "tab", DETAIL_TABS.map((t) => t.id), "settings");
  return (
    <div className="space-y-5">
      <EditorTabBar tabs={DETAIL_TABS.map((t) => ({ id: t.id, label: td(locale, t.labelKey, t.labelEn) }))} active={active} onChange={(id) => setActive(id as (typeof DETAIL_TABS)[number]["id"])} label={td(locale, "influencerSections", "Influencer sections")} idPrefix="influencer-detail" />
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

const STATUS_LABEL: Record<string, [string, string]> = {
  active: ["statusRunning", "Running"],
  paused: ["statusPaused", "Paused"],
  inactive: ["statusOff", "Off"],
};

export function InfluencerEditor({
  influencerId,
  pages,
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
  const [locale] = useLocale();
  const [status, setStatus] = useState(identity.status);
  const personaText = (key: string) =>
    typeof identity.persona?.[key] === "string" ? (identity.persona[key] as string) : "";
  const [name, setName] = useState(identity.name);
  const [handle, setHandle] = useState(personaText("username"));
  const [adjectives, setAdjectives] = useState(
    Array.isArray(identity.persona?.adjectives)
      ? (identity.persona.adjectives as unknown[]).filter((a): a is string => typeof a === "string").join(", ")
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
  const { families: templateFamilies, catalogError, retryCatalog } = useTemplateCatalog();
  const [frequency, setFrequency] = useState(postingFrequency);
  const [instagramCrosspost, setInstagramCrosspost] = useState(instagramCrosspostEnabled === true);
  const [url, setUrl] = useState("");
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  // Wave 60: editor sub-sections live in ?section= so they compose
  // with the detail page's ?tab= (e.g. ?tab=settings&section=pages).
  const [activeTab, setActiveTab] = useUrlState<SubTabId>(
    "section", SUB_TABS.map((t) => t.id), "identity");
  const { ask, confirmElement } = useConfirm();

  // Wave 112: busy is a stable id (button labels compare against it);
  // the notice label is the localized section name.
  async function run(id: string, label: string, fn: () => Promise<unknown>) {
    setBusy(id);
    setError("");
    setNotice("");
    try {
      await fn();
      setNotice(td(locale, "savedNamed", "{label} saved.", { label }));
    } catch (e) {
      setError(e instanceof Error ? e.message : td(locale, "failedNamed", "{label} failed", { label }));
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
      ? (identity.persona.adjectives as unknown[]).filter((a): a is string => typeof a === "string").join(", ") : "");

  async function saveIdentity() {
    if (!name.trim()) {
      setNameError(td(locale, "giveInfluencerName", "Give the influencer a name."));
      return;
    }
    setNameError("");
    await run("identity", td(locale, "identityWord", "Identity"), async () => {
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

  function toggleStatus() {
    const next = status === "active" ? "paused" : "active";
    if (next === "active") {
      ask({
        title: td(locale, "startThisInfluencerQ", "Start this influencer?"),
        body: td(locale, "startThisInfluencerBody", "It will create and post on its schedule using its pages, templates and daily limits."),
        confirmLabel: td(locale, "startInfluencer", "Start influencer"),
        onConfirm: () => void applyToggleStatus(next),
      });
      return;
    }
    void applyToggleStatus(next);
  }

  async function applyToggleStatus(next: string) {
    await run(next === "active" ? "starting" : "pausing", next === "active" ? td(locale, "startedRunning", "Started — now running") : td(locale, "statusPaused", "Paused"), async () => {
      const updated: unknown = await apiPatchJson(`/influencers/${influencerId}`, { status: next });
      // Wave 69: only a real status string overrides the requested
      // one — an object status must never render as a child.
      setStatus(
        typeof updated === "object" && updated !== null
          && typeof (updated as { status?: unknown }).status === "string"
          ? (updated as { status: string }).status.slice(0, 50)
          : next);
      router.refresh();
    });
  }

  function toggle<T>(list: T[], value: T, set: (v: T[]) => void) {
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
  }

  return (
    <div className="space-y-5">
      {confirmElement}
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
      <section className="panel flex flex-wrap items-center justify-between gap-3" aria-label={td(locale, "influencerOnOff", "Influencer on/off")}>
        <div className="min-w-0">
          <p className="text-sm font-medium">
            {STATUS_LABEL[status] ? td(locale, STATUS_LABEL[status][0], STATUS_LABEL[status][1]) : status}
            {status === "active"
              ? td(locale, "runningScheduleNote", " — creating and posting on its schedule.")
              : td(locale, "pausedKeptNote", " — not creating or posting. Its pages, templates and drafts are kept.")}
          </p>
          {status !== "active" ? (
            <p className="mt-1 text-xs text-muted">{td(locale, "startNeedsNote", "Starting needs a connected Page, a daily limit above zero, and an AI provider set up in Account.")}</p>
          ) : null}
        </div>
        <button
          type="button"
          className={status === "active" ? "action" : "action action-primary"}
          disabled={busy !== ""}
          onClick={toggleStatus}
        >
          {busy === "starting" ? td(locale, "startingWord", "Starting…") : busy === "pausing" ? td(locale, "pausingWord", "Pausing…") : status === "active" ? td(locale, "pauseInfluencer", "Pause influencer") : td(locale, "startInfluencer", "Start influencer")}
        </button>
      </section>
      <EditorTabBar
        tabs={SUB_TABS.map((t) => ({ id: t.id, label: td(locale, t.labelKey, t.labelEn) }))}
        active={activeTab}
        onChange={(id) => setActiveTab(id as SubTabId)}
        label={td(locale, "influencerSettings", "Influencer settings")}
        idPrefix="influencer-settings"
      />
      {/* All sections stay mounted (hidden when inactive) so switching
          sub-tabs never discards unsaved edits; each keeps its own save. */}
      <section id="influencer-settings-panel-identity" role="tabpanel" aria-labelledby="influencer-settings-tab-identity" className={`panel space-y-4 ${activeTab === "identity" ? "" : "hidden"}`}>
        <h2 className="font-semibold">{td(locale, "identityWord", "Identity")}</h2>
        <p className="text-sm text-muted">{td(locale, "identityIntro", "Who this influencer is. Changes apply to new posts; posts already published stay as they are.")}</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-sm">
            {td(locale, "nameWord", "Name")}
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
            {td(locale, "handleWord", "Handle")}
            <input className="field mt-1" value={handle} onChange={(e) => setHandle(e.target.value)} placeholder="@anna" />
          </label>
          <label className="block text-sm">
            {td(locale, "nicheWord", "Niche")}
            <input className="field mt-1" value={niche} onChange={(e) => setNiche(e.target.value)} placeholder={td(locale, "nichePh", "e.g. science, finance — or leave blank")} />
            <span className="mt-1 block text-xs text-muted">{td(locale, "nicheBankNote", "A niche from the bank sets pacing and caption style. Blank means the general defaults.")}</span>
          </label>
          <label className="block text-sm">
            {td(locale, "traitsComma", "Personality traits (comma-separated)")}
            <input className="field mt-1" value={adjectives} onChange={(e) => setAdjectives(e.target.value)} placeholder={td(locale, "traitsPh", "witty, warm, direct")} />
          </label>
          <label className="block text-sm">
            {td(locale, "personalityWord", "Personality")}
            <input className="field mt-1" value={personality} onChange={(e) => setPersonality(e.target.value)} placeholder={td(locale, "personalityPh", "e.g. bold and funny")} />
          </label>
          <label className="block text-sm">
            {td(locale, "toneLabel", "Tone")}
            <input className="field mt-1" value={tone} onChange={(e) => setTone(e.target.value)} placeholder={td(locale, "tonePh", "e.g. short and punchy")} />
          </label>
          <label className="block text-sm sm:col-span-2">
            {td(locale, "writingStyle", "Writing style")}
            <input className="field mt-1" value={writingStyle} onChange={(e) => setWritingStyle(e.target.value)} placeholder={td(locale, "writingStylePh", "e.g. one idea per post, ends with a question")} />
          </label>
          <label className="block text-sm sm:col-span-2">
            {td(locale, "descriptionWord", "Description")}
            <textarea className="field mt-1" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className="action action-primary" disabled={busy !== "" || !identityDirty} onClick={() => void saveIdentity()}>
            {busy === "identity" ? td(locale, "saving", "Saving…") : td(locale, "saveIdentity", "Save identity")}
          </button>
          {identityDirty ? <span role="status" className="text-sm font-medium text-warning">{td(locale, "unsavedChanges", "Unsaved changes")}</span> : null}
        </div>
      </section>
      <section id="influencer-settings-panel-pages" role="tabpanel" aria-labelledby="influencer-settings-tab-pages" className={`panel space-y-4 ${activeTab === "pages" ? "" : "hidden"}`}>
        <h2 className="font-semibold">{td(locale, "pagesItFeeds", "Pages it feeds")}</h2>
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
            onClick={() => void run("pages", td(locale, "pagesWord", "Pages"), () => apiPostJson(`/influencers/${influencerId}/pages`, { page_ids: pageIds }))}
          >
            {busy === "pages" ? td(locale, "saving", "Saving…") : td(locale, "savePages", "Save pages")}
          </button>
        </div>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" checked={instagramCrosspost} onChange={(e) => setInstagramCrosspost(e.target.checked)} />
          {td(locale, "igCrosspostFeed", "Cross-post feed posts to the linked Instagram account")}
        </label>
        {instagramCrosspostEnabled == null ? (
          <p className="text-xs text-muted">{td(locale, "igCrosspostNeverChosen", "Never chosen for this existing influencer, so it is off until you turn it on and save. New influencers start with it on.")}</p>
        ) : null}
        <button
          className="action"
          disabled={busy !== ""}
          onClick={() => void run("ig", td(locale, "igCrosspostLabel", "Instagram cross-post"), () => apiPatchJson(`/influencers/${influencerId}`, { instagram_crosspost_enabled: instagramCrosspost }))}
        >
          {busy === "ig" ? td(locale, "saving", "Saving…") : td(locale, "saveIgSetting", "Save Instagram setting")}
        </button>
      </section>
      <section id="influencer-settings-panel-templates" role="tabpanel" aria-labelledby="influencer-settings-tab-templates" className={`panel space-y-4 ${activeTab === "templates" ? "" : "hidden"}`}>
        <h2 className="font-semibold">{td(locale, "preferredTemplates", "Preferred templates")}</h2>
        <p className="text-sm text-muted">{td(locale, "preferredTemplatesHelp", "Pick the templates this influencer may use — quote/image, carousel, video, motion and story. Leave a family empty for its defaults.")}</p>
        <TemplatePicker
          families={templateFamilies}
          catalogError={catalogError}
          retryCatalog={retryCatalog}
          selected={templateIds}
          onChange={setTemplateIds}
        />
        <button
          className="action"
          disabled={busy !== ""}
          onClick={() => void run("templates", td(locale, "templatesWord", "Templates"), () => apiPostJson(`/influencers/${influencerId}/templates`, { preferred_templates: templateIds }))}
        >
          {busy === "templates" ? td(locale, "saving", "Saving…") : td(locale, "saveTemplates", "Save templates")}
        </button>
      </section>
      <section id="influencer-settings-panel-captions" role="tabpanel" aria-labelledby="influencer-settings-tab-captions" className={`panel space-y-4 ${activeTab === "captions" ? "" : "hidden"}`}>
        <h2 className="font-semibold">{td(locale, "captionStyles", "Caption styles")}</h2>
        <p className="text-sm text-muted">{td(locale, "captionStylesHelp", "The AI picks each video template's caption font, colours and stroke by default. Change any of them per template — your choice wins for this influencer.")}</p>
        <CaptionStylesPanel influencerId={influencerId} />
      </section>
      <section id="influencer-settings-panel-schedule" role="tabpanel" aria-labelledby="influencer-settings-tab-schedule" className={`panel space-y-4 ${activeTab === "schedule" ? "" : "hidden"}`}>
        <h2 className="font-semibold">{td(locale, "scheduleTopics", "Schedule & topics")}</h2>
        <label className="block text-sm">
          {td(locale, "postsPerDay", "Posts per day")}
          <input className="field mt-1" type="number" min={1} max={48} value={frequency} onChange={(e) => setFrequency(Number(e.target.value))} />
        </label>
        <div className="flex flex-wrap gap-3">
          <button
            className="action"
            disabled={busy !== ""}
            onClick={() => void run("schedule", td(locale, "scheduleNoun", "Schedule"), () => apiPostJson(`/influencers/${influencerId}/schedule`, { posting_frequency: frequency }))}
          >
            {busy === "schedule" ? td(locale, "saving", "Saving…") : td(locale, "saveSchedule", "Save schedule")}
          </button>
          <button
            className="action"
            disabled={busy !== ""}
            onClick={() => void run("ingest", td(locale, "ingestWord", "Ingest"), () => apiPostJson(`/influencers/${influencerId}/ingest`, {}))}
          >
            {busy === "ingest" ? td(locale, "fetchingWord", "Fetching…") : td(locale, "fetchTopicsNow", "Fetch topics from feeds now")}
          </button>
        </div>
      </section>
      <section id="influencer-settings-panel-screenshot" role="tabpanel" aria-labelledby="influencer-settings-tab-screenshot" className={`panel space-y-4 ${activeTab === "screenshot" ? "" : "hidden"}`}>
        <h2 className="font-semibold">{td(locale, "screenshotPost", "Screenshot post")}</h2>
        <p className="text-sm text-muted">{td(locale, "screenshotHelp", "Snapshot a post or a comment from a public URL and repost it with your own caption. The caption passes a quality check first — a failing caption is held and nothing is captured. The snapshot goes only to channels that accept image posts or stories.")}</p>
        <label className="block text-sm">
          {td(locale, "postCommentUrl", "Post or comment URL")}
          <input className="field mt-1" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/post/123" />
        </label>
        <label className="block text-sm">
          {td(locale, "yourCaption", "Your caption")}
          <textarea className="field mt-1" rows={3} value={caption} onChange={(e) => setCaption(e.target.value)} />
        </label>
        <button
          className="action action-primary"
          disabled={busy !== "" || !url.trim() || !caption.trim()}
          onClick={() => void run("screenshot", td(locale, "screenshotWord", "Screenshot"), () => apiPostJson(`/influencers/${influencerId}/screenshot`, { url: url.trim(), caption: caption.trim() }))}
        >
          {busy === "screenshot" ? td(locale, "capturingWord", "Capturing…") : td(locale, "captureScreenshotPost", "Capture & create screenshot post")}
        </button>
      </section>
    </div>
  );
}
