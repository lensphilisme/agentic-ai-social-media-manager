"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { PageMultiSelect } from "@/components/PageMultiSelect";
import {
  TemplatePicker,
  deriveTemplateCompat,
  legacySelectionFromMix,
  useTemplateCatalog,
} from "@/components/TemplatePicker";
import { HookLibrary } from "@/components/HookLibrary";
import { TopBar } from "@/components/TopBar";
import { WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import { apiGetJson, apiPostJson } from "@/lib/api";

type PageConn = {
  id: number;
  platform: string;
  page_id: string;
  page_name?: string | null;
  instagram_username?: string | null;
};

type AgentTemplate = {
  id: number;
  name: string;
  description: string;
  personality: string;
  tone: string;
  writing_style: string;
  instructions?: string | null;
  posting_frequency: number;
  content_mix: Record<string, unknown>;
  posting_schedule: Record<string, unknown>;
  hashtags_strategy: string;
  permanent_hashtags: string[];
  hashtag_bank: string[];
  hashtags_per_post: number;
  engagement_style: string;
  auto_reply_enabled: boolean;
  max_replies_per_hour: number;
  autolike_enabled: boolean;
  like_comments_enabled: boolean;
  max_likes_per_hour: number;
  pin_enabled: boolean;
  pin_min_like_count: number;
  pin_top_n: number;
  guardrails: Record<string, unknown>;
  quote_template_mix?: Record<string, unknown>;
  preferred_templates?: string[];
  story_enabled?: boolean;
  story_share_all_posts?: boolean;
  story_delay_seconds?: number;
  story_template?: string;
  recent_headlines_days?: number;
};

const STEPS: WizardStepDef[] = [
  { id: "basics", label: "Basics", hint: "Name, pages, personality and voice." },
  { id: "content", label: "Content", hint: "Templates for every format, plus the content mix." },
  { id: "stories-hashtags", label: "Stories", hint: "Stories and how hashtags are used." },
  { id: "schedule-engagement", label: "Schedule", hint: "When it posts and how it engages." },
  { id: "safety-topics", label: "Safety & topics", hint: "Approval, limits and topic sources." },
  { id: "review", label: "Review", hint: "Check the key choices, then create the agent." },
];

export default function NewAgentPage() {
  const router = useRouter();
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);

  const [pages, setPages] = useState<PageConn[]>([]);
  const [loadingPages, setLoadingPages] = useState(true);
  const [templates, setTemplates] = useState<AgentTemplate[]>([]);
  const [templateId, setTemplateId] = useState<string>("");

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedPageIds, setSelectedPageIds] = useState<number[]>([]);
  const [personality, setPersonality] = useState("bold funny sarcastic");
  const [tone, setTone] = useState("short viral engaging");
  const [writingStyle, setWritingStyle] = useState("punchy, clear, direct");
  const [instructions, setInstructions] = useState(
    "Write like a real person running the page day-to-day. Be natural and varied. No corporate tone. Avoid engagement-bait cliches (comment below / let me know / thoughts?). Keep it skimmable. Replies: match the comment vibe and don't sound like a bot.",
  );
  const [postingFrequency, setPostingFrequency] = useState<number>(3);
  const [autoReplyEnabled, setAutoReplyEnabled] = useState(true);
  const [maxRepliesPerHour, setMaxRepliesPerHour] = useState<number>(15);
  const [autolikeEnabled, setAutolikeEnabled] = useState(true);
  const [likeCommentsEnabled, setLikeCommentsEnabled] = useState(true);
  const [maxLikesPerHour, setMaxLikesPerHour] = useState<number>(60);
  const [pinEnabled, setPinEnabled] = useState(false);
  const [pinMinLikeCount, setPinMinLikeCount] = useState<number>(3);
  const [previewMode, setPreviewMode] = useState(false); // one default: autonomous (approval not required)
  const [captionAutoApply, setCaptionAutoApply] = useState(false); // wave 7 opt-in, default OFF
  const [forbiddenWords, setForbiddenWords] = useState("");
  const [allowDomains, setAllowDomains] = useState("");
  const [rssUrl, setRssUrl] = useState("");
  const [seedTopicsText, setSeedTopicsText] = useState("");

  const [mixMeme, setMixMeme] = useState(40);
  const [mixEducational, setMixEducational] = useState(30);
  const [mixNews, setMixNews] = useState(20);
  const [mixCommunity, setMixCommunity] = useState(10);
  const [mixStory, setMixStory] = useState(0);

  // Feed text posts are always text-only. Twitter Light/Dark are image templates (quote/image + story snapshot).

  const { families: templateFamilies, catalogError } = useTemplateCatalog();
  const [preferredTemplates, setPreferredTemplates] = useState<string[]>([]);

  const [hashtagsStrategy, setHashtagsStrategy] = useState("light");
  const [permanentHashtags, setPermanentHashtags] = useState("");
  const [hashtagBank, setHashtagBank] = useState("");
  const [hashtagsPerPost, setHashtagsPerPost] = useState<number>(4);
  const [engagementStyle, setEngagementStyle] = useState(
    "friendly, quick replies, asks follow-up questions",
  );
  const [storyEnabled, setStoryEnabled] = useState(false);
  const [storyShareAllPosts, setStoryShareAllPosts] = useState(false);
  const [storyDelaySeconds, setStoryDelaySeconds] = useState<number>(20);
  const [storyTemplate, setStoryTemplate] = useState<string>("twitter_dark");
  const [recentHeadlinesDays, setRecentHeadlinesDays] = useState<number>(10);

  const [scheduleType, setScheduleType] = useState<"frequency" | "custom">(
    "frequency",
  );
  const [timezone, setTimezone] = useState("");
  const [customTimes, setCustomTimes] = useState("09:00,13:00,17:00");

  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [errField, setErrField] = useState<"name" | "page" | "mix" | null>(null);
  const errRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!err) return;
    errRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
    // Move focus to the error summary: role="alert" announces it, but
    // focus staying on Next leaves keyboard/SR users hunting for the
    // invalid field. Tab from the summary reaches the step fields.
    errRef.current?.focus({ preventScroll: true });
  }, [err]);

  // Wizard state lives here in the parent, so Back never loses typed input.
  const [step, setStep] = useState(0);
  const [furthest, setFurthest] = useState(0);

  useEffect(() => {
    let mounted = true;
    Promise.all([
      apiGetJson<PageConn[]>(`/pages?user_id=${userId}`),
      apiGetJson<AgentTemplate[]>(`/agents?user_id=${userId}`),
    ])
      .then(([pageData, agentData]) => {
        if (!mounted) return;
        const facebookPages = pageData.filter((page) => page.platform === "facebook");
        setPages(facebookPages);
        setTemplates(agentData);
        if (facebookPages.length) setSelectedPageIds((prev) => (prev.length ? prev : [facebookPages[0].id]));
      })
      .catch((cause: unknown) => {
        if (!mounted) return;
        setPages([]);
        setTemplates([]);
        setErr(cause instanceof Error ? cause.message : "Could not load Page connections.");
      })
      .finally(() => {
        if (!mounted) return;
        setLoadingPages(false);
      });
    return () => {
      mounted = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function applyTemplate(agent: AgentTemplate) {
    // Do not override: name, description, selectedPageIds.
    setPersonality(String(agent.personality || ""));
    setTone(String(agent.tone || ""));
    setWritingStyle(String(agent.writing_style || ""));
    setInstructions(String(agent.instructions || ""));
    setPostingFrequency(Number(agent.posting_frequency ?? 3));

    setAutoReplyEnabled(Boolean(agent.auto_reply_enabled));
    setMaxRepliesPerHour(Number(agent.max_replies_per_hour ?? 15));
    setAutolikeEnabled(Boolean(agent.autolike_enabled));
    setLikeCommentsEnabled(Boolean(agent.like_comments_enabled));
    setMaxLikesPerHour(Number(agent.max_likes_per_hour ?? 60));
    setPinEnabled(Boolean(agent.pin_enabled));
    setPinMinLikeCount(Number(agent.pin_min_like_count ?? 3));

    const g = (agent.guardrails || {}) as Record<string, unknown>;
    setPreviewMode(Boolean((g as { preview_mode?: unknown }).preview_mode ?? false));
    setCaptionAutoApply((g as { caption_ab_auto_apply?: unknown }).caption_ab_auto_apply === true);
    const forbidden = (g as { forbidden_words?: unknown }).forbidden_words;
    const allow = (g as { allow_domains?: unknown }).allow_domains;
    setForbiddenWords(Array.isArray(forbidden) ? forbidden.map((x) => String(x)).join(", ") : "");
    setAllowDomains(Array.isArray(allow) ? allow.map((x) => String(x)).join(", ") : "");

    const mix = (agent.content_mix || {}) as Record<string, unknown>;
    const asNum = (k: string, d: number) => Number(mix[k] ?? d);
    setMixMeme(asNum("meme", 40));
    setMixEducational(asNum("educational", 30));
    setMixNews(asNum("news", 20));
    setMixCommunity(asNum("community", 10));
    setMixStory(asNum("story", 0));

    const sched = (agent.posting_schedule || {}) as Record<string, unknown>;
    const typ = String(sched["type"] ?? "frequency");
    const tz = String(sched["timezone"] ?? "");
    setTimezone(tz);
    if (typ === "custom") {
      setScheduleType("custom");
      const times = Array.isArray(sched["times"]) ? (sched["times"] as unknown[]).map((x) => String(x)) : [];
      setCustomTimes(times.join(","));
    } else {
      setScheduleType("frequency");
    }

    setHashtagsStrategy(String(agent.hashtags_strategy || "light"));
    setPermanentHashtags((agent.permanent_hashtags || []).join(" "));
    setHashtagBank((agent.hashtag_bank || []).join("\n"));
    setHashtagsPerPost(Number(agent.hashtags_per_post ?? 4));
    setEngagementStyle(String(agent.engagement_style || ""));

    const qm = (agent.quote_template_mix || {}) as Record<string, number>;
    setPreferredTemplates(
      agent.preferred_templates?.length
        ? [...agent.preferred_templates]
        : legacySelectionFromMix(qm),
    );

    setStoryEnabled(Boolean(agent.story_enabled ?? false));
    setStoryShareAllPosts(Boolean(agent.story_share_all_posts ?? false));
    setStoryDelaySeconds(Number(agent.story_delay_seconds ?? 20));
    setStoryTemplate(String(agent.story_template || "twitter_dark"));

    setRecentHeadlinesDays(Number(agent.recent_headlines_days ?? 10));
  }

  function goTo(index: number) {
    if (index < 0 || index >= STEPS.length || index > furthest) return;
    setErr(null);
    setStep(index);
  }

  function next() {
    // Per-step validation: block and show the error in-step, do not advance.
    if (step === 0 && !name.trim()) {
      setErrField("name");
      setErr("Agent Name is required.");
      return;
    }
    if (step === 0 && selectedPageIds.length === 0) {
      setErrField("page");
      setErr(
        pages.length
          ? "Select at least one connected Page first."
          : "No Facebook Page is connected yet — connect a Page first, then come back.",
      );
      return;
    }
    if (
      step === 1 &&
      [mixMeme, mixEducational, mixNews, mixCommunity, mixStory].every((weight) => weight === 0)
    ) {
      setErrField("mix");
      setErr("Set at least one content weight above zero.");
      return;
    }
    setErrField(null);
    setErr(null);
    const nextStep = Math.min(step + 1, STEPS.length - 1);
    setFurthest((f) => Math.max(f, nextStep));
    setStep(nextStep);
  }

  function back() {
    if (step > 0) {
      setErr(null);
      setStep(step - 1);
    }
  }

  async function submit() {
    setErr(null);
    if (!name.trim()) {
      setStep(0);
      setErrField("name");
      setErr("Agent Name is required.");
      return;
    }
    if (selectedPageIds.length === 0) {
      setStep(0);
      setErrField("page");
      setErr("Select at least one connected Page first.");
      return;
    }

    const contentMix = {
      meme: mixMeme,
      educational: mixEducational,
      news: mixNews,
      community: mixCommunity,
      story: mixStory,
    };
    if (Object.values(contentMix).every((weight) => weight === 0)) {
      setErr("Set at least one content weight above zero.");
      return;
    }
    const scheduleZone = timezone.trim() ? { timezone: timezone.trim() } : {};

    const postingSchedule =
      scheduleType === "custom"
        ? {
            type: "custom",
            ...scheduleZone,
            times: customTimes
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
          }
        : { type: "frequency", ...scheduleZone, posts_per_day: postingFrequency };

    setSubmitting(true);
    try {
      const created = await apiPostJson<{ id: number }>("/agents", {
        user_id: userId,
        page_ids: selectedPageIds,
        page_id: selectedPageIds[0],
        name,
        description,
        personality,
        tone,
        writing_style: writingStyle,
        instructions: instructions,
        posting_frequency: postingFrequency,
        content_mix: contentMix,
        posting_schedule: postingSchedule,
        hashtags_strategy: hashtagsStrategy,
        permanent_hashtags: permanentHashtags
          .split(/[\s,]+/g)
          .map((s) => s.trim())
          .filter(Boolean),
        hashtag_bank: hashtagBank
          .split(/\r?\n/g)
          .map((s) => s.trim())
          .filter(Boolean),
        hashtags_per_post: Number(hashtagsPerPost),
        engagement_style: engagementStyle,
        auto_reply_enabled: autoReplyEnabled,
        max_replies_per_hour: maxRepliesPerHour,
        autolike_enabled: autolikeEnabled,
        like_comments_enabled: likeCommentsEnabled,
        max_likes_per_hour: maxLikesPerHour,
        pin_enabled: pinEnabled,
        pin_min_like_count: pinMinLikeCount,
        pin_top_n: 1,
        guardrails: {
          preview_mode: previewMode,
          caption_ab_auto_apply: captionAutoApply,
          forbidden_words: forbiddenWords
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          allow_domains: allowDomains
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean)
            .map((s) => s.toLowerCase()),
        },
        template_mix: {
          text_only: 100,
        },
        preferred_templates: preferredTemplates,
        quote_template_mix: deriveTemplateCompat(preferredTemplates).quote_template_mix,
        story_enabled: storyEnabled,
        story_share_all_posts: storyShareAllPosts,
        story_delay_seconds: Number(storyDelaySeconds),
        story_template: storyTemplate,
        recent_headlines_days: Number(recentHeadlinesDays),
        status: "paused",
      });

      const agentId = (created as { id?: number }).id;
      const warnings: string[] = [];
      if (agentId) {
        const seedTopics = seedTopicsText
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean);
        if (seedTopics.length) {
          try { await apiPostJson("/topics/seed", { agent_id: agentId, topics: seedTopics }); }
          catch (e: unknown) { warnings.push(`seed topics were not added (${e instanceof Error ? e.message : "unknown error"})`); }
        }
        if (rssUrl.trim()) {
          try {
            await apiPostJson("/topics/sources", {
              agent_id: agentId,
              kind: "rss",
              config: { url: rssUrl.trim() },
              enabled: true,
            });
          } catch (e: unknown) { warnings.push(`RSS feed was not added (${e instanceof Error ? e.message : "unknown error"})`); }
        }
      }
      if (warnings.length) {
        setErr(`Agent created${agentId ? ` (#${agentId})` : ""}, but ${warnings.join(" and ")}. Fix it in Topics — do not create the agent again.`);
        return;
      }
      router.push("/agents");
      router.refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to create agent");
    } finally {
      setSubmitting(false);
    }
  }

  const selectedPagesSummary = selectedPageIds
    .map((id) => pages.find((p) => p.id === id))
    .filter(Boolean)
    .map((p) => `${p!.page_name || "Unnamed"}${p!.instagram_username ? ` (@${p!.instagram_username})` : ""}`)
    .join(", ");
  const scheduleSummary =
    scheduleType === "custom"
      ? `Custom at ${customTimes.trim() || "—"}${timezone.trim() ? ` (${timezone.trim()})` : ""}`
      : `${postingFrequency} post${postingFrequency === 1 ? "" : "s"} per day${timezone.trim() ? ` (${timezone.trim()})` : ""}`;
  const mixSummary = [
    ["Memes", mixMeme],
    ["Educational", mixEducational],
    ["News", mixNews],
    ["Community", mixCommunity],
    ["Story", mixStory],
  ]
    .map(([label, weight]) => `${label} ${weight}%`)
    .join(" · ");

  return (
    <div className="space-y-7">
      <TopBar
        title="Agent Builder"
        right={
          <Link
            href="/agents"
            className="inline-flex min-h-11 items-center justify-center rounded-xl border border-stroke bg-surface px-4 py-2 text-sm font-medium transition hover:bg-surface-2"
          >
            Back
          </Link>
        }
      />

      <div className="mx-auto w-full max-w-5xl space-y-5">
        <WizardProgress steps={STEPS} current={step} furthest={furthest} onStep={goTo} />
        {err ? (
          <div ref={errRef} id="agent-wizard-error" role="alert" tabIndex={-1} className="scroll-mt-24 rounded-xl border border-rose-400/40 bg-rose-400/10 px-3 py-2 text-sm text-danger">
            {err}
          </div>
        ) : null}

        {step === 0 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Basics</div>
            <label className="block text-xs text-muted">
              Copy settings from agent (optional)
              <select
                value={templateId}
                onChange={(e) => {
                  const next = e.target.value;
                  setTemplateId(next);
                  const picked = templates.find((a) => String(a.id) === String(next));
                  if (picked) applyTemplate(picked);
                }}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                disabled={templates.length === 0}
              >
                <option value="">None</option>
                {templates.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.name} (#{a.id})
                  </option>
                ))}
              </select>
              <div className="mt-1 text-xs text-muted">
                This pre-fills the configuration. You only need to set Name, Description, and Pages for the new agent.
              </div>
            </label>

            <label className="block text-xs text-muted">
              Agent Name
              <input
                value={name}
                aria-invalid={errField === "name" || undefined}
                aria-describedby={errField === "name" ? "agent-wizard-error" : undefined}
                onChange={(e) => { setName(e.target.value); if (errField === "name") { setErrField(null); setErr(null); } }}
                className={`mt-1 w-full rounded-xl border bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2 ${errField === "name" ? "border-rose-400/70 ring-2 ring-rose-400/30" : "border-stroke"}`}
              />
            </label>
            <label className="block text-xs text-muted">
              Description
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={3}
                className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              />
            </label>
            <div className="block text-xs text-muted">
              Pages this agent feeds
              <div className="mt-1">
                {loadingPages ? (
                  <p className="rounded-xl border border-stroke bg-inset px-3 py-3 text-sm text-muted">Loading pages…</p>
                ) : pages.length ? (
                  <PageMultiSelect
                    pages={pages}
                    selected={selectedPageIds}
                    invalid={errField === "page"}
                    describedBy="agent-wizard-error"
                    onChange={(next) => {
                      setSelectedPageIds(next);
                      if (errField === "page" && next.length) { setErrField(null); setErr(null); }
                    }}
                  />
                ) : null}
              </div>
              <p className="mt-1 text-xs text-muted">
                Pick every Page this agent should post to. The first selected is the primary page.
              </p>
            </div>
            {!loadingPages && pages.length === 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2">
                <p className="text-sm text-warning">
                  No Facebook Page is connected yet. An agent needs a Page to manage.
                </p>
                <Link href="/pages/connect" className="action action-primary">Connect a Page</Link>
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="block text-xs text-muted">
                Personality
                <input
                  value={personality}
                  onChange={(e) => setPersonality(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                />
              </label>
              <label className="block text-xs text-muted">
                Tone
                <input
                  value={tone}
                  onChange={(e) => setTone(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                />
              </label>
            </div>

            <label className="block text-xs text-muted">
              Writing Style
              <input
                value={writingStyle}
                onChange={(e) => setWritingStyle(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              />
            </label>

            <label className="block text-xs text-muted">
              Agent Instructions (posts + captions + comments)
              <textarea
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                rows={6}
                className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                placeholder="Write like a real social media manager... (rules, voice, do/don't)"
              />
            </label>

            <HookLibrary
              currentText={instructions}
              target="instructions"
              onApplied={(next) => setInstructions(next)}
            />

            {/* Notes are read-only callouts, not fields: accent rule +
                tint, no input-style box. */}
            <div className="space-y-2 border-l-2 border-emerald-400/50 bg-emerald-400/5 px-4 py-3">
              <div className="text-xs font-medium text-success">Notes</div>
              <p className="text-sm text-foreground/75">
                Enabled agents run side by side on their own. Each one writes
                its posts, publishes on schedule, watches comments, and
                reviews its numbers.
              </p>
              <p className="text-sm text-foreground/75">
                The Auto Reply switch controls whether replies are sent for you.
                Comments are still collected either way, so you can read
                and answer them yourself.
              </p>
            </div>
          </div>
        ) : null}

        {step === 1 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Content</div>
            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Templates</div>
              <div className="mb-2 mt-1 text-xs text-muted-2">
                Pick the templates this agent may use — quote/image, carousel, video, motion and
                story. Leave a family empty for its defaults.
              </div>
              <TemplatePicker
                families={templateFamilies}
                catalogError={catalogError}
                selected={preferredTemplates}
                onChange={setPreferredTemplates}
              />
            </div>

            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Content Types (Mix)</div>
              <div className="mt-3 grid grid-cols-2 gap-3 text-xs text-muted">
                <label>
                  Memes (%)
                  <input
                    type="number"
                    value={mixMeme}
                    onChange={(e) => setMixMeme(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
                <label>
                  Educational (%)
                  <input
                    type="number"
                    value={mixEducational}
                    onChange={(e) => setMixEducational(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
                <label>
                  News (%)
                  <input
                    type="number"
                    value={mixNews}
                    onChange={(e) => setMixNews(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
                <label>
                  Community (%)
                  <input
                    type="number"
                    value={mixCommunity}
                    onChange={(e) => setMixCommunity(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
                <label>
                  Story (%)
                  <input
                    type="number"
                    value={mixStory}
                    onChange={(e) => setMixStory(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
              </div>
            </div>

            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Text Posts</div>
              <div className="mt-2 text-xs text-muted-2">
                Feed text posts are always text-only. Twitter Light/Dark are image templates and can be used for Quote/Image posts
                (and as the Story snapshot style).
              </div>
            </div>
          </div>
        ) : null}

        {step === 2 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Stories &amp; hashtags</div>
            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Stories</div>
              <div className="mt-3 grid grid-cols-1 gap-3 text-xs text-foreground/70 md:grid-cols-2">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={storyEnabled}
                    onChange={(e) => setStoryEnabled(e.target.checked)}
                  />
                  Enable Page Stories
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={storyShareAllPosts}
                    onChange={(e) => setStoryShareAllPosts(e.target.checked)}
                    disabled={!storyEnabled}
                  />
                  Share every feed post to Stories
                </label>
                <label>
                  Story delay (seconds)
                  <input
                    type="number"
                    min={0}
                    value={storyDelaySeconds}
                    onChange={(e) => setStoryDelaySeconds(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                    disabled={!storyEnabled}
                  />
                </label>
                <label>
                  Story template
                  <select
                    value={storyTemplate}
                    onChange={(e) => setStoryTemplate(e.target.value)}
                    className="mt-1 min-h-11 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                    disabled={!storyEnabled}
                  >
                    {(templateFamilies.find((f) => f.id === "story")?.templates ?? [
                      { id: "twitter_dark", name: "Dark card" },
                      { id: "twitter_light", name: "Light card" },
                      { id: "text_only", name: "Text only" },
                    ]).map((t) => (
                      <option key={t.id} value={t.id}>{t.name}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Recent headlines cache (days)
                  <input
                    type="number"
                    min={1}
                    max={30}
                    value={recentHeadlinesDays}
                    onChange={(e) => setRecentHeadlinesDays(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
              </div>
            </div>

            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Hashtags</div>
              <label className="mt-3 block text-xs text-muted">
                Strategy
                <select
                  value={hashtagsStrategy}
                  onChange={(e) => setHashtagsStrategy(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                >
                  <option value="light">Light</option>
                  <option value="medium">Medium</option>
                  <option value="heavy">Heavy</option>
                </select>
              </label>
              <label className="mt-3 block text-xs text-muted">
                Permanent hashtags (always included)
                <input
                  value={permanentHashtags}
                  onChange={(e) => setPermanentHashtags(e.target.value)}
                  placeholder="#yourbrand #yourtag"
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <label className="mt-3 block text-xs text-muted">
                Hashtag bank/group (one per line)
                <textarea
                  value={hashtagBank}
                  onChange={(e) => setHashtagBank(e.target.value)}
                  rows={4}
                  placeholder={"#viral\n#facebook\n#growth"}
                  className="mt-1 w-full resize-none rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <label className="mt-3 block text-xs text-muted">
                Hashtags per post (non-permanent)
                <input
                  type="number"
                  min={0}
                  max={20}
                  value={hashtagsPerPost}
                  onChange={(e) => setHashtagsPerPost(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
            </div>
          </div>
        ) : null}

        {step === 3 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Schedule &amp; engagement</div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="block text-xs text-muted">
                Posting Frequency (posts/day)
                <input
                  type="number"
                  min={1}
                  max={24}
                  value={postingFrequency}
                  onChange={(e) => setPostingFrequency(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                />
              </label>
              <label className="flex items-center gap-3 rounded-xl border border-stroke bg-inset px-3 py-3 text-sm text-foreground/75">
                <input
                  type="checkbox"
                  checked={autoReplyEnabled}
                  onChange={(e) => setAutoReplyEnabled(e.target.checked)}
                />
                Allow comment auto-reply (also enable auto-send rules in Comments)
              </label>
            </div>

            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Posting Schedule</div>
              <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
                <label className="block text-xs text-muted">
                  Type
                  <select
                    value={scheduleType}
                    onChange={(e) =>
                      setScheduleType(e.target.value as "frequency" | "custom")
                    }
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                  >
                    <option value="frequency">Frequency</option>
                    <option value="custom">Custom</option>
                  </select>
                </label>
                <label className="block text-xs text-muted">
                  Timezone
                  <input
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    placeholder="Use account timezone"
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                  />
                </label>
              </div>
              {scheduleType === "custom" ? (
                <label className="mt-3 block text-xs text-muted">
                  Times (comma-separated HH:MM)
                  <input
                    value={customTimes}
                    onChange={(e) => setCustomTimes(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                  />
                </label>
              ) : null}
            </div>

            <label className="block text-xs text-muted">
              Engagement Style
              <input
                value={engagementStyle}
                onChange={(e) => setEngagementStyle(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              />
            </label>
          </div>
        ) : null}

        {step === 4 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Safety &amp; topics</div>
            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Safety + Approval</div>
              <label className="mt-3 flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={previewMode}
                  onChange={(e) => setPreviewMode(e.target.checked)}
                />
                Preview mode (requires approval before posting)
              </label>
              <label className="mt-3 flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={captionAutoApply}
                  onChange={(e) => setCaptionAutoApply(e.target.checked)}
                />
                Caption A/B auto-apply: let the winning opening line replace captions automatically
                (opt-in, off by default; every decision is audited)
              </label>
              <label className="mt-3 block text-xs text-muted">
                Max replies per hour
                <input
                  type="number"
                  value={maxRepliesPerHour}
                  onChange={(e) => setMaxRepliesPerHour(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <label className="mt-3 block text-xs text-muted">
                Forbidden words (comma-separated)
                <input
                  value={forbiddenWords}
                  onChange={(e) => setForbiddenWords(e.target.value)}
                  placeholder="e.g. guaranteed, get-rich-quick"
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <label className="mt-3 block text-xs text-muted">
                Allowed link domains (comma-separated, optional)
                <input
                  value={allowDomains}
                  onChange={(e) => setAllowDomains(e.target.value)}
                  placeholder="example.com, mysite.com"
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
            </div>

            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Engagement Settings</div>
              <label className="mt-3 flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={autolikeEnabled}
                  onChange={(e) => setAutolikeEnabled(e.target.checked)}
                />
                Autolike posts
              </label>
              <label className="mt-2 flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={likeCommentsEnabled}
                  onChange={(e) => setLikeCommentsEnabled(e.target.checked)}
                />
                Like comments
              </label>
              <label className="mt-3 block text-xs text-muted">
                Max likes per hour
                <input
                  type="number"
                  value={maxLikesPerHour}
                  onChange={(e) => setMaxLikesPerHour(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <label className="mt-3 flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={pinEnabled}
                  onChange={(e) => setPinEnabled(e.target.checked)}
                />
                Auto-pin top comment (internal)
              </label>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <label className="text-xs text-muted">
                  Pin min likes
                  <input
                    type="number"
                    value={pinMinLikeCount}
                    onChange={(e) => setPinMinLikeCount(Number(e.target.value))}
                    className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
                  />
                </label>
              </div>
            </div>

            <div className="rounded-xl border border-stroke bg-white/[0.03] p-3">
              <div className="text-xs text-muted">Topic Sources</div>
              <label className="mt-3 block text-xs text-muted">
                Seed topics (one per line)
                <textarea
                  value={seedTopicsText}
                  onChange={(e) => setSeedTopicsText(e.target.value)}
                  rows={4}
                  placeholder="Write 5-20 topics your audience cares about..."
                  className="mt-1 w-full resize-none rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <label className="mt-3 block text-xs text-muted">
                RSS feed URL (optional)
                <input
                  value={rssUrl}
                  onChange={(e) => setRssUrl(e.target.value)}
                  placeholder="https://example.com/rss"
                  className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
                />
              </label>
              <div className="mt-2 text-xs text-muted">
                You can add/edit sources later in the Topics page.
              </div>
            </div>
          </div>
        ) : null}

        {step === 5 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Review &amp; create</div>
            <p className="text-sm text-muted">Check the key choices below. Go back to any step to change them — nothing is lost.</p>
            <dl className="space-y-3 text-sm">
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Name</dt>
                <dd>{name.trim() || "—"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Pages</dt>
                <dd>{selectedPagesSummary || "No pages selected"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Personality</dt>
                <dd>{personality || "—"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Tone</dt>
                <dd>{tone || "—"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Posting frequency</dt>
                <dd>{postingFrequency} per day</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Content mix</dt>
                <dd>{mixSummary}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Templates</dt>
                <dd>{preferredTemplates.length ? `${preferredTemplates.length} selected` : "Defaults"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Schedule</dt>
                <dd>{scheduleSummary}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Engagement style</dt>
                <dd>{engagementStyle || "—"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Auto-reply</dt>
                <dd>{autoReplyEnabled ? "Allowed — enable auto-send rules in Comments" : "Off"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Approval</dt>
                <dd>{previewMode ? "Review before posting" : "Autonomous — posts without approval"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Stories</dt>
                <dd>{storyEnabled ? (storyShareAllPosts ? "Share every post" : "On") : "Off"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Permanent hashtags</dt>
                <dd>{permanentHashtags.trim() || "None"}</dd>
              </div>
              <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
                <dt className="w-36 shrink-0 text-muted">Hashtags strategy</dt>
                <dd>{hashtagsStrategy || "—"}</dd>
              </div>
            </dl>
          </div>
        ) : null}

        {step === 0 && selectedPageIds.length === 0 && !loadingPages ? (
          <p className="text-sm text-muted">
            {pages.length
              ? "Select at least one connected Page above to continue."
              : "Connect a Page above to continue — there is nothing to select yet."}
          </p>
        ) : null}
        <WizardNav
          onBack={back}
          onNext={step === STEPS.length - 1 ? () => void submit() : next}
          nextLabel={step === STEPS.length - 1 ? "Create Agent" : "Next"}
          nextDisabled={step === 0 && selectedPageIds.length === 0}
          backHidden={step === 0}
          busy={submitting}
        />
      </div>
    </div>
  );
}
