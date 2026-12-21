"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson } from "@/lib/api";
import { PageMultiSelect, type SelectablePage } from "@/components/PageMultiSelect";
import {
  deriveTemplateCompat,
  legacySelectionFromMix,
  useTemplateCatalog,
} from "@/lib/template-catalog";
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

import type { ManagedAgent } from "@/lib/agent-types";
import { EditorTabBar } from "@/components/EditorTabBar";
import { DraftBanner, SearchableSelect, useAutosaveDraft } from "@/components/FormKit";
import { timeZoneOptions } from "@/lib/form-utils";
import { useUrlState } from "@/lib/url-state";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

type TextKey = "name" | "description" | "personality" | "tone" | "writing_style" | "instructions" | "hashtags_strategy" | "engagement_style";
type NumberKey = "posting_frequency" | "max_replies_per_hour" | "max_likes_per_hour" | "hashtags_per_post" | "pin_min_like_count" | "pin_top_n" | "story_delay_seconds" | "recent_headlines_days";
type BoolKey = "auto_reply_enabled" | "autolike_enabled" | "like_comments_enabled" | "pin_enabled" | "story_enabled" | "story_share_all_posts" | "instagram_crosspost_enabled" | "dm_automation_enabled";

const TABS = [
  { id: "identity", label: "Identity & writing" },
  { id: "schedule", label: "Posting schedule" },
  { id: "mix", label: "Content mix" },
  { id: "templates", label: "Templates" },
  { id: "review", label: "Review & engagement" },
  { id: "hashtags", label: "Hashtags & Stories" },
  { id: "advanced", label: "Advanced template weights" },
] as const;

type TabId = (typeof TABS)[number]["id"];

