"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson } from "@/lib/api";
import { PageMultiSelect, type SelectablePage } from "@/components/PageMultiSelect";
import {
  TemplatePicker,
  deriveTemplateCompat,
  legacySelectionFromMix,
  useTemplateCatalog,
} from "@/components/TemplatePicker";
import type { ManagedAgent } from "@/lib/agent-types";
import { EditorTabBar } from "@/components/InfluencerEditor";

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
  const [activeTab, setActiveTab] = useState<TabId>("identity");
  const [allPages, setAllPages] = useState<SelectablePage[]>([]);
  const [pagesLoaded, setPagesLoaded] = useState(false);
  const [selectedPageIds, setSelectedPageIds] = useState<number[]>(
    agent.page_ids?.length ? agent.page_ids : [agent.page_id],
  );
  const { families: templateFamilies, catalogError } = useTemplateCatalog();
  const [preferredTemplates, setPreferredTemplates] = useState<string[]>(
    agent.preferred_templates?.length
      ? [...agent.preferred_templates]
      : legacySelectionFromMix(agent.quote_template_mix),
  );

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
      if (!draft.name.trim()) throw new Error("Agent name is required.");
      if (selectedPageIds.length === 0) throw new Error("Select at least one Page for this agent to feed.");
      const timezone = zone.trim();
      if (timezone) new Intl.DateTimeFormat(undefined, { timeZone: timezone });
      const zoneOverride = timezone ? { timezone } : {};
      const total = Object.values(draft.content_mix).reduce((sum, x) => sum + Number(x), 0);
      if (total <= 0) throw new Error("At least one content weight must be greater than zero.");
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
      setNotice("Agent configuration saved. Start or pause it from Agents Manager.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save agent");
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
      <p className="text-sm text-muted">Editing configuration does not start the agent. Pause an active agent before changing a live strategy.</p>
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
      <EditorTabBar tabs={TABS} active={activeTab} onChange={(id) => setActiveTab(id as TabId)} label="Agent configuration" idPrefix="agent-config" />
      <section id="agent-config-panel-identity" role="tabpanel" aria-labelledby="agent-config-tab-identity" className={`panel space-y-4 ${hidden("identity")}`}>
        <h2 className="font-semibold">Identity &amp; writing</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {textFields([
            ["name", "Agent name"],
            ["description", "Description"],
            ["personality", "Personality"],
            ["tone", "Tone"],
            ["writing_style", "Writing style", true],
            ["instructions", "Writing instructions", true],
          ])}
        </div>
        <label className="block text-sm">
          Caption language
          <select className="field mt-1 min-h-11" value={draft.caption_language || "en"}
            onChange={(e) => setDraft((d) => ({ ...d, caption_language: e.target.value }))}>
            <option value="en">English</option>
            <option value="es">Español (Spanish)</option>
            <option value="ht">Kreyòl ayisyen (Haitian Creole)</option>
            <option value="fr">Français (French)</option>
            <option value="pt">Português (Portuguese)</option>
          </select>
          <span className="mt-1 block text-xs text-muted">Generated captions, posts and replies are written in this language, and burned-in video captions are transcribed in it. A Page can override it on the Pages screen.</span>
        </label>
        <div>
          <h3 className="text-sm font-medium">Pages this agent feeds</h3>
          <p className="mb-2 text-xs text-muted">
            Pick every Page this agent should post to. The first selected is the primary page.
          </p>
          {!pagesLoaded ? (
            <p className="rounded-xl border border-stroke bg-inset px-3 py-3 text-sm text-muted">Loading pages…</p>
          ) : allPages.length ? (
            <PageMultiSelect pages={allPages} selected={selectedPageIds} onChange={setSelectedPageIds} />
          ) : (
            <p className="text-sm text-muted">
              No Facebook Page is connected yet. <Link href="/pages/connect" className="underline">Connect a Page</Link>
            </p>
          )}
        </div>
      </section>
      <section id="agent-config-panel-schedule" role="tabpanel" aria-labelledby="agent-config-tab-schedule" className={`panel space-y-4 ${hidden("schedule")}`}>
        <h2 className="font-semibold">Posting schedule</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {numberFields([["posting_frequency", "Posts per day", 1, 48]])}
          <label className="block text-sm">
            Timezone
            <input className="field mt-1" value={zone} onChange={(e) => setZone(e.target.value)} placeholder="Use account timezone" />
          </label>
          <label className="block text-sm">
            Schedule type
            <select className="field mt-1" value={scheduleType} onChange={(e) => setScheduleType(e.target.value)}>
              <option value="frequency">Spread across the day (default times)</option>
              <option value="auto">Auto — best time from this Page&apos;s own results</option>
              <option value="custom">Specific local times</option>
            </select>
          </label>
          {scheduleType === "custom" ? (
            <label className="block text-sm">
              Local publishing times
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
        <p className="text-xs text-muted">Leave the timezone blank to follow your account timezone. Recurring schedules account for daylight-saving changes.</p>
      </section>
      <section id="agent-config-panel-mix" role="tabpanel" aria-labelledby="agent-config-tab-mix" className={`panel space-y-4 ${hidden("mix")}`}>
        <h2 className="font-semibold">Content mix</h2>
        <p className="text-sm text-muted">Relative weights control the format mix. They do not need to total 100.</p>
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
        <h2 className="font-semibold">Review &amp; engagement</h2>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input
            type="checkbox"
            checked={Boolean(draft.guardrails.preview_mode)}
            onChange={(e) => setDraft((d) => ({ ...d, guardrails: { ...d.guardrails, preview_mode: e.target.checked } }))}
          />
          Require approval before publishing
        </label>
        {!draft.guardrails.preview_mode ? <p className="text-sm text-warning">Automatic publishing is enabled. The agent can publish generated content after it starts.</p> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          {toggles([
            ["auto_reply_enabled", "Automatically reply to comments"],
            ["autolike_enabled", "Automatically like relevant comments"],
            ["like_comments_enabled", "Allow comment likes"],
            ["pin_enabled", "Automatically pin top comments"],
            ["dm_automation_enabled", "Comment-to-DM keyword automation (needs Meta messaging permission — see Growth)"],
          ])}
          {numberFields([
            ["max_replies_per_hour", "Maximum replies per hour", 0, 300],
            ["max_likes_per_hour", "Maximum likes per hour", 0, 1000],
            ["pin_min_like_count", "Minimum likes before pinning", 0, 1000000],
          ])}
          {textFields([["engagement_style", "Reply and engagement style", true]])}
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm">
            Forbidden words (comma-separated)
            <textarea className="field mt-1" rows={3} value={forbidden} onChange={(e) => setForbidden(e.target.value)} />
          </label>
          <label className="text-sm">
            Allowed link domains (comma-separated)
            <textarea className="field mt-1" rows={3} value={domains} onChange={(e) => setDomains(e.target.value)} />
          </label>
        </div>
      </section>
      <section id="agent-config-panel-hashtags" role="tabpanel" aria-labelledby="agent-config-tab-hashtags" className={`panel space-y-4 ${hidden("hashtags")}`}>
        <h2 className="font-semibold">Hashtags &amp; Stories</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {textFields([["hashtags_strategy", "Hashtag strategy"]])}
          {numberFields([
            ["hashtags_per_post", "Hashtags per post", 0, 30],
            ["recent_headlines_days", "Avoid repeated headlines for days", 1, 30],
          ])}
          <label className="text-sm">
            Permanent hashtags
            <input className="field mt-1" value={draft.permanent_hashtags.join(" ")} onChange={(e) => setDraft((d) => ({ ...d, permanent_hashtags: e.target.value.split(/[\s,]+/).filter(Boolean) }))} />
          </label>
          <label className="text-sm">
            Hashtag bank
            <textarea className="field mt-1" rows={3} value={draft.hashtag_bank.join("\n")} onChange={(e) => setDraft((d) => ({ ...d, hashtag_bank: e.target.value.split(/\r?\n/).filter(Boolean) }))} />
          </label>
          {toggles([
            ["story_enabled", "Enable Stories"],
            ["story_share_all_posts", "Share every feed post to Stories"],
            ["instagram_crosspost_enabled", "Cross-post to linked Instagram"],
          ])}
          <p className="text-xs text-muted sm:col-span-2">
            {agent.instagram_crosspost_enabled == null
              ? "Instagram cross-posting was never chosen for this existing agent, so it is off until you turn it on and save. New agents start with it on."
              : "When on, each feed post also publishes to the Instagram account linked to its Page. Instagram captions are capped at 2,200 characters."}
          </p>
          {numberFields([["story_delay_seconds", "Story delay after feed post (seconds)", 0, 300]])}
          <label className="text-sm">
            Story appearance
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
        <h2 className="font-semibold">Templates</h2>
        <p className="text-sm text-muted">
          Pick the templates this agent may use — quote/image, carousel, video, motion and story.
          Leave a family empty for its defaults.
        </p>
        <TemplatePicker
          families={templateFamilies}
          catalogError={catalogError}
          selected={preferredTemplates}
          onChange={setPreferredTemplates}
        />
      </section>
      <section id="agent-config-panel-advanced" role="tabpanel" aria-labelledby="agent-config-tab-advanced" className={`panel space-y-4 ${hidden("advanced")}`}>
        <h2 className="font-semibold">Advanced template weights</h2>
        <p className="text-sm text-muted">Existing template choices are preserved. Edit these weights only when you need precise template selection.</p>
        <label className="block text-sm">
          Template configuration
          <textarea className="field mt-1 font-mono text-xs" rows={10} value={advanced} onChange={(e) => setAdvanced(e.target.value)} />
        </label>
      </section>
      <div className="sticky bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.5rem)] z-10 flex gap-2 rounded-xl border border-stroke bg-bar p-2 backdrop-blur md:bottom-3 md:flex-wrap md:gap-3 md:p-3">
        <button className="action action-primary flex-1 px-2 md:flex-none md:px-4" disabled={busy}>
          {busy ? "Saving…" : "Save configuration"}
        </button>
        <Link className="action flex-1 px-2 md:flex-none md:px-4" href="/agents">
          Back to agents
        </Link>
        <Link className="action hidden px-2 min-[560px]:inline-flex md:px-4" href="/account">
          Account limits &amp; security
        </Link>
      </div>
    </form>
  );
}
