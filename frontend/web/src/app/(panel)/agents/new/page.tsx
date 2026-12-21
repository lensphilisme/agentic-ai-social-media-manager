"use client";

import Link from "next/link";
import { scrollIntoViewSafe } from "@/lib/motion";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { PageMultiSelect } from "@/components/PageMultiSelect";
import {
  deriveTemplateCompat,
  legacySelectionFromMix,
  useTemplateCatalog,
} from "@/lib/template-catalog";
import dynamic from "next/dynamic";
import { CardGridSkeleton } from "@/components/Skeleton";

// Wave 21: picker UI loads when its wizard step/editor section opens.
// Wave 80: ssr:false — later-step content must not ride in this
// route's synchronous JS (headroom was under the 4kB floor).
const TemplatePicker = dynamic(
  () => import("@/components/TemplatePicker").then((m) => m.TemplatePicker),
  { ssr: false, loading: () => <CardGridSkeleton label="Loading templates…" cards={4} /> },
);

// Wave 21: hook library is step content, not first paint.
// Wave 113: steps 5-6 (Safety, Review) lazy-load — reached only
// after earlier steps or Skip to review, not first paint.
const NewAgentSafetyStep = dynamic(
  () => import("./NewAgentLaterSteps").then((m) => m.NewAgentSafetyStep),
  { ssr: false, loading: () => <CardGridSkeleton label="Loading safety step…" cards={2} /> },
);
const NewAgentReviewStep = dynamic(
  () => import("./NewAgentLaterSteps").then((m) => m.NewAgentReviewStep),
  { ssr: false, loading: () => <CardGridSkeleton label="Loading review…" cards={2} /> },
);
const HookLibrary = dynamic(
  () => import("@/components/HookLibrary").then((m) => m.HookLibrary),
  { ssr: false, loading: () => <CardGridSkeleton label="Loading hooks…" cards={2} /> },
);
import { TopBar } from "@/components/TopBar";
import { WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { DraftBanner, SearchableSelect, useAutosaveDraft } from "@/components/FormKit";
import { timeZoneOptions } from "@/lib/form-utils";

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


/** Wave 13B quick-start presets: one click fills mix, frequency and
 *  voice. Everything stays editable on the later steps. */
const AGENT_PRESETS: {
  id: string; label: string; hint: string;
  mix: [number, number, number, number, number];
  frequency: number; personality: string; tone: string; hashtags: string;
}[] = [
  { id: "balanced", label: "Balanced", hint: "3/day · mixed formats",
    mix: [40, 30, 20, 10, 0], frequency: 3,
    personality: "bold funny sarcastic", tone: "short viral engaging", hashtags: "light" },
  { id: "viral", label: "Viral / memes", hint: "6/day · meme-heavy",
    mix: [70, 10, 5, 15, 0], frequency: 6,
    personality: "chaotic funny meme-fluent", tone: "punchy one-liners, very short", hashtags: "medium" },
  { id: "educational", label: "Educational", hint: "2/day · teach-first",
    mix: [10, 65, 10, 15, 0], frequency: 2,
    personality: "clear patient expert", tone: "plain-language, one idea per post", hashtags: "light" },
  { id: "news", label: "News desk", hint: "6/day · headlines",
    mix: [5, 20, 65, 10, 0], frequency: 6,
    personality: "neutral reporter", tone: "factual, headline-first, no hype", hashtags: "light" },
  { id: "community", label: "Community", hint: "2/day · conversation",
    mix: [20, 20, 10, 50, 0], frequency: 2,
    personality: "warm neighbourly host", tone: "questions and shout-outs", hashtags: "light" },
];

export default function NewAgentPage() {
  const router = useRouter();
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);

  const [pages, setPages] = useState<PageConn[]>([]);
  const [loadingPages, setLoadingPages] = useState(true);
  // Wave 50: the copy-from picker lists summary rows only; the one
  // picked agent's full config is fetched lazily on apply (and
  // cached), instead of downloading every agent's config up front.
  const [templates, setTemplates] = useState<{ id: number; name: string }[]>([]);
  const [templateId, setTemplateId] = useState<string>("");
  const [copyingTemplate, setCopyingTemplate] = useState(false);
  const templateCache = useRef(new Map<string, AgentTemplate>());
  const templatePick = useRef(0);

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

  const { families: templateFamilies, catalogError, retryCatalog } = useTemplateCatalog();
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
    scrollIntoViewSafe(errRef.current, { block: "center" });
    // Move focus to the error summary: role="alert" announces it, but
    // focus staying on Next leaves keyboard/SR users hunting for the
    // invalid field. Tab from the summary reaches the step fields.
    errRef.current?.focus({ preventScroll: true });
  }, [err]);

  // Wizard state lives here in the parent, so Back never loses typed input.
  const [step, setStep] = useState(0);
  const [furthest, setFurthest] = useState(0);

  // Wave 76 autosave: this wizard was the one creation form without a
  // draft (agent editor, influencer form and studio already had one),
  // so a session expiring mid-wizard silently lost everything typed.
  // Only a state that differs from the pristine defaults is stored;
  // the auto-selected first Page and the step alone never create a
  // draft. Restoring is offered, never forced.
  const autosaveFields = {
    name, description, selectedPageIds, personality, tone, writingStyle,
    instructions, postingFrequency, autoReplyEnabled, maxRepliesPerHour,
    autolikeEnabled, likeCommentsEnabled, maxLikesPerHour, pinEnabled,
    pinMinLikeCount, previewMode, captionAutoApply, forbiddenWords,
    allowDomains, rssUrl, seedTopicsText, mixMeme, mixEducational,
    mixNews, mixCommunity, mixStory, preferredTemplates,
    hashtagsStrategy, permanentHashtags, hashtagBank, hashtagsPerPost,
    engagementStyle, storyEnabled, storyShareAllPosts, storyDelaySeconds,
    storyTemplate, recentHeadlinesDays, scheduleType, timezone,
    customTimes, step,
  };
  const [initialAutosave] = useState(() =>
    JSON.stringify({ ...autosaveFields, selectedPageIds: [], step: 0 }));
  const autosaveMeaningful =
    JSON.stringify({ ...autosaveFields, selectedPageIds: [], step: 0 }) !== initialAutosave;
  const { restored, savedAt, clearDraft, dismissRestored } = useAutosaveDraft(
    "agentic:agent:new:draft",
    autosaveMeaningful ? JSON.stringify(autosaveFields) : "",
  );
  const restoreAutosave = () => {
    if (!restored) return;
    try {
      const d = JSON.parse(restored) as Partial<typeof autosaveFields>;
      const str = (v: unknown, set: (x: string) => void) => { if (typeof v === "string") set(v); };
      const num = (v: unknown, set: (x: number) => void) => { if (typeof v === "number" && Number.isFinite(v)) set(v); };
      const bool = (v: unknown, set: (x: boolean) => void) => { if (typeof v === "boolean") set(v); };
      str(d.name, setName); str(d.description, setDescription);
      if (Array.isArray(d.selectedPageIds) && d.selectedPageIds.length)
        setSelectedPageIds(d.selectedPageIds.filter((x) => typeof x === "number"));
      str(d.personality, setPersonality); str(d.tone, setTone);
      str(d.writingStyle, setWritingStyle); str(d.instructions, setInstructions);
      num(d.postingFrequency, setPostingFrequency);
      bool(d.autoReplyEnabled, setAutoReplyEnabled);
      num(d.maxRepliesPerHour, setMaxRepliesPerHour);
      bool(d.autolikeEnabled, setAutolikeEnabled);
      bool(d.likeCommentsEnabled, setLikeCommentsEnabled);
      num(d.maxLikesPerHour, setMaxLikesPerHour);
      bool(d.pinEnabled, setPinEnabled); num(d.pinMinLikeCount, setPinMinLikeCount);
      bool(d.previewMode, setPreviewMode); bool(d.captionAutoApply, setCaptionAutoApply);
      str(d.forbiddenWords, setForbiddenWords); str(d.allowDomains, setAllowDomains);
      str(d.rssUrl, setRssUrl); str(d.seedTopicsText, setSeedTopicsText);
      num(d.mixMeme, setMixMeme); num(d.mixEducational, setMixEducational);
      num(d.mixNews, setMixNews); num(d.mixCommunity, setMixCommunity);
      num(d.mixStory, setMixStory);
      if (Array.isArray(d.preferredTemplates))
        setPreferredTemplates(d.preferredTemplates.filter((x) => typeof x === "string"));
      str(d.hashtagsStrategy, setHashtagsStrategy);
      str(d.permanentHashtags, setPermanentHashtags);
      str(d.hashtagBank, setHashtagBank); num(d.hashtagsPerPost, setHashtagsPerPost);
      str(d.engagementStyle, setEngagementStyle);
      bool(d.storyEnabled, setStoryEnabled);
      bool(d.storyShareAllPosts, setStoryShareAllPosts);
      num(d.storyDelaySeconds, setStoryDelaySeconds);
      str(d.storyTemplate, setStoryTemplate);
      num(d.recentHeadlinesDays, setRecentHeadlinesDays);
      if (d.scheduleType === "frequency" || d.scheduleType === "custom") setScheduleType(d.scheduleType);
      str(d.timezone, setTimezone); str(d.customTimes, setCustomTimes);
      if (typeof d.step === "number" && d.step >= 0 && d.step < STEPS.length) {
        setStep(d.step); setFurthest((f) => Math.max(f, d.step as number));
      }
    } catch { /* corrupted draft: ignore */ }
    dismissRestored();
  };

  // Wave 76: which preset (if any) the current values exactly match,
  // so the click shows pressed state + a confirmation note — the mix
  // and frequency it sets live on later steps, so without this the
  // preset click looked like it did nothing.
  const [clickedPreset, setClickedPreset] = useState<string | null>(null);
  const activePreset = AGENT_PRESETS.find((preset) =>
    preset.id === clickedPreset &&
    preset.mix[0] === mixMeme && preset.mix[1] === mixEducational &&
    preset.mix[2] === mixNews && preset.mix[3] === mixCommunity &&
    preset.mix[4] === mixStory && preset.frequency === postingFrequency &&
    preset.personality === personality && preset.tone === tone &&
    preset.hashtags === hashtagsStrategy);

  useEffect(() => {
    let mounted = true;
    Promise.all([
      apiGetJson<PageConn[]>(`/pages?user_id=${userId}`),
      apiGetJson<{ id: number; name: string }[]>(`/agents?user_id=${userId}&summary=true`),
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

  async function pickTemplate(next: string) {
    setTemplateId(next);
    const pick = ++templatePick.current;
    if (!next) {
      setCopyingTemplate(false);
      return;
    }
    const cached = templateCache.current.get(next);
    if (cached) {
      setCopyingTemplate(false);
      applyTemplate(cached);
      return;
    }
    setCopyingTemplate(true);
    try {
      const agent = await apiGetJson<AgentTemplate>(`/agents/${encodeURIComponent(next)}`);
      templateCache.current.set(next, agent);
      // A newer pick (or clearing the picker) wins; never apply a
      // config the user has already moved away from.
      if (templatePick.current === pick) applyTemplate(agent);
    } catch (cause: unknown) {
      if (templatePick.current === pick) {
        setTemplateId("");
        setErr(cause instanceof Error ? cause.message : "Could not load that agent's settings to copy.");
      }
    } finally {
      if (templatePick.current === pick) setCopyingTemplate(false);
    }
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

  function applyPreset(preset: (typeof AGENT_PRESETS)[number]) {
    setMixMeme(preset.mix[0]); setMixEducational(preset.mix[1]);
    setMixNews(preset.mix[2]); setMixCommunity(preset.mix[3]); setMixStory(preset.mix[4]);
    setPostingFrequency(preset.frequency);
    setPersonality(preset.personality); setTone(preset.tone);
    setHashtagsStrategy(preset.hashtags);
    setClickedPreset(preset.id);
    setTemplateId("");
  }

  /** Fast path: every later step already has working defaults, so a
   *  name + Page is enough to jump straight to Review (wave 13B).
   *  Before: 5 Next clicks through optional steps. */
  function skipToReview() {
    if (!name.trim()) {
      setStep(0); setErrField("name"); setErr("Agent Name is required.");
      return;
    }
    if (selectedPageIds.length === 0) {
      setStep(0); setErrField("page");
      setErr(pages.length
        ? "Select at least one connected Page first."
        : "No Facebook Page is connected yet — connect a Page first, then come back.");
      return;
    }
    if ([mixMeme, mixEducational, mixNews, mixCommunity, mixStory].every((w) => w === 0)) {
      setMixMeme(40); setMixEducational(30); setMixNews(20); setMixCommunity(10);
    }
    setErrField(null); setErr(null);
    setFurthest(STEPS.length - 1);
    setStep(STEPS.length - 1);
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
      clearDraft();
      if (warnings.length) {
        setErr(`Agent created${agentId ? ` (#${agentId})` : ""}, but ${warnings.join(" and ")}. Fix it in Topics — do not create the agent again.`);
        return;
      }
      router.push("/agents?created=1");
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
        {restored ? (
          <DraftBanner onRestore={restoreAutosave} onDiscard={clearDraft} />
        ) : savedAt ? (
          <p role="status" className="text-xs text-muted">Draft autosaved on this device at {savedAt.toLocaleTimeString()}.</p>
        ) : null}
        {err ? (
          <div ref={errRef} id="agent-wizard-error" role="alert" tabIndex={-1} className="scroll-mt-24 rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] px-3 py-2 text-sm text-danger">
            {err}
          </div>
        ) : null}

        {step === 0 ? (
          <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
            <div className="text-sm text-muted">Basics</div>
            <div>
              <SearchableSelect label="Copy settings from agent (optional)" value={templateId}
                allowEmptyLabel="None"
                options={templates.map((a) => ({ value: String(a.id), label: `${a.name} (#${a.id})` }))}
                onChange={(next) => void pickTemplate(next)} />
              <div className="mt-1 text-xs text-muted" aria-live="polite">
                {copyingTemplate
                  ? "Copying that agent's settings…"
                  : "This pre-fills the configuration. You only need to set Name, Description, and Pages for the new agent."}
              </div>
            </div>

            <div>
              <span className="text-xs text-muted">Quick-start preset (optional — one click, still editable)</span>
              <div className="mt-1.5 flex flex-wrap gap-2" role="group" aria-label="Quick-start presets">
                {AGENT_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={activePreset?.id === preset.id}
                    onClick={() => applyPreset(preset)}
                    className={`min-h-11 rounded-xl border px-3 py-2 text-left text-sm hover:bg-surface-2 ${activePreset?.id === preset.id ? "border-[color-mix(in_srgb,var(--accent-2)_60%,transparent)] bg-[color-mix(in_srgb,var(--accent-2)_10%,transparent)]" : "border-stroke bg-inset"}`}
                    title={`${preset.hint} — sets content mix, posting frequency and voice`}
                  >
                    <span className="font-medium">{preset.label}</span>
                    <span className="block text-xs text-muted">{preset.hint}</span>
                  </button>
                ))}
              </div>
              {activePreset ? (
                <p role="status" className="mt-1.5 text-xs text-muted">
                  Preset applied: {activePreset.label} — content mix, posting
                  frequency and voice are set. Review or edit them on the
                  later steps; nothing is final until you create the agent.
                </p>
              ) : null}
            </div>

            <label className="block text-xs text-muted">
              Agent Name
              <input
                value={name}
                aria-invalid={errField === "name" || undefined}
                aria-describedby={errField === "name" ? "agent-wizard-error" : undefined}
                onChange={(e) => { setName(e.target.value); if (errField === "name") { setErrField(null); setErr(null); } }}
                className={`mt-1 w-full rounded-xl border bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2 ${errField === "name" ? "border-[color-mix(in_srgb,var(--danger)_70%,transparent)] ring-2 ring-[color-mix(in_srgb,var(--danger)_30%,transparent)]" : "border-stroke"}`}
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
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] px-3 py-2">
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
            <div className="space-y-2 border-l-2 border-[color-mix(in_srgb,var(--success)_50%,transparent)] bg-[color-mix(in_srgb,var(--success)_6%,transparent)] px-4 py-3">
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
            <div className="rounded-xl border border-stroke bg-surface p-3">
              <div className="text-xs text-muted">Templates</div>
              <div className="mb-2 mt-1 text-xs text-muted-2">
                Pick the templates this agent may use — quote/image, carousel, video, motion and
                story. Leave a family empty for its defaults.
              </div>
              <TemplatePicker
                families={templateFamilies}
                catalogError={catalogError}
                retryCatalog={retryCatalog}
                selected={preferredTemplates}
                onChange={setPreferredTemplates}
              />
            </div>

            <div className="rounded-xl border border-stroke bg-surface p-3">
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

            <div className="rounded-xl border border-stroke bg-surface p-3">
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
            <div className="rounded-xl border border-stroke bg-surface p-3">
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

            <div className="rounded-xl border border-stroke bg-surface p-3">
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

            <div className="rounded-xl border border-stroke bg-surface p-3">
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
                <SearchableSelect label="Timezone" value={timezone}
                  allowEmptyLabel="Use account timezone"
                  placeholder="Type to search timezones…"
                  options={timeZoneOptions()}
                  onChange={setTimezone} />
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
          <NewAgentSafetyStep previewMode={previewMode} setPreviewMode={setPreviewMode}
            captionAutoApply={captionAutoApply} setCaptionAutoApply={setCaptionAutoApply}
            maxRepliesPerHour={maxRepliesPerHour} setMaxRepliesPerHour={setMaxRepliesPerHour}
            forbiddenWords={forbiddenWords} setForbiddenWords={setForbiddenWords}
            allowDomains={allowDomains} setAllowDomains={setAllowDomains}
            autolikeEnabled={autolikeEnabled} setAutolikeEnabled={setAutolikeEnabled}
            likeCommentsEnabled={likeCommentsEnabled} setLikeCommentsEnabled={setLikeCommentsEnabled}
            maxLikesPerHour={maxLikesPerHour} setMaxLikesPerHour={setMaxLikesPerHour}
            pinEnabled={pinEnabled} setPinEnabled={setPinEnabled}
            pinMinLikeCount={pinMinLikeCount} setPinMinLikeCount={setPinMinLikeCount}
            seedTopicsText={seedTopicsText} setSeedTopicsText={setSeedTopicsText}
            rssUrl={rssUrl} setRssUrl={setRssUrl} />
        ) : null}

        {step === 5 ? (
          <NewAgentReviewStep name={name} selectedPagesSummary={selectedPagesSummary}
            personality={personality} tone={tone} postingFrequency={postingFrequency}
            mixSummary={mixSummary} preferredTemplateCount={preferredTemplates.length}
            scheduleSummary={scheduleSummary} engagementStyle={engagementStyle}
            autoReplyEnabled={autoReplyEnabled} previewMode={previewMode}
            storyEnabled={storyEnabled} storyShareAllPosts={storyShareAllPosts}
            permanentHashtags={permanentHashtags} hashtagsStrategy={hashtagsStrategy} />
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
          onSkip={step < STEPS.length - 1 ? skipToReview : undefined}
          skipLabel="Skip to review — use defaults"
          skipDisabled={selectedPageIds.length === 0}
          busy={submitting}
        />
      </div>
    </div>
  );
}