export function AgentEditor({ agent }: { agent: ManagedAgent }) {
  const [locale] = useLocale();
  const [draft, setDraft] = useState(() => ({ ...agent, instagram_crosspost_enabled: agent.instagram_crosspost_enabled === true, content_mix: Object.keys(agent.content_mix).length ? agent.content_mix : { meme: 40, educational: 30, news: 20, community: 10, story: 0 } }));
  const [zone, setZone] = useState(String(agent.posting_schedule?.timezone || ""));
  const [scheduleType, setScheduleType] = useState(String(agent.posting_schedule?.type || "frequency"));
  const [bestTime, setBestTime] = useState<{ sufficient: boolean; reason: string | null; posts_analyzed: number; suggestions: { weekday_label: string; hour: number; posts: number }[] } | null>(null);
  const [times, setTimes] = useState(Array.isArray(agent.posting_schedule?.times) ? agent.posting_schedule.times.join(", ") : "09:00, 13:00, 17:00");
  const [forbidden, setForbidden] = useState(Array.isArray(agent.guardrails?.forbidden_words) ? agent.guardrails.forbidden_words.join(", ") : "");
  const [domains, setDomains] = useState(Array.isArray(agent.guardrails?.allow_domains) ? agent.guardrails.allow_domains.join(", ") : "");
  const [advanced, setAdvanced] = useState(JSON.stringify({ template_mix: agent.template_mix, quote_template_mix: agent.quote_template_mix || {} }, null, 2));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Wave 60: ?tab= deep link + Back/Forward for editor sections.
  const [activeTab, setActiveTab] = useUrlState<TabId>(
    "tab", TABS.map((t) => t.id), "identity");
  const [allPages, setAllPages] = useState<SelectablePage[]>([]);
  const [pagesLoaded, setPagesLoaded] = useState(false);
  const [selectedPageIds, setSelectedPageIds] = useState<number[]>(
    agent.page_ids?.length ? agent.page_ids : [agent.page_id],
  );
  const { families: templateFamilies, catalogError, retryCatalog } = useTemplateCatalog();
  const [preferredTemplates, setPreferredTemplates] = useState<string[]>(
    agent.preferred_templates?.length
      ? [...agent.preferred_templates]
      : legacySelectionFromMix(agent.quote_template_mix),
  );

  // Wave 17 autosave: unsaved edits survive refresh/crash. Only a state
  // that differs from the loaded agent is stored, so a pristine editor
  // never leaves (or offers) a draft.
  const autosaveFields = {
    draft, zone, scheduleType, times, forbidden, domains, advanced,
    selectedPageIds, preferredTemplates,
  };
  const [initialAutosave, setInitialAutosave] = useState(() => JSON.stringify(autosaveFields));
  const autosaveValue = JSON.stringify(autosaveFields);
  const { restored, savedAt, clearDraft, dismissRestored } = useAutosaveDraft(
    `agentic:agent:${agent.id}:draft`,
    autosaveValue === initialAutosave ? "" : autosaveValue,
  );
  const restoreAutosave = () => {
    if (!restored) return;
    try {
      const d = JSON.parse(restored) as Partial<typeof autosaveFields>;
      if (d.draft && typeof d.draft === "object") setDraft(d.draft);
      if (typeof d.zone === "string") setZone(d.zone);
      if (typeof d.scheduleType === "string") setScheduleType(d.scheduleType);
      if (typeof d.times === "string") setTimes(d.times);
      if (typeof d.forbidden === "string") setForbidden(d.forbidden);
      if (typeof d.domains === "string") setDomains(d.domains);
      if (typeof d.advanced === "string") setAdvanced(d.advanced);
      if (Array.isArray(d.selectedPageIds) && d.selectedPageIds.length) setSelectedPageIds(d.selectedPageIds);
      if (Array.isArray(d.preferredTemplates)) setPreferredTemplates(d.preferredTemplates);
    } catch { /* corrupted draft: ignore */ }
    dismissRestored();
  };

  useEffect(() => {
    let mounted = true;
    apiGetJson<SelectablePage[]>("/pages?user_id=1")
      .then((rows) => {
        if (mounted) setAllPages(rows.filter((row) => row.platform === "facebook"));
      })
      .catch(() => {
        if (mounted) setAllPages([]);
      })
      .finally(() => {
        if (mounted) setPagesLoaded(true);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (scheduleType !== "auto") return;
    let mounted = true;
    const pageId = selectedPageIds[0] ?? agent.page_id;
    apiGetJson<{ sufficient: boolean; reason: string | null; posts_analyzed: number; suggestions: { weekday_label: string; hour: number; posts: number }[] }>(
      "/analytics/best-time?page_id=" + pageId,
    )
      .then((data) => { if (mounted) setBestTime(data); })
      .catch(() => { if (mounted) setBestTime(null); });
    return () => { mounted = false; };
  }, [scheduleType, selectedPageIds, agent.page_id]);

  const textFields = (fields: [TextKey, string, boolean?][]) =>
    fields.map(([key, label, multiline]) => (
      <label className={"block text-sm " + (multiline ? "sm:col-span-2" : "")} key={key}>
        {label}
        {multiline ? (
          <textarea className="field mt-1" rows={3} value={String(draft[key] || "")} onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))} />
        ) : (
          <input className="field mt-1" value={String(draft[key] || "")} onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))} />
        )}
      </label>
    ));
  const numberFields = (fields: [NumberKey, string, number, number][]) =>
    fields.map(([key, label, min, max]) => (
      <label className="block text-sm" key={key}>
        {label}
        <input type="number" min={min} max={max} className="field mt-1" value={Number(draft[key] ?? 0)} onChange={(e) => setDraft((d) => ({ ...d, [key]: Number(e.target.value) }))} />
      </label>
    ));
  const toggles = (fields: [BoolKey, string][]) =>
    fields.map(([key, label]) => (
      <label key={key} className="flex min-h-11 items-center gap-3 text-sm">
        <input type="checkbox" checked={Boolean(draft[key])} onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.checked }))} />
        {label}
      </label>
    ));

  async function save() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (!draft.name.trim()) throw new Error(td(locale, "agentNameRequired", "Agent name is required."));
      if (selectedPageIds.length === 0) throw new Error(td(locale, "selectPageForAgent", "Select at least one Page for this agent to feed."));
      const timezone = zone.trim();
      if (timezone) new Intl.DateTimeFormat(undefined, { timeZone: timezone });
      const zoneOverride = timezone ? { timezone } : {};
      const total = Object.values(draft.content_mix).reduce((sum, x) => sum + Number(x), 0);
      if (total <= 0) throw new Error(td(locale, "weightAboveZero", "At least one content weight must be greater than zero."));
      const customTimes = times.split(",").map((x) => x.trim()).filter(Boolean);
      if (scheduleType === "custom" && (!customTimes.length || customTimes.some((t) => !/^([01]\d|2[0-3]):[0-5]\d$/.test(t)))) throw new Error("Use comma-separated 24-hour times, such as 09:00, 17:30.");
      const extras = JSON.parse(advanced);
      if (!extras || Array.isArray(extras) || typeof extras !== "object") throw new Error("Advanced templates must be a JSON object.");
      const { id: _id, page_id: _page, page_ids: _pages, status: _status, ...editable } = draft;
      void _id;
      void _page;
      void _pages;
      void _status;
      await apiPatchJson("/agents/" + agent.id, {
        ...editable,
        page_ids: selectedPageIds,
        preferred_templates: preferredTemplates,
        template_mix: extras.template_mix,
        quote_template_mix:
          JSON.stringify(extras.quote_template_mix) ===
          JSON.stringify(agent.quote_template_mix || {})
            ? deriveTemplateCompat(preferredTemplates).quote_template_mix
            : extras.quote_template_mix,
        posting_schedule: scheduleType === "custom" ? { type: "custom", ...zoneOverride, times: customTimes } : { type: scheduleType === "auto" ? "auto" : "frequency", ...zoneOverride, posts_per_day: draft.posting_frequency },
        guardrails: { ...draft.guardrails, forbidden_words: forbidden.split(",").map((x) => x.trim()).filter(Boolean), allow_domains: domains.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean) },
      });
      setInitialAutosave(autosaveValue);
      clearDraft();
      setNotice(td(locale, "agentSavedNotice", "Agent configuration saved. Start or pause it from Agents Manager."));
    } catch (e) {
      setError(e instanceof Error ? e.message : td(locale, "couldNotSaveAgent", "Could not save agent"));
    } finally {
      setBusy(false);
    }
  }

  // All six sections stay mounted (hidden when inactive) inside this one
  // form, so tab switches never lose draft edits and the single save
  // payload is unchanged.
  const hidden = (id: TabId) => (activeTab === id ? "" : "hidden");

  return (
    <form
      className="space-y-5 pb-20 md:pb-0"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <p className="text-sm text-muted">{td(locale, "editorIntro", "Editing configuration does not start the agent. Pause an active agent before changing a live strategy.")}</p>
      {restored ? (
        <DraftBanner onRestore={restoreAutosave} onDiscard={clearDraft} />
      ) : savedAt ? (
        <p role="status" className="text-xs text-muted">{td(locale, "autosavedAt", "Unsaved edits autosaved on this device at {time}.", { time: savedAt.toLocaleTimeString(locale) })}</p>
      ) : null}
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
      <EditorTabBar tabs={TABS.map((tab) => ({ ...tab, label: tab.id === "identity" ? td(locale, "tabIdentity", "Identity & writing") : tab.id === "schedule" ? td(locale, "tabSchedule", "Posting schedule") : tab.id === "mix" ? td(locale, "tabMix", "Content mix") : tab.id === "templates" ? td(locale, "tabTemplates", "Templates") : tab.id === "review" ? td(locale, "tabReview", "Review & engagement") : tab.id === "hashtags" ? td(locale, "tabHashtags", "Hashtags & Stories") : td(locale, "tabAdvanced", "Advanced template weights") }))} active={activeTab} onChange={(id) => setActiveTab(id as TabId)} label={td(locale, "agentConfig", "Agent configuration")} idPrefix="agent-config" />
      <section id="agent-config-panel-identity" role="tabpanel" aria-labelledby="agent-config-tab-identity" className={`panel space-y-4 ${hidden("identity")}`}>
        <h2 className="font-semibold">{td(locale, "tabIdentity", "Identity & writing")}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {textFields([
            ["name", td(locale, "agentName", "Agent name")],
            ["description", td(locale, "descriptionWord", "Description")],
            ["personality", td(locale, "personalityWord", "Personality")],
            ["tone", td(locale, "toneWord", "Tone")],
            ["writing_style", td(locale, "writingStyle", "Writing style"), true],
            ["instructions", td(locale, "writingInstructions", "Writing instructions"), true],
          ])}
        </div>
        <label className="block text-sm">
          {td(locale, "captionLanguage", "Caption language")}
          <select className="field mt-1 min-h-11" value={draft.caption_language || "en"}
            onChange={(e) => setDraft((d) => ({ ...d, caption_language: e.target.value }))}>
            <option value="en">English</option>
            <option value="es">Español (Spanish)</option>
            <option value="ht">Kreyòl ayisyen (Haitian Creole)</option>
            <option value="fr">Français (French)</option>
            <option value="pt">Português (Portuguese)</option>
          </select>
          <span className="mt-1 block text-xs text-muted">{td(locale, "captionLanguageHelp", "Generated captions, posts and replies are written in this language, and burned-in video captions are transcribed in it. A Page can override it on the Pages screen.")}</span>
        </label>
        <div>
          <h3 className="text-sm font-medium">{td(locale, "pagesAgentFeeds", "Pages this agent feeds")}</h3>
          <p className="mb-2 text-xs text-muted">{td(locale, "pagesAgentFeedsHelp", "Pick every Page this agent should post to. The first selected is the primary page.")}</p>
          {!pagesLoaded ? (
            <p className="rounded-xl border border-stroke bg-inset px-3 py-3 text-sm text-muted">{td(locale, "loadingPages", "Loading pages…")}</p>
          ) : allPages.length ? (
            <PageMultiSelect pages={allPages} selected={selectedPageIds} onChange={setSelectedPageIds} />
          ) : (
            <p className="text-sm text-muted">
              {td(locale, "noPageConnected", "No Facebook Page is connected yet.")} <Link href="/pages/connect" className="underline">{td(locale, "connectAPage", "Connect a Page")}</Link>
            </p>
          )}
        </div>
      </section>
      <section id="agent-config-panel-schedule" role="tabpanel" aria-labelledby="agent-config-tab-schedule" className={`panel space-y-4 ${hidden("schedule")}`}>
        <h2 className="font-semibold">{td(locale, "tabSchedule", "Posting schedule")}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {numberFields([["posting_frequency", td(locale, "postsPerDay", "Posts per day"), 1, 48]])}
          <SearchableSelect label={td(locale, "timezoneWord", "Timezone")} value={zone}
            allowEmptyLabel={td(locale, "useAccountTimezone", "Use account timezone")}
            placeholder={td(locale, "searchTimezonesPh", "Type to search timezones…")}
            options={timeZoneOptions()}
            onChange={setZone} />
          <label className="block text-sm">
            {td(locale, "scheduleType", "Schedule type")}
            <select className="field mt-1" value={scheduleType} onChange={(e) => setScheduleType(e.target.value)}>
              <option value="frequency">{td(locale, "scheduleSpread", "Spread across the day (default times)")}</option>
              <option value="auto">{td(locale, "scheduleAuto", "Auto — best time from this Page's own results")}</option>
              <option value="custom">{td(locale, "scheduleCustom", "Specific local times")}</option>
            </select>
          </label>
          {scheduleType === "custom" ? (
            <label className="block text-sm">
              {td(locale, "localPublishingTimes", "Local publishing times")}
              <input className="field mt-1" value={times} onChange={(e) => setTimes(e.target.value)} placeholder="09:00, 17:30" />
            </label>
          ) : null}
        </div>
        {scheduleType === "auto" ? (
          <p className="text-sm text-muted" role="status">
            {bestTime === null
              ? "Checking this Page's measured posts for a best time…"
              : bestTime.sufficient && bestTime.suggestions.length
                ? `Basis: best time from this Page's own ${bestTime.posts_analyzed} measured posts — strongest slot ${bestTime.suggestions[0].weekday_label} ${String(bestTime.suggestions[0].hour).padStart(2, "0")}:00 (${bestTime.suggestions[0].posts} posts). Daily slots use your proven best hours; any extra daily slots fall back to default times.`
                : `Basis: default times for now. ${bestTime.reason || "Not enough measured posts yet to prove a best time, so no best time is claimed."} Auto switches to your proven best hours once enough posts are measured.`}
          </p>
        ) : null}
        <p className="text-xs text-muted">{td(locale, "timezoneHelp", "Leave the timezone blank to follow your account timezone. Recurring schedules account for daylight-saving changes.")}</p>
      </section>
      <section id="agent-config-panel-mix" role="tabpanel" aria-labelledby="agent-config-tab-mix" className={`panel space-y-4 ${hidden("mix")}`}>
        <h2 className="font-semibold">{td(locale, "tabMix", "Content mix")}</h2>
        <p className="text-sm text-muted">{td(locale, "mixHelp", "Relative weights control the format mix. They do not need to total 100.")}</p>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {Object.entries(draft.content_mix).map(([key, value]) => (
            <label key={key} className="text-sm capitalize">
              {key.replaceAll("_", " ")}
              <input
                className="field mt-1"
                type="number"
                min="0"
                max="10000"
                value={value}
                onChange={(e) => setDraft((d) => ({ ...d, content_mix: { ...d.content_mix, [key]: Number(e.target.value) } }))}
              />
            </label>
          ))}
        </div>
      </section>
      <section id="agent-config-panel-review" role="tabpanel" aria-labelledby="agent-config-tab-review" className={`panel space-y-4 ${hidden("review")}`}>
        <h2 className="font-semibold">{td(locale, "tabReview", "Review & engagement")}</h2>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input
            type="checkbox"
            checked={Boolean(draft.guardrails.preview_mode)}
            onChange={(e) => setDraft((d) => ({ ...d, guardrails: { ...d.guardrails, preview_mode: e.target.checked } }))}
          />
          {td(locale, "requireApproval", "Require approval before publishing")}
        </label>
        {!draft.guardrails.preview_mode ? <p className="text-sm text-warning">{td(locale, "autoPublishWarning", "Automatic publishing is enabled. The agent can publish generated content after it starts.")}</p> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          {toggles([
            ["auto_reply_enabled", td(locale, "toggleAutoReply", "Automatically reply to comments")],
            ["autolike_enabled", td(locale, "toggleAutolike", "Automatically like relevant comments")],
            ["like_comments_enabled", td(locale, "toggleAllowLikes", "Allow comment likes")],
            ["pin_enabled", td(locale, "togglePin", "Automatically pin top comments")],
            ["dm_automation_enabled", td(locale, "toggleDm", "Comment-to-DM keyword automation (needs Meta messaging permission — see Growth)")],
          ])}
          {numberFields([
            ["max_replies_per_hour", td(locale, "maxRepliesHour", "Maximum replies per hour"), 0, 300],
            ["max_likes_per_hour", td(locale, "maxLikesHour", "Maximum likes per hour"), 0, 1000],
            ["pin_min_like_count", td(locale, "pinMinLikes", "Minimum likes before pinning"), 0, 1000000],
          ])}
          {textFields([["engagement_style", td(locale, "replyStyle", "Reply and engagement style"), true]])}
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm">
            {td(locale, "forbiddenWords", "Forbidden words (comma-separated)")}
            <textarea className="field mt-1" rows={3} value={forbidden} onChange={(e) => setForbidden(e.target.value)} />
          </label>
          <label className="text-sm">
            {td(locale, "allowedDomains", "Allowed link domains (comma-separated)")}
            <textarea className="field mt-1" rows={3} value={domains} onChange={(e) => setDomains(e.target.value)} />
          </label>
        </div>
      </section>
      <section id="agent-config-panel-hashtags" role="tabpanel" aria-labelledby="agent-config-tab-hashtags" className={`panel space-y-4 ${hidden("hashtags")}`}>
        <h2 className="font-semibold">{td(locale, "tabHashtags", "Hashtags & Stories")}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {textFields([["hashtags_strategy", td(locale, "hashtagStrategy", "Hashtag strategy")]])}
          {numberFields([
            ["hashtags_per_post", td(locale, "hashtagsPerPost", "Hashtags per post"), 0, 30],
            ["recent_headlines_days", td(locale, "avoidHeadlinesDays", "Avoid repeated headlines for days"), 1, 30],
          ])}
          <label className="text-sm">
            {td(locale, "permanentHashtags", "Permanent hashtags")}
            <input className="field mt-1" value={draft.permanent_hashtags.join(" ")} onChange={(e) => setDraft((d) => ({ ...d, permanent_hashtags: e.target.value.split(/[\s,]+/).filter(Boolean) }))} />
          </label>
          <label className="text-sm">
            {td(locale, "hashtagBank", "Hashtag bank")}
            <textarea className="field mt-1" rows={3} value={draft.hashtag_bank.join("\n")} onChange={(e) => setDraft((d) => ({ ...d, hashtag_bank: e.target.value.split(/\r?\n/).filter(Boolean) }))} />
          </label>
          {toggles([
            ["story_enabled", td(locale, "toggleStories", "Enable Stories")],
            ["story_share_all_posts", td(locale, "toggleStoryShare", "Share every feed post to Stories")],
            ["instagram_crosspost_enabled", td(locale, "toggleIgCrosspost", "Cross-post to linked Instagram")],
          ])}
          <p className="text-xs text-muted sm:col-span-2">
            {agent.instagram_crosspost_enabled == null
              ? "Instagram cross-posting was never chosen for this existing agent, so it is off until you turn it on and save. New agents start with it on."
              : "When on, each feed post also publishes to the Instagram account linked to its Page. Instagram captions are capped at 2,200 characters."}
          </p>
          {numberFields([["story_delay_seconds", td(locale, "storyDelay", "Story delay after feed post (seconds)"), 0, 300]])}
          <label className="text-sm">
            {td(locale, "storyAppearance", "Story appearance")}
            <select className="field mt-1 min-h-11" value={draft.story_template || "twitter_dark"} onChange={(e) => setDraft((d) => ({ ...d, story_template: e.target.value }))}>
              {(templateFamilies.find((f) => f.id === "story")?.templates ?? [
                { id: "twitter_dark", name: "Dark card" },
                { id: "twitter_light", name: "Light card" },
                { id: "text_only", name: "Text only" },
              ]).map((t) => (
                <option key={t.id} value={t.id}>{t.name}</option>
              ))}
            </select>
          </label>
        </div>
      </section>
      <section id="agent-config-panel-templates" role="tabpanel" aria-labelledby="agent-config-tab-templates" className={`panel space-y-4 ${hidden("templates")}`}>
        <h2 className="font-semibold">{td(locale, "tabTemplates", "Templates")}</h2>
        <p className="text-sm text-muted">{td(locale, "templatesHelp", "Pick the templates this agent may use — quote/image, carousel, video, motion and story. Leave a family empty for its defaults.")}</p>
        <TemplatePicker
          families={templateFamilies}
          catalogError={catalogError}
          retryCatalog={retryCatalog}
          selected={preferredTemplates}
          onChange={setPreferredTemplates}
        />
      </section>
      <section id="agent-config-panel-advanced" role="tabpanel" aria-labelledby="agent-config-tab-advanced" className={`panel space-y-4 ${hidden("advanced")}`}>
        <h2 className="font-semibold">{td(locale, "tabAdvanced", "Advanced template weights")}</h2>
        <p className="text-sm text-muted">{td(locale, "advancedHelp", "Existing template choices are preserved. Edit these weights only when you need precise template selection.")}</p>
        <label className="block text-sm">
          {td(locale, "templateConfig", "Template configuration")}
          <textarea className="field mt-1 font-mono text-xs" rows={10} value={advanced} onChange={(e) => setAdvanced(e.target.value)} />
        </label>
      </section>
      <div className="sticky bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.5rem)] z-10 flex gap-2 rounded-xl border border-stroke bg-bar p-2 backdrop-blur md:bottom-3 md:flex-wrap md:gap-3 md:p-3">
        <button className="action action-primary flex-1 px-2 md:flex-none md:px-4" disabled={busy}>
          {busy ? td(locale, "saving", "Saving…") : td(locale, "saveConfiguration", "Save configuration")}
        </button>
        <Link className="action flex-1 px-2 md:flex-none md:px-4" href="/agents">
          {td(locale, "backToAgents", "Back to agents")}
        </Link>
        <Link className="action hidden px-2 min-[560px]:inline-flex md:px-4" href="/account">
          {td(locale, "accountLimitsSecurity", "Account limits & security")}
        </Link>
      </div>
    </form>
  );
}
