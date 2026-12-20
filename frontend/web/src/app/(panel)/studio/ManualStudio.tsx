"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { apiGetJson, apiPatchJson, apiPostJson, friendlyApiError, friendlyNetworkError, mediaPreviewUrl } from "@/lib/api";
import { WizardDone, WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import { HashtagSuggestions } from "@/components/HashtagSuggestions";
import { BatchLimitsNote } from "@/components/GatewayHealth";
import { localInputToUtc } from "@/lib/display-time";
import type { WorkspaceAgent, WorkspacePage } from "@/lib/workspace";

type Mode = "type" | "prompt" | "link" | "video" | "shorts" | "carousel" | "screenshot" | "keywords";

type PageRef = { id: number; platform: string; page_id: string; page_name?: string | null };
type TemplateRef = { id: string; name: string; form: string; description: string };
type VideoTemplateRef = {
  key: string; name: string; system: string; description: string; default: boolean;
  thumbnail_url: string; thumbnail_exists: boolean;
  pipeline: { caption_template: string; pacing_niche: string; bpm_category: string; hold_kind: string; render_style: string };
};
type SubScores = { hook: number | null; flow: number | null; value: number | null; trend: number | null; composite: number | null; label?: string };
type Judge = { score: number; passed: boolean; reasons: string[]; checks?: Record<string, boolean>; subscores?: SubScores | null };
type DraftResult = {
  draft: string; topic?: string; provider?: string; judge: Judge; publishable: boolean;
  source_url?: string; source_title?: string | null; source_excerpt?: string;
};
type CreatedPost = { id: number; page_id: number; post_status: string };
type CarouselIdeaRow = { heading: string; body: string };
type CarouselSlide = {
  index: number; role: string; template_id: string; heading: string; body: string;
  text: string; word_count: number; char_count: number; media_url?: string | null;
};
type CarouselResult = {
  slides: CarouselSlide[]; judge: Judge | null; publishable: boolean; caption: string;
  topic: string; style: string; keyword: string; hook_formula: string;
};
type RepostResult = {
  preview_url: string; caption: string; credit_line: string; source_url: string;
  judge: Judge; capture?: Record<string, unknown>; posts: CreatedPost[];
};
type KeywordRow = {
  id: number; agent_id: number; keyword: string; action: string; reply_text: string;
  dm_text: string; post_id: number | null; active: boolean; created_at: string | null;
};
type KeywordLive = { live_keywords: string[]; ready_to_reply: boolean; reason: string };
type VideoResult = {
  video_path: string; duration_seconds: number; video_template?: string | null;
  template_key?: string | null; estimated_cost_usd?: number; clip_count?: number;
  provider?: string; post_id?: number | null;
  script?: { hook: string; beats: string[]; call_to_action: string };
};
type AiVideoJobStatus = {
  job_id: number; status: string; state: string; progress: number; provider: string;
  video_template?: string | null; video_path?: string | null; post_id?: number | null;
  estimated_cost_usd?: number | null; error?: string | null;
  result?: VideoResult | null;
  interrupted?: boolean; can_resume?: boolean; can_preview?: boolean;
  created_at?: string | null;
};

const HOOK_FORMULAS: { key: string; label: string }[] = [
  { key: "numbered", label: "H-01 numbered promise — [N] [topic] tips that [result]" },
  { key: "contrarian", label: "H-02 contrarian — Why [topic] actually [negates it]" },
  { key: "question", label: "H-04 question / cognitive gap — Why do some [topic] get [result]?" },
  { key: "save_promise", label: "H-05 specific “Save This” promise — Save this: [N] [topic] tips to keep" },
  { key: "stop_doing", label: "H-10 “Stop doing this” — Stop making these [topic] mistakes today" },
  { key: "numbered_pain", label: "H-13 numbered list with pain spoiler — [N] [topic] mistakes (#K will hurt)" },
];

const CAROUSEL_STYLES: { key: string; label: string; minIdeas: number; maxIdeas: number }[] = [
  { key: "general", label: "General — 7 slides, 1 idea", minIdeas: 1, maxIdeas: 1 },
  { key: "educational", label: "Educational — 8–10 slides, 2–4 ideas", minIdeas: 2, maxIdeas: 4 },
  { key: "tutorial", label: "Tutorial — 9–12 slides, 3–6 ideas", minIdeas: 3, maxIdeas: 6 },
];

/** API errors already arrive as plain sentences (lib/api.ts). */
function readableError(e: unknown, fallback: string): string {
  const raw = e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "";
  // Browser network wording ("Failed to fetch", timeouts) is not copy.
  if (!raw || raw.startsWith("API ") || /failed to fetch|networkerror|load failed/i.test(raw)) {
    return e instanceof Error && e.name === "TimeoutError"
      ? "That took too long and may still finish. Check Activity before trying again."
      : raw ? "Could not reach the server. Check your connection and try again." : fallback;
  }
  return raw;
}

type Props = { agents: WorkspaceAgent[]; pages: WorkspacePage[]; accountZone: string; onCreated?: () => void };

const MODES: { id: Mode; label: string; hint: string }[] = [
  { id: "type", label: "Type a post", hint: "Your own words — no quality check." },
  { id: "prompt", label: "Prompt → draft", hint: "AI draft, quality-checked, you approve." },
  { id: "link", label: "Link → post", hint: "Fetch + summarise a link, quality-checked." },
  { id: "video", label: "Prompt / link → AI video", hint: "Script → voice → edit. Needs AI writing and voice set up." },
  { id: "shorts", label: "Long video → shorts", hint: "Transcribe, pick the best moments, and clip." },
  { id: "carousel", label: "Create carousel", hint: "Topic + ideas → 7-role slide set, quality-checked." },
  { id: "screenshot", label: "Screenshot repost", hint: "Snapshot a public post, add your caption, quality-checked." },
  { id: "keywords", label: "Comment keywords", hint: "Keyword → reply + DM. Replies are not sending yet." },
];

export function ManualStudio({ agents, pages, accountZone, onCreated }: Props) {
  const [agentId, setAgentId] = useState(agents[0] ? String(agents[0].id) : "");
  const [mode, setMode] = useState<Mode>("type");
  const [selectedPages, setSelectedPages] = useState<PageRef[]>([]);
  const [checkedPageIds, setCheckedPageIds] = useState<number[]>([]);
  const [templates, setTemplates] = useState<TemplateRef[]>([]);
  const [scheduledLocal, setScheduledLocal] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [step, setStep] = useState(0);
  const [furthest, setFurthest] = useState(0);
  const [completed, setCompletedState] = useState<string | null>(null);
  const setCompleted = (v: string | null) => { setCompletedState(v); if (v) onCreated?.(); };

  // Per-mode state
  const [typedText, setTypedText] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [uploadedUrl, setUploadedUrl] = useState<string | null>(null);
  const [topic, setTopic] = useState("");
  const [linkUrl, setLinkUrl] = useState("");
  const [draft, setDraft] = useState<DraftResult | null>(null);
  const [draftText, setDraftText] = useState("");
  const [videoPrompt, setVideoPrompt] = useState("");
  const [videoTemplates, setVideoTemplates] = useState<VideoTemplateRef[]>([]);
  const [videoTemplate, setVideoTemplate] = useState("zack-d-style");
  // P5: "local" = the template's own render style (classic / moneyprinter);
  // "ai" = hosted AI video via the configured engine (AI_VIDEO_PROVIDER,
  // default fal.ai — paid per second, needs its API key).
  const [videoRenderStyle, setVideoRenderStyle] = useState("local");
  const [videoResult, setVideoResult] = useState<VideoResult | null>(null);
  // Proposal 1: background job for AI renders — a 12-clip video takes
  // 15–30 min on a hosted queue, so the Studio enqueues and polls
  // instead of holding one request open. On for AI renders by default;
  // uncheck for a short clip to use the synchronous path instead.
  const [videoBackground, setVideoBackground] = useState(true);
  const [aiVideoJobId, setAiVideoJobId] = useState<number | null>(null);
  const [aiVideoJob, setAiVideoJob] = useState<AiVideoJobStatus | null>(null);
  const [recentAiVideoJobs, setRecentAiVideoJobs] = useState<AiVideoJobStatus[]>([]);
  const [previewJob, setPreviewJob] = useState<AiVideoJobStatus | null>(null);
  const [shortsSource, setShortsSource] = useState("");
  const [shortsIsUrl, setShortsIsUrl] = useState(false);
  const [shortsOwn, setShortsOwn] = useState(false);
  const [shortsTaskId, setShortsTaskId] = useState<string | null>(null);
  const [shortsStatus, setShortsStatus] = useState<{ state: string; result?: { ok?: boolean; clips?: { index: number; path?: string; error?: string }[]; note?: string; error?: string } } | null>(null);
  const [shortsDrafts, setShortsDrafts] = useState<Record<number, number>>({});

  // Carousel state
  const [carouselTopic, setCarouselTopic] = useState("");
  const [carouselIdeas, setCarouselIdeas] = useState<CarouselIdeaRow[]>([{ heading: "", body: "" }]);
  const [carouselKeyword, setCarouselKeyword] = useState("GUIDE");
  const [carouselStyle, setCarouselStyle] = useState("educational");
  const [carouselHook, setCarouselHook] = useState("numbered");
  const [carouselTyped, setCarouselTyped] = useState(false);
  const [carousel, setCarousel] = useState<CarouselResult | null>(null);
  // Phase C: editable draft slides/caption, saved draft post ids, story toggle.
  type EditSlide = { role: string; heading: string; body: string; media_url?: string | null };
  const [editSlides, setEditSlides] = useState<EditSlide[]>([]);
  const [editCaption, setEditCaption] = useState("");
  const [carouselDirty, setCarouselDirty] = useState(false);
  const [draftPostIds, setDraftPostIds] = useState<number[]>([]);
  const [storyShare, setStoryShare] = useState<boolean | null>(null);

  // Screenshot-repost state
  const [shotUrl, setShotUrl] = useState("");
  const [shotCaption, setShotCaption] = useState("");
  const [shotHandle, setShotHandle] = useState("");
  const [repost, setRepost] = useState<RepostResult | null>(null);

  // Comment-keyword state
  const [keywords, setKeywords] = useState<KeywordRow[]>([]);
  const [keywordLive, setKeywordLive] = useState<KeywordLive | null>(null);
  const [kwKeyword, setKwKeyword] = useState("");
  const [kwReply, setKwReply] = useState("Sent! Check your DMs.");
  const [kwDm, setKwDm] = useState("");
  const [kwAction, setKwAction] = useState("dm_guide");
  const [kwPostId, setKwPostId] = useState("");
  const [editingKw, setEditingKw] = useState<KeywordRow | null>(null);
  const [editReply, setEditReply] = useState("");
  const [editDm, setEditDm] = useState("");
  const [editAction, setEditAction] = useState("dm_guide");
  const [editActive, setEditActive] = useState(true);

  // Idempotency (Wave 7): one key per submit intent, keyed by the exact
  // payload. A retry after a failure / lost response re-sends the SAME
  // key, so the backend returns the original posts instead of
  // double-posting; any edit changes the payload and mints a new key
  // (new intent). The key is dropped only after a confirmed success,
  // so deliberately submitting the same post again afterwards is a
  // fresh intent with a fresh key.
  const submitKeys = useRef(new Map<string, string>());
  async function postIdempotent<T>(path: string, body: Record<string, unknown>): Promise<T> {
    const fingerprint = `${path}\n${JSON.stringify(body)}`;
    let key = submitKeys.current.get(fingerprint);
    if (!key) {
      key = crypto.randomUUID();
      if (submitKeys.current.size >= 50) {
        const oldest = submitKeys.current.keys().next().value;
        if (oldest) submitKeys.current.delete(oldest);
      }
      submitKeys.current.set(fingerprint, key);
    }
    const res = await apiPostJson<T>(path, { ...body, idempotency_key: key });
    submitKeys.current.delete(fingerprint);
    return res;
  }

  const selectedAgent = agents.find((a) => a.id === Number(agentId)) || null;
  const timezone = selectedAgent?.posting_schedule?.timezone || accountZone;

  const loadPages = useCallback(async (id: string) => {
    if (!id) { setSelectedPages([]); setCheckedPageIds([]); return; }
    try {
      const res = await apiGetJson<{ pages: PageRef[] }>(`/manual/pages?agent_id=${id}`);
      setSelectedPages(res.pages);
      setCheckedPageIds(res.pages.map((p) => p.id));
    } catch {
      setSelectedPages([]);
      setCheckedPageIds([]);
    }
  }, []);

  function carouselIdeasPayload(): { heading: string; body: string }[] {
    return carouselIdeas
      .map((i) => ({ heading: i.heading.trim(), body: i.body.trim() }))
      .filter((i) => i.heading);
  }

  function carouselBody(publishNow: boolean): Record<string, unknown> {
    if (!selectedAgent) throw new Error("Select an agent / influencer first.");
    if (!carouselTopic.trim()) throw new Error("Give the carousel a topic.");
    const ideas = carouselIdeasPayload();
    const style = CAROUSEL_STYLES.find((s) => s.key === carouselStyle) ?? CAROUSEL_STYLES[1];
    if (ideas.length < style.minIdeas) throw new Error(`${style.label} needs at least ${style.minIdeas} idea(s) with a heading.`);
    if (ideas.length > style.maxIdeas) throw new Error(`${style.label} takes at most ${style.maxIdeas} idea(s).`);
    const { scheduled_time } = scheduleArg();
    return {
      agent_id: Number(agentId),
      topic: carouselTopic.trim(),
      ideas,
      style: carouselStyle,
      keyword: carouselKeyword.trim() || undefined,
      hook_formula: carouselHook,
      typed: carouselTyped,
      page_ids: publishNow || scheduled_time !== null ? checkedPageIds : undefined,
      scheduled_time,
      publish_now: publishNow,
    };
  }

  const agentStoryDefault = Boolean(selectedAgent?.story_enabled && selectedAgent?.story_share_all_posts);
  const effectiveStoryShare = storyShare ?? agentStoryDefault;

  function applyCarouselResult(res: CarouselResult & { posts?: CreatedPost[] }) {
    setCarousel(res);
    setEditSlides(res.slides.map((sl) => ({ role: sl.role, heading: sl.heading, body: sl.body, media_url: sl.media_url })));
    setEditCaption(res.caption);
    setCarouselDirty(false);
    if (res.posts?.length) setDraftPostIds(res.posts.map((x) => x.id));
  }

  async function draftCarousel() {
    setBusy(true); setErr(null); setDone(null); setCarousel(null); setDraftPostIds([]);
    try {
      const res = await postIdempotent<CarouselResult>("/manual/carousel", carouselBody(false));
      applyCarouselResult(res);
      if (!res.publishable && res.judge) {
        setErr(`Carousel did not pass the quality check (${res.judge.score}/100): ${res.judge.reasons.join(" ")} — held, nothing posted. Edit the slides below or draft again.`);
      }
    } catch (e: unknown) { fail(e, "Failed to draft carousel"); } finally { setBusy(false); }
  }

  function editedSlidesPayload() {
    return editSlides.map((sl) => ({ role: sl.role, heading: sl.heading.trim(), body: sl.body.trim() }));
  }

  async function saveCarouselDraft(): Promise<{ publishable: boolean; ids: number[] }> {
    if (!selectedAgent) throw new Error("Select an agent / influencer first.");
    if (!checkedPageIds.length) throw new Error("Pick at least one page (Setup step).");
    if (editSlides.length < 2) throw new Error("A carousel needs at least 2 slides.");
    if (editSlides.some((sl) => !sl.heading.trim())) throw new Error("Every slide needs a heading.");
    const res = await postIdempotent<CarouselResult & { posts: CreatedPost[] }>("/manual/carousel", {
      agent_id: Number(agentId),
      topic: carouselTopic.trim() || "Carousel",
      style: carouselStyle,
      keyword: carouselKeyword.trim() || undefined,
      hook_formula: carouselHook,
      typed: carouselTyped,
      slides: editedSlidesPayload(),
      caption: editCaption,
      story_share: effectiveStoryShare,
      save_draft: true,
      page_ids: checkedPageIds,
    });
    applyCarouselResult(res);
    return { publishable: res.publishable, ids: res.posts.map((x) => x.id) };
  }

  async function onSaveCarouselDraft() {
    setBusy(true); setErr(null); setDone(null);
    try {
      const { ids } = await saveCarouselDraft();
      setDone(`Draft saved (${ids.length} post${ids.length === 1 ? "" : "s"}: ${ids.map((i) => `#${i}`).join(", ")}). Publishing will use these exact slides.`);
    } catch (e: unknown) { fail(e, "Failed to save carousel draft"); } finally { setBusy(false); }
  }

  async function aiWriteAllSlides() {
    setBusy(true); setErr(null); setDone(null);
    try {
      if (!carouselTopic.trim()) throw new Error("Give the carousel a topic first (previous step).");
      const count = carouselStyle === "general" ? 7 : carouselStyle === "tutorial" ? 10 : 9;
      const res = await apiPostJson<{ slides: EditSlide[] }>("/manual/carousel/ai-write", {
        agent_id: Number(agentId), topic: carouselTopic.trim(), count,
      });
      setEditSlides(res.slides);
      setCarousel((cur) => cur ?? {
        slides: [], judge: null, publishable: true, caption: editCaption,
        topic: carouselTopic.trim(), style: carouselStyle,
        keyword: carouselKeyword, hook_formula: carouselHook,
      });
      setCarouselDirty(true);
      setDraftPostIds([]);
      setDone("AI wrote the slides — edit any of them, then Save draft to preview and quality-check.");
    } catch (e: unknown) { fail(e, "AI could not write the slides — your text is unchanged"); } finally { setBusy(false); }
  }

  async function aiRewriteSlide(i: number) {
    setBusy(true); setErr(null);
    try {
      const sl = editSlides[i];
      const res = await apiPostJson<{ heading: string; body: string }>("/manual/carousel/ai-rewrite", {
        agent_id: Number(agentId), topic: carouselTopic.trim(), kind: "slide",
        heading: sl.heading, body: sl.body,
      });
      setEditSlides((cur) => cur.map((row, k) => k === i ? { ...row, heading: res.heading, body: res.body } : row));
      setCarouselDirty(true);
    } catch (e: unknown) { fail(e, "AI rewrite failed — slide unchanged"); } finally { setBusy(false); }
  }

  async function aiRewriteIntro() {
    setBusy(true); setErr(null);
    try {
      const res = await apiPostJson<{ caption: string }>("/manual/carousel/ai-rewrite", {
        agent_id: Number(agentId), topic: carouselTopic.trim(), kind: "intro", caption: editCaption,
      });
      setEditCaption(res.caption);
      setCarouselDirty(true);
    } catch (e: unknown) { fail(e, "AI rewrite failed — caption unchanged"); } finally { setBusy(false); }
  }

  async function publishCarousel(publishNow: boolean) {
    setBusy(true); setErr(null); setDone(null);
    try {
      if (!carousel && editSlides.length < 2) throw new Error("Draft the slides first.");
      if (!checkedPageIds.length) throw new Error("Pick at least one page.");
      // Publish-the-draft: save edits first (re-checks unless typed), then
      // publish those exact saved posts — nothing is regenerated.
      let ids = draftPostIds;
      let publishable = carousel?.publishable ?? true;
      if (carouselDirty || !ids.length) {
        const saved = await saveCarouselDraft();
        ids = saved.ids;
        publishable = saved.publishable;
      }
      if (!publishable) throw new Error("This carousel did not pass the quality check — it cannot be posted. Edit the slides and save again.");
      const { scheduled_time } = scheduleArg();
      const res = await apiPostJson<{ posts: CreatedPost[] }>("/manual/carousel/publish-draft", {
        agent_id: Number(agentId), post_ids: ids,
        publish_now: publishNow, scheduled_time: publishNow ? null : scheduled_time,
      });
      complete(publishNow
        ? `Carousel published to ${res.posts.length} post(s): ${res.posts.map((x) => `#${x.id} (${x.post_status})`).join(", ")}.`
        : `Carousel scheduled for ${scheduledLocal}: ${res.posts.length} post(s): ${res.posts.map((x) => `#${x.id}`).join(", ")}.`);
    } catch (e: unknown) { fail(e, "Failed to publish carousel"); } finally { setBusy(false); }
  }

  function repostBody(publishNow: boolean): Record<string, unknown> {
    if (!selectedAgent) throw new Error("Select an agent / influencer first.");
    if (!shotUrl.trim()) throw new Error("Paste the post URL to screenshot.");
    if (!shotCaption.trim()) throw new Error("Write a caption first (1–2 sentences of your own).");
    const { scheduled_time } = scheduleArg();
    return {
      agent_id: Number(agentId),
      page_ids: checkedPageIds,
      url: shotUrl.trim(),
      caption: shotCaption.trim(),
      handle: shotHandle.trim() || undefined,
      scheduled_time,
      publish_now: publishNow,
    };
  }

  async function captureRepost() {
    setBusy(true); setErr(null); setDone(null); setRepost(null);
    try {
      // Preview: capture once and save draft posts carrying that exact
      // capture; nothing is published or scheduled yet.
      const res = await apiPostJson<RepostResult>("/manual/screenshot-repost", { ...repostBody(false), scheduled_time: null });
      setRepost(res);
      setDone("Screenshot captured — check the handle and timestamp are visible, then post or schedule below.");
    } catch (e: unknown) { fail(e, "Screenshot repost failed"); } finally { setBusy(false); }
  }

  async function publishRepost(publishNow: boolean) {
    setBusy(true); setErr(null); setDone(null);
    try {
      if (!repost) throw new Error("Capture a screenshot draft first.");
      if (!repost.posts?.length) throw new Error("Capture a screenshot draft first.");
      // Publish the exact previewed capture: the saved draft rows are
      // published as-is — no re-capture, no duplicate draft.
      const { scheduled_time } = scheduleArg();
      const res = await apiPostJson<{ posts: CreatedPost[] }>("/manual/screenshot-repost/publish-draft", {
        agent_id: Number(agentId), post_ids: repost.posts.map((p) => p.id),
        publish_now: publishNow, scheduled_time: publishNow ? null : scheduled_time,
      });
      complete(publishNow
        ? `Repost published to ${res.posts.length} post(s): ${res.posts.map((p) => `#${p.id} (${p.post_status})`).join(", ")}.`
        : `Repost scheduled for ${scheduledLocal}: ${res.posts.length} post(s): ${res.posts.map((p) => `#${p.id}`).join(", ")}.`);
    } catch (e: unknown) { fail(e, "Failed to publish repost"); } finally { setBusy(false); }
  }

  const loadKeywords = useCallback(async (id: string) => {
    if (!id) { setKeywords([]); setKeywordLive(null); return; }
    try {
      const [list, live] = await Promise.all([
        apiGetJson<{ keywords: KeywordRow[] }>(`/manual/keywords?agent_id=${id}`),
        apiGetJson<KeywordLive>(`/manual/keywords/live?agent_id=${id}`),
      ]);
      setKeywords(list.keywords);
      setKeywordLive(live);
    } catch {
      setKeywords([]);
      setKeywordLive(null);
    }
  }, []);

  useEffect(() => {
    if (mode === "keywords") void loadKeywords(agentId);
  }, [mode, agentId, loadKeywords]);

  async function addKeyword() {
    setBusy(true); setErr(null); setDone(null);
    try {
      if (!kwKeyword.trim()) throw new Error("Type a keyword (one word, 2–12 letters/digits).");
      await apiPostJson("/manual/keywords", {
        agent_id: Number(agentId),
        keyword: kwKeyword.trim(),
        reply_text: kwReply.trim() || "Sent! Check your DMs.",
        dm_text: kwDm.trim(),
        action: kwAction.trim() || "dm_guide",
        post_id: kwPostId.trim() ? Number(kwPostId) : undefined,
      });
      setKwKeyword(""); setKwDm(""); setKwPostId("");
      await loadKeywords(agentId);
      setDone("Keyword saved.");
    } catch (e: unknown) { fail(e, "Failed to save keyword"); } finally { setBusy(false); }
  }

  async function saveKeywordEdit() {
    setBusy(true); setErr(null); setDone(null);
    try {
      if (!editingKw) throw new Error("Pick a keyword to edit first.");
      await apiPatchJson(`/manual/keywords/${editingKw.id}`, {
        reply_text: editReply.trim(),
        dm_text: editDm.trim(),
        action: editAction.trim() || "dm_guide",
        active: editActive,
      });
      setEditingKw(null);
      await loadKeywords(agentId);
      setDone("Keyword updated.");
    } catch (e: unknown) { fail(e, "Failed to update keyword"); } finally { setBusy(false); }
  }

  async function toggleKeyword(row: KeywordRow) {
    setBusy(true); setErr(null); setDone(null);
    try {
      await apiPatchJson(`/manual/keywords/${row.id}`, { active: !row.active });
      await loadKeywords(agentId);
    } catch (e: unknown) { fail(e, "Failed to update keyword"); } finally { setBusy(false); }
  }

  useEffect(() => { void loadPages(agentId); }, [agentId, loadPages]);
  useEffect(() => {
    apiGetJson<{ templates: TemplateRef[] }>("/templates")
      .then((res) => setTemplates(res.templates))
      .catch(() => setTemplates([]));
    apiGetJson<{ templates: VideoTemplateRef[] }>("/templates/video")
      .then((res) => {
        setVideoTemplates(res.templates);
        const dflt = res.templates.find((t) => t.default);
        if (dflt) setVideoTemplate(dflt.key);
      })
      .catch(() => setVideoTemplates([]));
  }, []);

  /** Terminal success: show the wizard completion state only — the old
      done banner would repeat the same text above it. */
  function complete(msg: string) {
    setDone(null);
    setCompleted(msg);
  }

  function fail(e: unknown, fallback: string) {
    setErr(readableError(e, fallback));
  }

  function scheduleArg(): { scheduled_time: string | null } {
    if (!scheduledLocal) return { scheduled_time: null };
    const utc = localInputToUtc(scheduledLocal, timezone);
    if (new Date(utc).getTime() <= Date.now()) throw new Error("Choose a future date and time before scheduling.");
    return { scheduled_time: utc };
  }

  async function submitManualPost(text: string, opts: { publishNow: boolean; draft?: boolean }) {
    if (!selectedAgent) throw new Error("Select an agent / influencer first.");
    if (!checkedPageIds.length) throw new Error("Pick at least one page.");
    if (!text.trim()) throw new Error("Write some text first.");
    if (templateId && uploadedUrl) throw new Error("Choose either a template image or your uploaded media, not both.");
    // Save Draft means draft — a schedule time left in Setup must not
    // silently turn it into a scheduled post.
    const { scheduled_time } = opts.draft ? { scheduled_time: null } : scheduleArg();
    const body = {
      agent_id: Number(agentId),
      page_ids: checkedPageIds,
      text: text.trim(),
      template_id: templateId || undefined,
      media_url: uploadedUrl || undefined,
      scheduled_time,
      publish_now: opts.publishNow,
      story_share: effectiveStoryShare,
    };
    const res = await postIdempotent<{ posts: CreatedPost[] }>("/manual/typed", body);
    return res;
  }

  async function createTyped(kind: "draft" | "schedule" | "publish") {
    setBusy(true); setErr(null); setDone(null);
    try {
      const res = await submitManualPost(typedText, { publishNow: kind === "publish", draft: kind === "draft" });
      if (res) {
        complete(kind === "schedule"
          ? `Scheduled ${res.posts.length} post(s) for ${scheduledLocal}: ${res.posts.map((p) => `#${p.id}`).join(", ")}.`
          : `Saved ${res.posts.length} post(s): ${res.posts.map((p) => `#${p.id} (${p.post_status})`).join(", ")}. Your own words — no quality score.`);
      }
    } catch (e: unknown) { fail(e, "Failed to save post"); } finally { setBusy(false); }
  }

  async function approveDraft(publishNow: boolean) {
    setBusy(true); setErr(null); setDone(null);
    try {
      if (!draft) throw new Error("Generate a draft first.");
      if (!checkedPageIds.length) throw new Error("Pick at least one page.");
      const { scheduled_time } = scheduleArg();
      const res = await postIdempotent<{ posts: CreatedPost[]; judge: Judge }>("/manual/draft/approve", {
        agent_id: Number(agentId),
        page_ids: checkedPageIds,
        text: draftText.trim(),
        template_id: templateId || undefined,
        media_url: uploadedUrl || undefined,
        scheduled_time,
        publish_now: publishNow,
        story_share: effectiveStoryShare,
      });
      complete(`Approved (quality score ${res.judge.score}/100) — ${res.posts.length} post(s): ${res.posts.map((p) => `#${p.id} (${p.post_status})`).join(", ")}.`);
    } catch (e: unknown) { fail(e, "Failed to approve draft"); } finally { setBusy(false); }
  }

  async function generatePromptDraft() {
    setBusy(true); setErr(null); setDone(null); setDraft(null);
    try {
      const res = await apiPostJson<DraftResult>("/manual/draft", { agent_id: Number(agentId), topic });
      setDraft(res);
      setDraftText(res.draft);
      if (!res.publishable) setErr(`Draft did not pass the quality check (${res.judge.score}/100): ${res.judge.reasons.join(" ")} — edit it and approve to re-check, or regenerate.`);
    } catch (e: unknown) { fail(e, "Failed to generate draft"); } finally { setBusy(false); }
  }

  async function generateLinkDraft() {
    setBusy(true); setErr(null); setDone(null); setDraft(null);
    try {
      const res = await apiPostJson<DraftResult>("/manual/link", { agent_id: Number(agentId), url: linkUrl });
      setDraft(res);
      setDraftText(res.draft);
      if (!res.publishable) setErr(`Draft did not pass the quality check (${res.judge.score}/100): ${res.judge.reasons.join(" ")} — edit it and approve to re-check, or try another link.`);
    } catch (e: unknown) { fail(e, "Failed to fetch or summarise the link"); } finally { setBusy(false); }
  }

  async function generateVideo() {
    setBusy(true); setErr(null); setDone(null); setVideoResult(null);
    try {
      if (!checkedPageIds.length) throw new Error("Pick a Page first — the finished video becomes a draft post for that Page.");
      const res = await apiPostJson<VideoResult>("/manual/ai-video", {
        agent_id: Number(agentId),
        page_id: checkedPageIds[0],
        prompt: videoPrompt.trim() || undefined,
        url: mode === "video" && linkUrl.trim() ? linkUrl.trim() : undefined,
        video_template: videoTemplate,
        render_style: videoRenderStyle === "ai" ? "ai" : undefined,
      });
      setVideoResult(res);
      complete(`Video ready: ${res.video_path} (${res.duration_seconds}s).${res.estimated_cost_usd != null ? ` Estimated cost: $${res.estimated_cost_usd} (${res.clip_count} clips, ${res.provider ?? "fal.ai"}).` : ""}`);
    } catch (e: unknown) { fail(e, "AI video failed"); } finally { setBusy(false); }
  }

  /** Proposal 1: enqueue a background AI-video job and poll its status.
   * The quality check still runs first inside the job — a failing script
   * never starts a paid generation — and the job row records the
   * failure, so the UI shows the reason instead of hanging. */
  async function enqueueAiVideo() {
    setBusy(true); setErr(null); setDone(null); setVideoResult(null);
    setAiVideoJobId(null); setAiVideoJob(null);
    try {
      if (!checkedPageIds.length) throw new Error("Pick a Page first — the finished video becomes a draft post for that Page.");
      const res = await apiPostJson<{ job_id: number; status: string }>(`/manual/ai-video/jobs`, {
        agent_id: Number(agentId),
        page_id: checkedPageIds[0],
        prompt: videoPrompt.trim() || undefined,
        url: mode === "video" && linkUrl.trim() ? linkUrl.trim() : undefined,
        video_template: videoTemplate,
      });
      setAiVideoJobId(res.job_id);
      setDone(`Working on it — job #${res.job_id} started — polling for the finished video…`);
    } catch (e: unknown) { fail(e, "Failed to start the background video job"); } finally { setBusy(false); }
  }

  const loadRecentAiVideoJobs = useCallback(async () => {
    try {
      const res = await apiGetJson<{ jobs: AiVideoJobStatus[] }>(`/manual/ai-video/jobs?limit=10`);
      setRecentAiVideoJobs(res.jobs || []);
    } catch { /* list is a convenience; the job box still works */ }
  }, []);

  useEffect(() => { if (mode === "video") void loadRecentAiVideoJobs(); }, [mode, loadRecentAiVideoJobs]);

  async function resumeAiVideoJob(job: AiVideoJobStatus) {
    setBusy(true); setErr(null); setDone(null);
    try {
      const res = await apiPostJson<AiVideoJobStatus>(`/manual/ai-video/jobs/${job.job_id}/resume`, {});
      setAiVideoJob(res); setAiVideoJobId(res.job_id);
      setDone(`Resumed job #${res.job_id} — polling for the finished video…`);
      void loadRecentAiVideoJobs();
    } catch (e: unknown) { fail(e, "Could not resume the video job"); } finally { setBusy(false); }
  }

  function previewAiVideoJob(job: AiVideoJobStatus) {
    setPreviewJob(job);
    if (job.result) setVideoResult(job.result);
  }

  useEffect(() => {
    if (!aiVideoJobId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setInterval> | null = null;
    const poll = async () => {
      try {
        const res = await apiGetJson<AiVideoJobStatus>(`/manual/ai-video/jobs/${aiVideoJobId}`);
        if (cancelled) return;
        setAiVideoJob(res);
        if (res.status === "done") {
          if (timer) clearInterval(timer);
          const r = res.result;
          if (r) {
            setVideoResult(r);
            complete(`Video ready: ${r.video_path} (${r.duration_seconds}s).${r.estimated_cost_usd != null ? ` Estimated cost: $${r.estimated_cost_usd} (${r.clip_count} clips, ${r.provider ?? res.provider}).` : ""}${res.post_id ? ` Draft post #${res.post_id}.` : ""}`);
          } else {
            setDone(`Working on it — job #${res.job_id} finished: ${res.video_path ?? ""}`);
          }
          void loadRecentAiVideoJobs();
        } else if (res.status === "failed") {
          if (timer) clearInterval(timer);
          setErr(`Background video job failed: ${res.error || "unknown error"} — nothing was published. Use Resume below to re-run it.`);
          void loadRecentAiVideoJobs();
        }
      } catch { /* keep polling on transient errors */ }
    };
    void poll();
    timer = setInterval(() => void poll(), 5000);
    return () => { cancelled = true; if (timer) clearInterval(timer); };
  }, [aiVideoJobId, loadRecentAiVideoJobs]);

  async function runShorts() {
    setBusy(true); setErr(null); setDone(null); setShortsStatus(null);
    try {
      const res = await apiPostJson<{ task_id: string }>("/manual/long-to-shorts", {
        agent_id: Number(agentId),
        ...(shortsIsUrl ? { source_url: shortsSource.trim() } : { source_path: shortsSource.trim() }),
        own_or_licensed: shortsOwn,
        top_n: 3,
      });
      setShortsTaskId(res.task_id);
      setDone(`Started (task ${res.task_id}). Looking for your clips…`);
    } catch (e: unknown) { fail(e, "Could not start making clips"); } finally { setBusy(false); }
  }

  useEffect(() => {
    if (!shortsTaskId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setInterval> | null = null;
    const poll = async () => {
      try {
        const res = await apiGetJson<{ state: string; result?: { ok?: boolean; clips?: { index: number; path?: string; error?: string }[]; note?: string; error?: string } }>(`/manual/long-to-shorts/${shortsTaskId}`);
        if (cancelled) return;
        setShortsStatus(res);
        if (res.state === "SUCCESS") {
          if (timer) clearInterval(timer);
          setDone(res.result?.ok ? `Shorts ready: ${(res.result.clips || []).length} clip(s).` : `Making clips finished with a problem: ${res.result?.error || res.result?.note || "unknown"}`);
        }
      } catch { /* keep polling on transient errors */ }
    };
    void poll();
    timer = setInterval(() => void poll(), 5000);
    return () => { cancelled = true; if (timer) clearInterval(timer); };
  }, [shortsTaskId]);

  async function shortsClipToDraft(clipIndex: number) {
    setBusy(true); setErr(null);
    try {
      if (!shortsTaskId) throw new Error("Make clips first.");
      if (!checkedPageIds.length) throw new Error("Pick a Page first — the clip becomes a draft post for that Page.");
      const res = await apiPostJson<{ post: CreatedPost }>(`/manual/long-to-shorts/${shortsTaskId}/draft`, {
        agent_id: Number(agentId), page_id: checkedPageIds[0], clip_index: clipIndex,
      });
      setShortsDrafts((cur) => ({ ...cur, [clipIndex]: res.post.id }));
      setDone(`Clip ${clipIndex} saved as draft post #${res.post.id} — nothing published.`);
    } catch (e: unknown) { fail(e, "Could not save the clip as a draft"); } finally { setBusy(false); }
  }

  async function uploadFile(file: File) {
    // Honest cap: the whole request is limited to 16 MB end to end.
    if (file.size > 16 * 1024 * 1024 - 64 * 1024) {
      setErr("That file is over the 16 MB upload cap. Choose a smaller file.");
      return;
    }
    setBusy(true); setErr(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/backend/manual/upload", { method: "POST", credentials: "same-origin", body: form, signal: AbortSignal.timeout(120000) }).catch((cause: unknown) => { throw friendlyNetworkError(cause, "POST"); });
      if (!res.ok) throw new Error(friendlyApiError(res.status, await res.text()));
      const body = (await res.json()) as { url: string };
      setUploadedUrl(body.url);
      setDone("Upload ready — it will be attached to your post.");
    } catch (e: unknown) { fail(e, "Upload failed"); } finally { setBusy(false); }
  }

  const pageCheckboxes = (
    <fieldset className="space-y-1">
      <legend className="text-xs text-muted">Pages (this agent&apos;s selected pages)</legend>
      {selectedPages.length === 0 ? (
        <p className="text-xs text-muted-2">No pages selected for this agent — pick pages in the agent or influencer editor first.</p>
      ) : selectedPages.map((p) => (
        <label key={p.id} className="flex items-center gap-2 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-xs text-foreground/70">
          <input
            type="checkbox"
            checked={checkedPageIds.includes(p.id)}
            onChange={(e) => setCheckedPageIds((cur) => e.target.checked ? [...cur, p.id] : cur.filter((id) => id !== p.id))}
          />
          {p.page_name || p.page_id} ({p.platform})
        </label>
      ))}
    </fieldset>
  );

  const scheduleField = (
    <label className="block text-xs text-muted">
      Schedule time (optional — applies to every manual flow)
      <input
        type="datetime-local"
        value={scheduledLocal}
        onChange={(e) => setScheduledLocal(e.target.value)}
        className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
      />
    </label>
  );

  const templateField = (
    <label className="block text-xs text-muted">
      Quote template (optional — renders the text as an image)
      <select
        value={templateId}
        onChange={(e) => setTemplateId(e.target.value)}
        className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
      >
        <option value="">No template (text only)</option>
        {templates.map((t) => (
          <option key={t.id} value={t.id}>{t.name} — {t.description}</option>
        ))}
      </select>
    </label>
  );

  const subscoreLine = (judge: Judge | null | undefined) => {
    const s = judge?.subscores;
    if (!s) return null;
    const fmt = (v: number | null | undefined) => (typeof v === "number" ? Math.round(v).toString() : "—");
    return (
      <div className="mt-2 text-xs opacity-80">
        Sub-scores (ranking signal, not a prediction): hook {fmt(s.hook)} · flow {fmt(s.flow)} · value {fmt(s.value)} · trend {fmt(s.trend)} · composite {fmt(s.composite)}
      </div>
    );
  };

  const carouselJudgeBox = carousel ? (
    carousel.judge ? (
      <div className={`mt-3 rounded-xl border p-3 text-sm ${carousel.judge.passed ? "border-emerald-300/20 bg-emerald-300/10 text-success" : "border-amber-300/20 bg-amber-300/10 text-warning"}`}>
        <div className="font-medium">Quality score: {carousel.judge.score}/100 — {carousel.judge.passed ? "passed" : "failed"}</div>
        <ul className="mt-1 list-disc pl-5 text-xs">
          {carousel.judge.reasons.map((r, i) => <li key={i}>{r}</li>)}
        </ul>
        {subscoreLine(carousel.judge)}
      </div>
    ) : (
      <div className="mt-3 rounded-xl border border-stroke bg-inset p-3 text-sm text-foreground/70">
        Your own words — no quality score (typed carousel).
      </div>
    )
  ) : null;

  const repostJudgeBox = repost ? (
    <div className={`mt-3 rounded-xl border p-3 text-sm ${repost.judge.passed ? "border-emerald-300/20 bg-emerald-300/10 text-success" : "border-amber-300/20 bg-amber-300/10 text-warning"}`}>
      <div className="font-medium">Quality score: {repost.judge.score}/100 — {repost.judge.passed ? "passed" : "failed"}</div>
      <ul className="mt-1 list-disc pl-5 text-xs">
        {repost.judge.reasons.map((r, i) => <li key={i}>{r}</li>)}
      </ul>
      {subscoreLine(repost.judge)}
    </div>
  ) : null;

  const judgeBox = draft ? (
    <div className={`mt-3 rounded-xl border p-3 text-sm ${draft.judge.passed ? "border-emerald-300/20 bg-emerald-300/10 text-success" : "border-amber-300/20 bg-amber-300/10 text-warning"}`}>
      <div className="font-medium">Quality score: {draft.judge.score}/100 — {draft.judge.passed ? "passed" : "failed"}</div>
      <ul className="mt-1 list-disc pl-5 text-xs">
        {draft.judge.reasons.map((r, i) => <li key={i}>{r}</li>)}
      </ul>
      {subscoreLine(draft.judge)}
      {draft.source_url ? <div className="mt-2 text-xs">Source: {draft.source_title || draft.source_url}</div> : null}
      {draft.source_excerpt ? <div className="mt-1 text-xs opacity-80">Excerpt: {draft.source_excerpt.slice(0, 200)}…</div> : null}
    </div>
  ) : null;

  // Wizard state lives in the parent, so Back never loses typed input.
  // Steps 0-1 are shared (Setup, What to make); the rest belong to the
  // chosen mode. Changing mode resets the mode-step index to 0 but keeps
  // every typed input.
  const MODE_STEPS: Record<Mode, WizardStepDef[]> = {
    type: [
      { id: "write", label: "Write", hint: "Your own words — no quality check." },
      { id: "style", label: "Style", hint: "Quote template and media (optional)." },
      { id: "review", label: "Review & publish", hint: "Check the text, pages and schedule, then save, schedule or publish." },
    ],
    prompt: [
      { id: "input", label: "Input", hint: "Give the AI a topic to draft from." },
      { id: "review", label: "Review draft", hint: "Quality score, edit the draft, pick a template." },
      { id: "decide", label: "Decide", hint: "Approve as a draft, schedule it, or publish now." },
    ],
    link: [
      { id: "input", label: "Input", hint: "Paste an article URL to fetch and summarise." },
      { id: "review", label: "Review draft", hint: "Quality score, edit the draft, pick a template." },
      { id: "decide", label: "Decide", hint: "Approve as a draft, schedule it, or publish now." },
    ],
    video: [
      { id: "prompt", label: "Prompt / link", hint: "A topic, or an article URL to turn into a video." },
      { id: "template", label: "Template", hint: "Pick a visual system by looking at the frames." },
      { id: "generate", label: "Generate & result", hint: "Render the video, then check the result." },
    ],
    shorts: [
      { id: "source", label: "Source", hint: "A URL, or a path to a video on the server." },
      { id: "run", label: "Run & clips", hint: "Start it and watch the clips appear." },
    ],
    carousel: [
      { id: "topic", label: "Topic & style", hint: "Topic, style, keyword and cover-hook formula." },
      { id: "ideas", label: "Ideas", hint: "One idea per body slide." },
      { id: "draft", label: "Draft & review", hint: "Draft the slides, check the quality score." },
      { id: "publish", label: "Publish", hint: "Schedule the carousel or publish it now." },
    ],
    screenshot: [
      { id: "url", label: "URL & caption", hint: "A public post URL and your own caption." },
      { id: "capture", label: "Capture & review", hint: "Capture the screenshot and check it before posting." },
      { id: "publish", label: "Publish", hint: "Schedule the repost or publish it now." },
    ],
    keywords: [
      { id: "keywords", label: "Keywords", hint: "Keyword → reply + DM. Replies are not sending yet." },
    ],
  };
  const steps: WizardStepDef[] = [
    { id: "setup", label: "Setup", hint: "Pick the agent / influencer, its pages, and an optional schedule time." },
    { id: "choose", label: "What to make", hint: "Pick one — you can make something else when you finish." },
    ...MODE_STEPS[mode],
  ];
  const lastStep = steps.length - 1;
  const modeStep = Math.max(0, step - 2);
  const isLastStep = step === lastStep;
  const showCompletion = completed !== null && isLastStep;

  function goTo(index: number) {
    if (index < 0 || index >= steps.length || index > furthest) return;
    setCompleted(null);
    setStep(index);
  }
  function nextStep() {
    const n = Math.min(step + 1, lastStep);
    setFurthest((f) => Math.max(f, n));
    setStep(n);
  }
  function prevStep() {
    setCompleted(null);
    setStep((s) => Math.max(0, s - 1));
  }
  function chooseMode(m: Mode) {
    setMode(m);
    setErr(null);
    setDone(null);
    setCompleted(null);
    setStep(2);
    setFurthest(2);
  }
  function makeSomethingElse() {
    setCompleted(null);
    setErr(null);
    setDone(null);
    setStep(1);
    setFurthest(1);
  }

  // Per-step Next gating. The in-step action (Generate, Capture, Draft…)
  // stays on its own step; Next only moves forward.
  let nextDisabled = false;
  let nextHidden = false;
  if (step === 0) {
    nextDisabled = !agentId;
  } else if (step === 1) {
    nextHidden = true;
  } else if (mode === "type") {
    if (modeStep === 0) nextDisabled = !typedText.trim();
    else if (modeStep === 2) nextHidden = true;
  } else if (mode === "prompt" || mode === "link") {
    if (modeStep === 0) nextDisabled = !draft;
    else if (modeStep === 1) nextDisabled = !draftText.trim();
    else nextHidden = true;
  } else if (mode === "video") {
    if (modeStep === 0) nextDisabled = !videoPrompt.trim() && !linkUrl.trim();
    else if (modeStep === 2) nextHidden = true;
  } else if (mode === "shorts") {
    if (modeStep === 0) nextDisabled = !shortsSource.trim();
    else nextHidden = true;
  } else if (mode === "carousel") {
    if (modeStep === 0) nextDisabled = !carouselTopic.trim();
    else if (modeStep === 1) nextDisabled = carouselIdeasPayload().length === 0 && editSlides.length < 2;
    else if (modeStep === 2) nextDisabled = !carousel && editSlides.length < 2;
    else nextHidden = true;
  } else if (mode === "screenshot") {
    if (modeStep === 0) nextDisabled = !shotUrl.trim() || !shotCaption.trim();
    else if (modeStep === 1) nextDisabled = !repost;
    else nextHidden = true;
  } else {
    nextHidden = true; // keywords: a manager, not a flow
  }

  const summaryPages = checkedPageIds.length
    ? selectedPages.filter((p) => checkedPageIds.includes(p.id)).map((p) => p.page_name || p.page_id).join(", ")
    : "No pages selected";
  const summarySchedule = scheduledLocal || "Not set";

  const reviewSummary = (text: string) => (
    <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
      <div className="font-medium text-foreground/85">Summary</div>
      <p className="mt-1 whitespace-pre-wrap break-words">{text || "(empty)"}</p>
      <p className="mt-2">Pages: {summaryPages}</p>
      <p>Schedule: {summarySchedule}</p>
      <p>Story: {effectiveStoryShare ? "also share to Story" : "feed only"}</p>
    </div>
  );

  return (
    <section id="manual" className="scroll-mt-12 space-y-4">
      <h2 className="text-lg font-semibold">Manual Studio — do it by hand</h2>
      <p className="text-sm text-muted">
        Whatever the AI can do, you can do by hand here. Typed posts are your own words (no quality check);
        AI-assisted drafts are quality-checked and held until you approve them. Scheduled posts appear on the Scheduler page.
      </p>

      <div className="mx-auto w-full max-w-3xl rounded-2xl border border-stroke bg-surface p-5">
        <WizardProgress steps={steps} current={step} furthest={furthest} onStep={goTo} />
        {err ? <div className="mt-3 rounded-xl border border-rose-300/20 bg-rose-300/10 p-3 text-xs text-danger">{err}</div> : null}
        {done ? <div className="mt-3 rounded-xl border border-emerald-300/20 bg-emerald-300/10 p-3 text-xs text-success">{done}</div> : null}

        <div className="mt-4 space-y-3">
          {step === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Setup — agent / influencer, pages &amp; schedule</div>
              <label className="block text-xs text-muted">
                Agent / Influencer
                <select
                  value={agentId}
                  onChange={(e) => setAgentId(e.target.value)}
                  disabled={busy}
                  className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                >
                  {agents.map((a) => (
                    <option key={a.id} value={String(a.id)}>{a.name} (#{a.id})</option>
                  ))}
                  {agents.length === 0 ? <option value="">No agents yet</option> : null}
                </select>
              </label>
              {pageCheckboxes}
              {scheduleField}
              <label className="flex min-h-11 items-center gap-2 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-xs text-foreground/70">
                <input type="checkbox" checked={effectiveStoryShare} onChange={(e) => setStoryShare(e.target.checked)} />
                Also share to Story (feed post still carries the caption)
              </label>
            </div>
          ) : null}

          {step === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">What to make</div>
              <p className="text-xs text-muted-2">Pick one to start. The setup above (agent / influencer, pages, schedule) is shared across all of them.</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {MODES.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => chooseMode(m.id)}
                    className="min-h-11 rounded-xl border border-stroke bg-inset px-4 py-3 text-left hover:bg-inset-2"
                  >
                    <span className="block text-sm font-medium">{m.label}</span>
                    <span className="block text-xs text-muted-2">{m.hint}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {step >= 2 && showCompletion ? (
            <WizardDone title="Done" message={completed ?? undefined}>
              <button type="button" onClick={makeSomethingElse} className="action action-primary">Make something else</button>
              <button type="button" onClick={() => setCompleted(null)} className="action">Back to review</button>
            </WizardDone>
          ) : null}

          {step >= 2 && !showCompletion && mode === "type" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Type a post</div>
              <textarea
                aria-label="Type a post"
                value={typedText}
                onChange={(e) => setTypedText(e.target.value)}
                rows={8}
                placeholder="Type your post by hand…"
                className="w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              />
              <label className="block text-xs text-muted">
                Attach media (image / video, up to 16 MB)
                <input
                  type="file"
                  accept="image/*,video/*"
                  disabled={busy}
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) void uploadFile(f); }}
                  className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground"
                />
              </label>
              {uploadedUrl ? (
                <div className="text-xs text-foreground/70">
                  Attached: <span className="break-all">{uploadedUrl}</span>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {uploadedUrl.match(/\.(png|jpe?g|gif|webp)$/i) ? <img src={mediaPreviewUrl(uploadedUrl)} alt="Uploaded media" className="mt-2 max-h-48 rounded-xl border border-stroke" /> : null}
                  <button type="button" onClick={() => setUploadedUrl(null)} className="ml-2 underline">Remove</button>
                </div>
              ) : null}
              <HashtagSuggestions caption={typedText} onChange={setTypedText} agentId={agentId ? Number(agentId) : null} />
              <p className="text-xs text-muted">Typed posts skip the quality check — they are your words. Safety checks (banned phrases, hashtag spam) still apply.</p>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "type" && modeStep === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Style — quote template</div>
              {templateField}
              <p className="text-xs text-muted-2">
                {scheduledLocal
                  ? `Schedule time set: ${scheduledLocal} (${timezone}).`
                  : "No schedule time set — saving creates an unscheduled draft. Add one in Setup if you want to schedule."}
              </p>
              {typedText ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div className="font-medium text-foreground/85">Your text</div>
                  <p className="mt-1 whitespace-pre-wrap break-words">{typedText}</p>
                </div>
              ) : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "type" && modeStep === 2 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Review &amp; publish</div>
              {reviewSummary(typedText)}
              <div className="flex flex-col gap-2 sm:flex-row">
                <button type="button" onClick={() => void createTyped("draft")} disabled={busy || !typedText.trim()} className="min-h-11 flex-1 rounded-xl border border-stroke bg-inset px-4 py-2 text-sm hover:bg-inset-2 disabled:opacity-50">Save draft</button>
                <button type="button" onClick={() => void createTyped("schedule")} disabled={busy || !typedText.trim() || !scheduledLocal} className="min-h-11 flex-1 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">Schedule</button>
                <button type="button" onClick={() => { if (window.confirm("Publish this post to Facebook now?")) void createTyped("publish"); }} disabled={busy || !typedText.trim()} className="min-h-11 flex-1 rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-2 text-sm text-success hover:bg-emerald-300/15 disabled:opacity-50">Publish now</button>
              </div>
              <p className="text-xs text-muted">Typed posts skip the quality check — they are your words. Safety checks (banned phrases, hashtag spam) still apply.</p>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "prompt" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Prompt → draft</div>
              <label className="block text-xs text-muted">
                Topic / prompt
                <textarea value={topic} onChange={(e) => setTopic(e.target.value)} rows={4} placeholder="e.g. Why the Moon is drifting away from Earth" className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <button type="button" onClick={() => void generatePromptDraft()} disabled={busy || !topic.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Generating…" : "Generate draft"}</button>
              {draft ? <p className="text-xs text-success">Draft ready — continue to review it.</p> : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "link" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Link → post</div>
              <label className="block text-xs text-muted">
                Article URL
                <input value={linkUrl} onChange={(e) => setLinkUrl(e.target.value)} placeholder="https://example.com/article" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <button type="button" onClick={() => void generateLinkDraft()} disabled={busy || !linkUrl.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Fetching…" : "Fetch & draft"}</button>
              {draft ? <p className="text-xs text-success">Draft ready — continue to review it.</p> : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && (mode === "prompt" || mode === "link") && modeStep === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Review draft</div>
              {judgeBox}
              <textarea aria-label="Review draft" value={draftText} onChange={(e) => setDraftText(e.target.value)} rows={8} className="w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              <HashtagSuggestions caption={draftText} onChange={setDraftText} agentId={agentId ? Number(agentId) : null} />
              {templateField}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && (mode === "prompt" || mode === "link") && modeStep === 2 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Decide — approve this draft</div>
              {reviewSummary(draftText)}
              <div className="flex flex-col gap-2 sm:flex-row">
                <button type="button" onClick={() => void approveDraft(false)} disabled={busy || !draftText.trim()} className="min-h-11 flex-1 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">Approve — save draft</button>
                <button type="button" onClick={() => void approveDraft(false)} disabled={busy || !draftText.trim() || !scheduledLocal} className="min-h-11 flex-1 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">Approve — schedule</button>
                <button type="button" onClick={() => { if (window.confirm("Publish this approved draft now?")) void approveDraft(true); }} disabled={busy || !draftText.trim()} className="min-h-11 flex-1 rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-2 text-sm text-success hover:bg-emerald-300/15 disabled:opacity-50">Approve — publish now</button>
              </div>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "video" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Prompt / link → AI video</div>
              <p className="text-xs text-muted-2">Script → voice → edit (9:16, captions burned in). Needs an LLM key for the script and a running Kokoro TTS service for the voice — without them you get a clear error, never a fake video.</p>
              <label className="block text-xs text-muted">
                Prompt / topic
                <textarea value={videoPrompt} onChange={(e) => setVideoPrompt(e.target.value)} rows={3} placeholder="e.g. Why the Moon is drifting away" className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <label className="block text-xs text-muted">
                …or an article URL to turn into a video
                <input value={linkUrl} onChange={(e) => setLinkUrl(e.target.value)} placeholder="https://example.com/article" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "video" && modeStep === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Video template — pick by looking, not by name</div>
              <p className="text-xs text-muted">Each template is a visual system — framing, captions, cut rhythm, colour. Pick by looking.</p>
              {videoTemplates.length ? (
                <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                  {videoTemplates.map((t) => (
                    <button key={t.key} type="button" onClick={() => setVideoTemplate(t.key)} className={`overflow-hidden rounded-xl border text-left ${videoTemplate === t.key ? "border-foreground/60 ring-1 ring-foreground/40" : "border-stroke hover:border-stroke-2"}`}>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={`/api/backend${t.thumbnail_url}`} alt={`${t.name} — real frame from a test render`} className="aspect-[9/16] w-full object-cover" />
                      <span className="block px-2 py-1.5 text-xs font-semibold text-foreground/90">{t.name}{t.default ? " · default" : ""}</span>
                      <span className="block px-2 pb-2 text-xs leading-tight text-muted-2">{t.description}</span>
                    </button>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs text-muted">Video templates could not be loaded — the render will use the default.</p>
              )}
              <label className="block text-xs text-muted">
                Render
                <select value={videoRenderStyle} onChange={(e) => setVideoRenderStyle(e.target.value)} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2">
                  <option value="local">Made on this server (colour background)</option>
                  <option value="ai">AI video — hosted engine (default: fal.ai, paid per second)</option>
                </select>
              </label>
              {videoRenderStyle === "ai" ? (
                <>
                  <p className="text-xs text-muted-2">Hosted video service, about $0.05 per second at 480p — one ~5 s clip per beat, chained for longer scripts. The engine is set up by your admin. The quality check runs first — a failing script never starts a paid video. Without the engine&apos;s API key you get a clear error and nothing is charged.</p>
                  <label className="flex items-center gap-2 text-xs text-foreground/70">
                    <input type="checkbox" checked={videoBackground} onChange={(e) => setVideoBackground(e.target.checked)} />
                    Generate in background (recommended — a long video takes 15–30 min on the hosted queue; the Studio polls for it instead of holding one request open)
                  </label>
                </>
              ) : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "video" && modeStep === 2 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Generate &amp; result</div>
              <BatchLimitsNote kind="video" />
              <p className="text-xs text-muted-2">Prompt: {videoPrompt.trim() || "(from link)"} · Template: {videoTemplate} · Render: {videoRenderStyle === "ai" ? "AI video (hosted engine)" : "Local render"}{videoRenderStyle === "ai" && videoBackground ? " · Background job" : ""}</p>
              {videoRenderStyle === "ai" && videoBackground ? (
                <button type="button" onClick={() => void enqueueAiVideo()} disabled={busy || (!videoPrompt.trim() && !linkUrl.trim())} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Starting background job…" : "Generate video in background"}</button>
              ) : (
                <button type="button" onClick={() => void generateVideo()} disabled={busy || (!videoPrompt.trim() && !linkUrl.trim())} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Rendering video… (this takes a while)" : "Generate video"}</button>
              )}
              {aiVideoJob ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div>Working on it — job #{aiVideoJob.job_id}: <span className="font-mono">{aiVideoJob.status}</span> ({aiVideoJob.progress}%) · made with: <span className="font-mono">{aiVideoJob.provider}</span></div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-surface-2">
                    <div className="h-full rounded-full bg-foreground/60" style={{ width: `${aiVideoJob.progress}%` }} />
                  </div>
                  {aiVideoJob.status === "running" || aiVideoJob.status === "pending" ? <div className="mt-2">Rendering in the background — you can leave this page; the finished video will be here when you come back.</div> : null}
                  {aiVideoJob.status === "failed" ? <div className="mt-2 text-danger">Failed: {aiVideoJob.error || "unknown error"}</div> : null}
                  {aiVideoJob.status === "done" && aiVideoJob.estimated_cost_usd != null ? <div className="mt-2">Estimated cost: ${aiVideoJob.estimated_cost_usd}</div> : null}
                  {aiVideoJob.can_resume ? (
                    <button type="button" onClick={() => void resumeAiVideoJob(aiVideoJob)} disabled={busy} className="mt-2 min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">
                      Resume job #{aiVideoJob.job_id}{aiVideoJob.interrupted ? " (interrupted)" : ""}
                    </button>
                  ) : null}
                  {aiVideoJob.can_preview ? (
                    <button type="button" onClick={() => previewAiVideoJob(aiVideoJob)} className="mt-2 min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2">
                      Preview video
                    </button>
                  ) : null}
                </div>
              ) : null}
              {recentAiVideoJobs.length ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div className="font-medium text-foreground/85">Recent video jobs</div>
                  {recentAiVideoJobs.map((j) => (
                    <div key={j.job_id} className="mt-2 flex flex-wrap items-center gap-2">
                      <span>#{j.job_id} · {j.interrupted ? "interrupted" : j.status} ({j.progress}%){j.error ? ` — ${j.error}` : ""}</span>
                      {j.can_resume ? (
                        <button type="button" onClick={() => void resumeAiVideoJob(j)} disabled={busy} className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-1 text-xs hover:bg-surface-2 disabled:opacity-50">Resume</button>
                      ) : null}
                      {j.can_preview ? (
                        <button type="button" onClick={() => previewAiVideoJob(j)} className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-1 text-xs hover:bg-surface-2">Preview</button>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : null}
              {previewJob ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div className="font-medium text-foreground/85">Preview — job #{previewJob.job_id}</div>
                  {(() => {
                    const path = previewJob.video_path || previewJob.result?.video_path || "";
                    const playable = path.startsWith("/media-files/") || path.startsWith("http");
                    return playable ? (
                      <video src={mediaPreviewUrl(path)} controls className="mt-2 w-full max-w-md rounded-xl border border-stroke" />
                    ) : (
                      <div className="mt-1 break-all">Video file: {path || "(path unavailable)"}</div>
                    );
                  })()}
                  {previewJob.post_id ? <div className="mt-1">Draft post: #{previewJob.post_id}</div> : null}
                </div>
              ) : null}
              {videoResult ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div>Video: <span className="break-all">{videoResult.video_path}</span> ({videoResult.duration_seconds}s)</div>
                  {videoResult.video_template ? <div className="mt-1">Template: <span className="font-mono">{videoResult.video_template}</span>{videoResult.template_key ? <> · captions: <span className="font-mono">{videoResult.template_key}</span></> : null}</div> : null}
                  {videoResult.estimated_cost_usd != null ? <div className="mt-1">Estimated cost: ${videoResult.estimated_cost_usd} ({videoResult.clip_count} clips, {videoResult.provider ?? "fal.ai"})</div> : null}
                  {videoResult.post_id ? <div className="mt-1">Draft post: #{videoResult.post_id}</div> : null}
                  {videoResult.script ? <div className="mt-2">Hook: {videoResult.script.hook}<br />Beats: {videoResult.script.beats.join(" / ")}</div> : null}
                </div>
              ) : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "shorts" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Long video → shorts</div>
              <p className="text-xs text-muted-2">Transcribes the video, picks the best moments, and cuts vertical captioned clips for your review — nothing here publishes.</p>
              <label className="flex items-center gap-2 text-xs text-foreground/70">
                <input type="checkbox" checked={shortsIsUrl} onChange={(e) => setShortsIsUrl(e.target.checked)} />
                Source is a URL (otherwise a path on the server)
              </label>
              <label className="block text-xs text-muted">
                {shortsIsUrl ? "Video URL" : "Server path to the video"}
                <input value={shortsSource} onChange={(e) => setShortsSource(e.target.value)} placeholder={shortsIsUrl ? "https://example.com/video.mp4" : "Paste a link to your video"} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <label className="flex items-center gap-2 text-xs text-foreground/70">
                <input type="checkbox" checked={shortsOwn} onChange={(e) => setShortsOwn(e.target.checked)} />
                This is my own, licensed, or public-domain video (required to use a video link)
              </label>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "shorts" && modeStep === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Run &amp; clips</div>
              <p className="text-xs text-muted-2">Source: <span className="break-all">{shortsSource}</span> ({shortsIsUrl ? "URL" : "server path"})</p>
              <button type="button" onClick={() => void runShorts()} disabled={busy || !shortsSource.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Starting…" : "Make clips"}</button>
              {shortsStatus ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div>Task state: {shortsStatus.state}</div>
                  {shortsStatus.result?.note ? <div className="mt-1">{shortsStatus.result.note}</div> : null}
                  {shortsStatus.result?.error ? <div className="mt-1 text-danger">{shortsStatus.result.error}</div> : null}
                  {(shortsStatus.result?.clips || []).map((c) => (
                    <div key={c.index} className="mt-2 flex flex-wrap items-center gap-2">
                      <span>Clip {c.index}: {c.path ? <span className="break-all">{c.path}</span> : <span className="text-danger">{c.error || "failed"}</span>}</span>
                      {c.path && !shortsDrafts[c.index] ? (
                        <button type="button" onClick={() => void shortsClipToDraft(c.index)} disabled={busy} className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-1 text-xs hover:bg-surface-2 disabled:opacity-50">Save as draft post</button>
                      ) : null}
                      {shortsDrafts[c.index] ? <span>Draft post #{shortsDrafts[c.index]}</span> : null}
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "carousel" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Create carousel</div>
              <p className="text-xs text-muted-2">
                Topic + one idea per body slide → a 7-role set (cover, second hook, stake, body per
                idea, proof, summary, keyword-CTA end). The cover hook is built from the formula
                you pick and validated to 5–10 words. AI-assisted carousels are quality-checked and
                held on failure; tick “my own words” to skip the quality check, like a typed post.
              </p>
              <label className="block text-xs text-muted">
                Topic
                <input value={carouselTopic} onChange={(e) => setCarouselTopic(e.target.value)} placeholder="e.g. Weekly meal prep" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-xs text-muted">
                  Style
                  <select value={carouselStyle} onChange={(e) => { setCarouselStyle(e.target.value); }} className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2">
                    {CAROUSEL_STYLES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                  </select>
                </label>
                <label className="block text-xs text-muted">
                  Comment keyword (one word, 2–12 letters/digits)
                  <input value={carouselKeyword} onChange={(e) => setCarouselKeyword(e.target.value.toUpperCase())} placeholder="GUIDE" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 font-mono text-sm text-foreground outline-none focus:border-stroke-2" />
                </label>
              </div>
              <label className="block text-xs text-muted">
                Cover-hook formula
                <select value={carouselHook} onChange={(e) => setCarouselHook(e.target.value)} className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2">
                  {HOOK_FORMULAS.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
                </select>
              </label>
              <label className="flex items-center gap-2 text-xs text-foreground/70">
                <input type="checkbox" checked={carouselTyped} onChange={(e) => setCarouselTyped(e.target.checked)} />
                These slides are my own words — skip the quality check (typed flow)
              </label>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "carousel" && modeStep === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Ideas — one per body slide (heading ≤ 8 words, body ≤ 140 chars)</div>
              {carouselIdeas.map((idea, i) => (
                <div key={i} className="flex gap-2">
                  <input
                    aria-label={`Idea ${i + 1} heading`}
                    value={idea.heading}
                    onChange={(e) => setCarouselIdeas((cur) => cur.map((row, k) => k === i ? { ...row, heading: e.target.value } : row))}
                    placeholder={`Idea ${i + 1} heading`}
                    className="min-w-0 flex-1 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                  />
                  <input
                    aria-label={`Idea ${i + 1} body (optional)`}
                    value={idea.body}
                    onChange={(e) => setCarouselIdeas((cur) => cur.map((row, k) => k === i ? { ...row, body: e.target.value } : row))}
                    placeholder="Body (optional)"
                    className="min-w-0 flex-1 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                  />
                  <button type="button" onClick={() => setCarouselIdeas((cur) => cur.filter((_, k) => k !== i))} disabled={carouselIdeas.length <= 1} className="min-h-11 rounded-xl border border-stroke bg-inset px-3 py-2 text-sm hover:bg-inset-2 disabled:opacity-50">Remove</button>
                </div>
              ))}
              <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void aiWriteAllSlides()}
                disabled={busy || !carouselTopic.trim()}
                className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50"
              >
                {busy ? "AI writing…" : "AI write all slides"}
              </button>
              <button
                type="button"
                onClick={() => setCarouselIdeas((cur) => [...cur, { heading: "", body: "" }])}
                disabled={carouselIdeas.length >= (CAROUSEL_STYLES.find((s) => s.key === carouselStyle)?.maxIdeas ?? 4)}
                className="min-h-11 rounded-xl border border-stroke bg-inset px-4 py-2 text-sm hover:bg-inset-2 disabled:opacity-50"
              >
                Add idea
              </button>
              </div>
              {editSlides.length >= 2 ? <p className="text-xs text-success">AI slides ready ({editSlides.length}) — continue to Draft &amp; review to edit them.</p> : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "carousel" && modeStep === 2 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Draft, edit &amp; review</div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => void draftCarousel()} disabled={busy || !carouselTopic.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Working…" : "Draft slides from ideas"}</button>
                <button type="button" onClick={() => void aiWriteAllSlides()} disabled={busy || !carouselTopic.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">AI write all slides</button>
                {editSlides.length >= 2 ? (
                  <button type="button" onClick={() => void onSaveCarouselDraft()} disabled={busy} className="min-h-11 rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-2 text-sm text-success hover:bg-emerald-300/15 disabled:opacity-50">
                    {carouselDirty ? "Save draft (unsaved edits)" : draftPostIds.length ? "Draft saved ✓ — save again" : "Save draft"}
                  </button>
                ) : null}
              </div>
              {carouselJudgeBox}
              {editSlides.length ? (
                <>
                  <p className="text-xs text-muted-2">Edit any slide, reorder, add or remove (2–10 slides). Save draft to re-render previews; publishing uses the saved slides exactly.</p>
                  <div className="space-y-3">
                    {editSlides.map((sl, i) => (
                      <div key={i} className="rounded-xl border border-stroke bg-inset p-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-medium text-foreground/85">Slide {i + 1} · {sl.role}</span>
                          <span className="ml-auto flex flex-wrap gap-1">
                            <button type="button" aria-label={`Move slide ${i + 1} up`} disabled={busy || i === 0} onClick={() => { setEditSlides((cur) => { const n = [...cur]; [n[i - 1], n[i]] = [n[i], n[i - 1]]; return n; }); setCarouselDirty(true); }} className="min-h-11 min-w-11 rounded-lg border border-stroke bg-inset-2 px-2 text-sm disabled:opacity-50">↑</button>
                            <button type="button" aria-label={`Move slide ${i + 1} down`} disabled={busy || i === editSlides.length - 1} onClick={() => { setEditSlides((cur) => { const n = [...cur]; [n[i + 1], n[i]] = [n[i], n[i + 1]]; return n; }); setCarouselDirty(true); }} className="min-h-11 min-w-11 rounded-lg border border-stroke bg-inset-2 px-2 text-sm disabled:opacity-50">↓</button>
                            <button type="button" disabled={busy} onClick={() => void aiRewriteSlide(i)} className="min-h-11 rounded-lg border border-stroke bg-inset-2 px-3 text-xs disabled:opacity-50">AI rewrite</button>
                            <button type="button" disabled={busy || editSlides.length <= 2} onClick={() => { setEditSlides((cur) => cur.filter((_, k) => k !== i)); setCarouselDirty(true); }} className="min-h-11 rounded-lg border border-stroke bg-inset-2 px-3 text-xs disabled:opacity-50">Remove</button>
                          </span>
                        </div>
                        {sl.media_url && !carouselDirty ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={mediaPreviewUrl(sl.media_url)} alt={`${sl.role} slide preview`} className="mt-2 w-full max-w-xs rounded-xl border border-stroke" />
                        ) : null}
                        <label className="mt-2 block text-xs text-muted">
                          Heading
                          <input value={sl.heading} onChange={(e) => { setEditSlides((cur) => cur.map((row, k) => k === i ? { ...row, heading: e.target.value } : row)); setCarouselDirty(true); }} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                        </label>
                        <label className="mt-2 block text-xs text-muted">
                          Body
                          <textarea value={sl.body} rows={2} onChange={(e) => { setEditSlides((cur) => cur.map((row, k) => k === i ? { ...row, body: e.target.value } : row)); setCarouselDirty(true); }} className="mt-1 w-full resize-y rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                        </label>
                      </div>
                    ))}
                  </div>
                  <button type="button" disabled={busy || editSlides.length >= 10} onClick={() => { setEditSlides((cur) => [...cur, { role: "body", heading: "", body: "" }]); setCarouselDirty(true); }} className="min-h-11 rounded-xl border border-stroke bg-inset px-4 py-2 text-sm hover:bg-inset-2 disabled:opacity-50">Add slide</button>
                  <label className="block text-xs text-muted">
                    Caption / intro (posted with the carousel)
                    <textarea value={editCaption} rows={4} onChange={(e) => { setEditCaption(e.target.value); setCarouselDirty(true); }} className="mt-1 w-full resize-y rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                  </label>
                  <button type="button" disabled={busy} onClick={() => void aiRewriteIntro()} className="min-h-11 rounded-xl border border-stroke bg-inset px-4 py-2 text-sm hover:bg-inset-2 disabled:opacity-50">AI rewrite intro</button>
                  <HashtagSuggestions
                    caption={editCaption}
                    onChange={(next) => { setEditCaption(next); setCarouselDirty(true); }}
                    agentId={agentId ? Number(agentId) : null}
                    defaultPlatform="instagram"
                  />
                  <label className="flex min-h-11 items-center gap-2 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-xs text-foreground/70">
                    <input type="checkbox" checked={effectiveStoryShare} onChange={(e) => { setStoryShare(e.target.checked); setCarouselDirty(true); }} />
                    Also share cover to Story
                    <span className="text-muted-2">(agent default: {agentStoryDefault ? "on" : "off"}; Facebook Stories show the cover image only — no caption or link back)</span>
                  </label>
                </>
              ) : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "carousel" && modeStep === 3 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Publish</div>
              <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                <div className="font-medium text-foreground/85">Summary</div>
                <p className="mt-1">Topic: {carouselTopic}</p>
                <p>Style: {carouselStyle} · Slides: {editSlides.length} · {carousel?.publishable ? "Passed the quality check" : "Not yet drafted / held by the quality check"}</p>
                <p>Draft: {draftPostIds.length && !carouselDirty ? `saved (${draftPostIds.map((i) => `#${i}`).join(", ")}) — these exact slides will post` : "unsaved edits will be saved first, then posted exactly as saved"}</p>
                <p>Story: {effectiveStoryShare ? "cover also shared to Story" : "feed only"}</p>
                <p>Pages: {summaryPages}</p>
                <p>Schedule: {summarySchedule}</p>
      <p>Story: {effectiveStoryShare ? "also share to Story" : "feed only"}</p>
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <button type="button" onClick={() => void publishCarousel(false)} disabled={busy || editSlides.length < 2 || !scheduledLocal} className="min-h-11 flex-1 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">Schedule carousel</button>
                <button type="button" onClick={() => { if (window.confirm("Publish this carousel now?")) void publishCarousel(true); }} disabled={busy || editSlides.length < 2} className="min-h-11 flex-1 rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-2 text-sm text-success hover:bg-emerald-300/15 disabled:opacity-50">Publish now</button>
              </div>
              {carousel && !carousel.publishable ? <p className="text-xs text-warning">Held by the quality check — fix the topic or ideas and draft again. Nothing was posted.</p> : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "screenshot" && modeStep === 0 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Screenshot repost</div>
              <p className="text-xs text-muted-2">
                Snapshot a public post, add your own caption (1–2 sentences — the caption is
                quality-checked with the credit line), and post it as an image/story. Max about 1
                screenshot-repost in 5 posts: the guard refuses and tells you how many original
                posts to write first. The URL must be public — private or login-required links
                are rejected with a clear error, and nothing is captured.
              </p>
              <label className="block text-xs text-muted">
                Public post URL
                <input value={shotUrl} onChange={(e) => setShotUrl(e.target.value)} placeholder="https://www.instagram.com/p/…" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <label className="block text-xs text-muted">
                Your caption (1–2 sentences)
                <textarea value={shotCaption} onChange={(e) => setShotCaption(e.target.value)} rows={3} placeholder="Your own take on this post…" className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
              <label className="block text-xs text-muted">
                Author handle (only if it cannot be read from the URL)
                <input value={shotHandle} onChange={(e) => setShotHandle(e.target.value)} placeholder="@someone" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
              </label>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "screenshot" && modeStep === 1 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Capture &amp; review</div>
              <button type="button" onClick={() => void captureRepost()} disabled={busy || !shotUrl.trim() || !shotCaption.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">{busy ? "Capturing…" : "Capture draft"}</button>
              {repost ? (
                <>
                  <div className="space-y-2">
                    <p className="text-xs font-medium text-foreground/80">
                      Check this capture before posting: the original author&apos;s handle and the
                      post timestamp must be visible in the image.
                    </p>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={mediaPreviewUrl(repost.preview_url)} alt="Captured post screenshot" className="w-full max-w-md rounded-xl border border-stroke" />
                    <p className="break-all text-xs text-muted-2">Source: {repost.source_url}</p>
                    <p className="text-xs text-foreground/70">Caption: {repost.caption}</p>
                    <p className="text-xs text-foreground/70">Credit line: {repost.credit_line}</p>
                  </div>
                  {repostJudgeBox}
                </>
              ) : null}
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "screenshot" && modeStep === 2 ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Publish</div>
              {repost ? (
                <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
                  <div className="font-medium text-foreground/85">Summary</div>
                  <p className="mt-1">Caption: {repost.caption}</p>
                  <p>Credit line: {repost.credit_line}</p>
                  <p>Source: <span className="break-all">{repost.source_url}</span></p>
                  <p>Pages: {summaryPages}</p>
                  <p>Schedule: {summarySchedule}</p>
      <p>Story: {effectiveStoryShare ? "also share to Story" : "feed only"}</p>
                </div>
              ) : null}
              <div className="flex flex-col gap-2 sm:flex-row">
                <button type="button" onClick={() => void publishRepost(false)} disabled={busy || !scheduledLocal} className="min-h-11 flex-1 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">Schedule repost</button>
                <button type="button" onClick={() => { if (window.confirm("Publish this screenshot repost now?")) void publishRepost(true); }} disabled={busy} className="min-h-11 flex-1 rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-2 text-sm text-success hover:bg-emerald-300/15 disabled:opacity-50">Publish now</button>
              </div>
              <p className="text-xs text-muted">Publishing uses the exact screenshot you previewed — it is not captured again.</p>
            </div>
          ) : null}

          {step >= 2 && !showCompletion && mode === "keywords" ? (
            <div className="space-y-3">
              <div className="text-sm text-muted">Comment keywords — {selectedAgent?.name || "no agent selected"}</div>
              <p className="text-xs text-muted-2">
                When someone comments a keyword on a post, the agent replies in public and
                DMs the guide. Keywords are live for every post unless scoped to one post id.
              </p>
              {keywordLive ? (
                <div className={`rounded-xl border p-3 text-sm ${keywordLive.ready_to_reply ? "border-amber-300/20 bg-amber-300/10 text-warning" : "border-stroke bg-inset text-foreground/70"}`}>
                  <div className="font-medium">
                    {keywordLive.ready_to_reply
                      ? "Not yet sending — no live DM sender is wired in this build, so no reply goes out automatically."
                      : "Not yet sending — needs Page + messages access."}
                  </div>
                  <p className="mt-1 text-xs opacity-80">{keywordLive.reason}</p>
                  <p className="mt-1 text-xs">
                    Live keywords: {keywordLive.live_keywords.length ? keywordLive.live_keywords.join(", ") : "none"}
                  </p>
                </div>
              ) : null}
              <div className="space-y-2">
                {keywords.length === 0 ? <p className="text-xs text-muted-2">No keywords for this agent yet. Add one in Growth so commenters can ask for a guide by typing a word.</p> : null}
                {keywords.map((k) => (
                  <div key={k.id} className="rounded-xl border border-stroke bg-inset px-3 py-2 text-xs text-foreground/70">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span><span className="font-mono text-sm text-foreground">{k.keyword}</span> · {k.action} · {k.active ? "active" : "paused"}{k.post_id ? ` · post #${k.post_id}` : " · all posts"}</span>
                      <span className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => { setEditingKw(k); setEditReply(k.reply_text); setEditDm(k.dm_text); setEditAction(k.action); setEditActive(k.active); }}
                          className="underline"
                        >
                          Edit
                        </button>
                        <button type="button" onClick={() => void toggleKeyword(k)} disabled={busy} className="underline disabled:opacity-50">
                          {k.active ? "Pause" : "Activate"}
                        </button>
                      </span>
                    </div>
                    <div className="mt-1">Reply: {k.reply_text}</div>
                    {k.dm_text ? <div className="mt-0.5">DM: {k.dm_text}</div> : null}
                    {editingKw?.id === k.id ? (
                      <div className="mt-2 space-y-2">
                        <label className="block">
                          Public reply
                          <input value={editReply} onChange={(e) => setEditReply(e.target.value)} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                        </label>
                        <label className="block">
                          DM text
                          <input value={editDm} onChange={(e) => setEditDm(e.target.value)} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                        </label>
                        <div className="flex gap-2">
                          <label className="block flex-1">
                            Action
                            <input value={editAction} onChange={(e) => setEditAction(e.target.value)} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                          </label>
                          <label className="flex items-end gap-2 pb-2">
                            <input type="checkbox" checked={editActive} onChange={(e) => setEditActive(e.target.checked)} />
                            Active
                          </label>
                        </div>
                        <div className="flex gap-2">
                          <button type="button" onClick={() => void saveKeywordEdit()} disabled={busy} className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-1.5 text-sm hover:bg-surface-2 disabled:opacity-50">Save</button>
                          <button type="button" onClick={() => setEditingKw(null)} className="min-h-11 rounded-xl border border-stroke bg-inset px-3 py-1.5 text-sm hover:bg-inset-2">Cancel</button>
                        </div>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
              <div className="space-y-2 rounded-xl border border-stroke bg-inset p-3">
                <div className="text-xs text-muted">Add a keyword</div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <label className="block text-xs text-muted">
                    Keyword (one word, 2–12 letters/digits)
                    <input value={kwKeyword} onChange={(e) => setKwKeyword(e.target.value.toUpperCase())} placeholder="GUIDE" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 font-mono text-sm text-foreground outline-none focus:border-stroke-2" />
                  </label>
                  <label className="block text-xs text-muted">
                    Action
                    <input value={kwAction} onChange={(e) => setKwAction(e.target.value)} placeholder="dm_guide" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 font-mono text-sm text-foreground outline-none focus:border-stroke-2" />
                  </label>
                </div>
                <label className="block text-xs text-muted">
                  Public reply
                  <input value={kwReply} onChange={(e) => setKwReply(e.target.value)} className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                </label>
                <label className="block text-xs text-muted">
                  DM text (sent with the guide)
                  <input value={kwDm} onChange={(e) => setKwDm(e.target.value)} placeholder="Here is the guide you asked for: …" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 font-mono text-sm text-foreground outline-none focus:border-stroke-2" />
                </label>
                <label className="block text-xs text-muted">
                  Scope to one post (optional post id — blank means every post)
                  <input value={kwPostId} onChange={(e) => setKwPostId(e.target.value)} placeholder="e.g. 42" inputMode="numeric" className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2" />
                </label>
                <button type="button" onClick={() => void addKeyword()} disabled={busy || !kwKeyword.trim()} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2 disabled:opacity-50">Add keyword</button>
              </div>
            </div>
          ) : null}
        </div>

        {!showCompletion ? (
          <div className="mt-4">
            <WizardNav
              onBack={prevStep}
              onNext={nextStep}
              nextLabel={step === 0 ? "Choose what to make" : "Next"}
              nextDisabled={nextDisabled}
              nextHidden={nextHidden}
              backHidden={step === 0}
              busy={busy}
            />
          </div>
        ) : null}
      </div>
    </section>
  );
}
