"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";

import {runJob, type Job} from "@/lib/jobs";
import {JobNotice} from "@/components/JobNotice";
import {MediaPreview} from "@/components/MediaPreview";
import {localInputToUtc} from "@/lib/display-time";

import { mediaPreviewUrl, apiPatchJson, apiPostJson } from "@/lib/api";
import { bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";
import { HookLibrary } from "@/components/HookLibrary";
import { BatchLimitsNote } from "@/components/GatewayHealth";
import { WizardDone, WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import type { WorkspaceAgent, WorkspacePage } from "@/lib/workspace";
import { DraftBanner, SearchableSelect, useAutosaveDraft } from "@/components/FormKit";
import { DateTimePresets } from "@/components/DateTimePresets";
import { useConfirm } from "@/components/FormKitConfirm";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

type ContentType =
  | "text_post"
  | "story_image"
  | "hashtags"
  | "caption"
  | "meme_post"
  | "quote_image"
  | "carousel_post"
  | "reel_script";

type ContentGenerateResponse = {
  agent_id: number;
  platform: "facebook";
  content_type: ContentType;
  topic: string;
  provider: string;
  output: Record<string, unknown>;
};

type MediaAssetResponse = {
  asset_id: number;
  agent_id: number;
  kind: "quote_image" | "meme" | "infographic" | "carousel_slide" | "twitter_style";
  provider: string;
  prompt: string;
  url?: string | null;
};

type CaptionABVariant = {
  id: string;
  label: string;
  change: string;
  text: string;
  judge_score: number;
  judge_passed: boolean;
  judge_reasons: string[];
  hook_score: number;
  hook_grade: string;
  rank: number;
};

type CaptionABResponse = {
  variants: CaptionABVariant[];
  recommended_id: string | null;
  margin: number | null;
  note: string;
};

type PostResponse = {
  id: number;
  agent_id: number;
  page_id: number;
  content: string;
  media_url?: string | null;
  content_type: string;
  post_status: string;
  scheduled_time?: string | null;
  published_time?: string | null;
};

const CONTENT_TYPES: ContentType[] = [
  "text_post", "story_image", "hashtags", "caption", "meme_post",
  "quote_image", "carousel_post", "reel_script",
];

/** Wave 69: generation POST/job results sanitised at the boundary.
 * Whole payload wrong = honest error + Generate again; output
 * fields of the wrong type never reach composeDraft/render. */
function cleanContentResult(raw: unknown, fallbackType: ContentType): ContentGenerateResponse {
  if (!isRec(raw) || !isRec(raw.output)) {
    throw new Error("Generation finished without usable content — nothing was posted. Try Generate again.");
  }
  const output: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(raw.output)) {
    if (typeof value === "string") output[key] = value.slice(0, 20000);
    else if (Array.isArray(value)) {
      output[key] = value
        .filter((v): v is string => typeof v === "string")
        .map((v) => v.slice(0, 5000));
    }
  }
  return {
    agent_id: num(raw.agent_id),
    platform: "facebook",
    content_type: CONTENT_TYPES.includes(raw.content_type as ContentType)
      ? (raw.content_type as ContentType) : fallbackType,
    topic: str(raw.topic, "", 1000),
    provider: str(raw.provider, "", 100),
    output,
  };
}

function cleanMediaResult(raw: unknown): MediaAssetResponse {
  if (!isRec(raw)) {
    throw new Error("Media generation finished without a usable image — nothing was posted. Try again.");
  }
  const url = typeof raw.url === "string" && raw.url ? raw.url.slice(0, 2000) : null;
  return {
    asset_id: num(raw.asset_id), agent_id: num(raw.agent_id),
    kind: (["quote_image", "meme", "infographic", "carousel_slide", "twitter_style"]
      .includes(raw.kind as string)
      ? raw.kind : "quote_image") as MediaAssetResponse["kind"],
    provider: str(raw.provider, "", 100),
    prompt: str(raw.prompt, "", 5000),
    url,
  };
}

function cleanPostResult(raw: unknown): PostResponse {
  if (!isRec(raw) || idNum(raw.id) === null) {
    throw new Error("The post may have been saved but its confirmation did not come back — check Saved content before saving again, so nothing is duplicated.");
  }
  return {
    id: idNum(raw.id) ?? 0, agent_id: num(raw.agent_id),
    page_id: num(raw.page_id), content: str(raw.content, "", 20000),
    media_url: typeof raw.media_url === "string" ? raw.media_url : null,
    content_type: str(raw.content_type, "", 50),
    post_status: str(raw.post_status, "draft", 50),
    scheduled_time: typeof raw.scheduled_time === "string" ? raw.scheduled_time : null,
    published_time: typeof raw.published_time === "string" ? raw.published_time : null,
  };
}

function joinHashtags(raw: unknown) {
  const tags = Array.isArray(raw) ? raw : [];
  const cleaned = tags
    .filter((t): t is string => typeof t === "string")
    .map((t) => t.trim())
    .filter(Boolean)
    .map((t) => (t.startsWith("#") ? t : `#${t.replace(/\s+/g, "")}`));
  return cleaned.length ? `\n\n${cleaned.join(" ")}` : "";
}

function composeDraft(res: ContentGenerateResponse) {
  const out = res.output || {};
  const get = (k: string) => out[k];

  if (res.content_type === "text_post") {
    const body = [...new Set(["hook", "insight", "body", "call_to_action"].map((k) => String(get(k) || "").trim()).filter(Boolean))].join("\n\n");
    return `${body}${joinHashtags(get("hashtags"))}`.trim();
  }
  if (res.content_type === "story_image") return String(get("story_text") || "").trim();
  if (res.content_type === "caption") {
    const caption = String(get("caption") || "").trim();
    return `${caption}${joinHashtags(get("hashtags"))}`.trim();
  }
  if (res.content_type === "hashtags") {
    return joinHashtags(get("hashtags")).trim();
  }
  if (res.content_type === "meme_post") {
    const caption = String(get("caption") || "").trim();
    return `${caption}${joinHashtags(get("hashtags"))}`.trim();
  }
  if (res.content_type === "quote_image") {
    const caption = String(get("caption") || "").trim();
    return `${caption}${joinHashtags(get("hashtags"))}`.trim();
  }
  if (res.content_type === "carousel_post") {
    const caption = String(get("caption") || "").trim();
    return `${caption}${joinHashtags(get("hashtags"))}`.trim();
  }
  if (res.content_type === "reel_script") {
    const caption = String(get("caption") || "").trim();
    const hook = String(get("hook") || "").trim();
    const beats = Array.isArray(get("beats"))
      ? (get("beats") as unknown[])
        .filter((x): x is string => typeof x === "string")
        .map((x) => `- ${x}`)
      : [];
    const cta = String(get("call_to_action") || "").trim();
    const body = [hook, beats.join("\n"), cta].filter(Boolean).join("\n\n");
    return `${caption ? `${caption}\n\n` : ""}${body}${joinHashtags(get("hashtags"))}`.trim();
  }
  return JSON.stringify(out, null, 2);
}

type Props = { agents: WorkspaceAgent[]; pages: WorkspacePage[]; accountZone: string; onCreated: () => void; onOpenSaved?: () => void };

export function StudioClient({ agents, pages, accountZone, onCreated, onOpenSaved }: Props) {
  const [locale] = useLocale();
  const [job,setJob]=useState<Job|null>(null);
  const createKeys = useRef(new Map<string, string>());
  const storyPreview = useRef<{ input: string; url: string } | null>(null);
  const [agentId, setAgentId] = useState(agents[0] ? String(agents[0].id) : "");

  const [topic, setTopic] = useState("");
  const [contentType, setContentType] = useState<ContentType>("text_post");
  const [loading, setLoading] = useState(false);
  const [out, setOut] = useState<ContentGenerateResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [draft, setDraft] = useState<string>("");
  const [scheduledLocal, setScheduledLocal] = useState<string>("");
  const [media, setMedia] = useState<MediaAssetResponse | null>(null);
  const [carouselMedia, setCarouselMedia] = useState<MediaAssetResponse[]>([]);
  const [quoteTemplate, setQuoteTemplate] = useState<string>("auto");
  const [quoteOverride, setQuoteText] = useState<string | null>(null);
  const quoteText = quoteOverride ?? draft.trim();
  const [quoteAttribution, setQuoteAttribution] = useState<string>("");
  const [quoteBackgroundPrompt, setQuoteBackgroundPrompt] = useState<string>("");
  const [alsoShareToStory, setAlsoShareToStory] = useState(false);
  const [creating, setCreating] = useState(false);
  const [captionAB, setCaptionAB] = useState<CaptionABResponse | null>(null);
  const [captionABLoading, setCaptionABLoading] = useState(false);
  const [captionABErr, setCaptionABErr] = useState<string | null>(null);
  // Wave 7 caption A/B auto-apply: opt-in per agent, default OFF.
  const [captionAutoApply, setCaptionAutoApply] = useState<boolean | null>(null);
  const [captionAutoApplyBusy, setCaptionAutoApplyBusy] = useState(false);
  const [captionAutoApplyNote, setCaptionAutoApplyNote] = useState<string | null>(null);
  const [created, setCreated] = useState<PostResponse | null>(null);
  const { ask, confirmElement } = useConfirm();
  const askPublish = (proceed: () => void) => ask({
    title: td(locale, "publishNowQ", "Publish this reviewed content to Facebook now?"),
    confirmLabel: td(locale, "publishNow", "Publish now"), onConfirm: proceed,
  });
  // Wave 17 autosave: topic + draft survive refresh/crash on this device.
  const autosaveValue = topic.trim() || draft.trim()
    ? JSON.stringify({ topic, draft, agentId, contentType, scheduledLocal }) : "";
  const { restored, savedAt, clearDraft, dismissRestored } =
    useAutosaveDraft("agentic:studio:ai-draft", autosaveValue, !created);
  const restoreAutosave = () => {
    if (!restored) return;
    try {
      const d = JSON.parse(restored) as { topic?: string; draft?: string; agentId?: string; contentType?: ContentType; scheduledLocal?: string };
      if (typeof d.topic === "string") setTopic(d.topic);
      if (typeof d.draft === "string") setDraft(d.draft);
      if (d.agentId && agents.some((a) => String(a.id) === d.agentId)) setAgentId(d.agentId);
      if (d.contentType) setContentType(d.contentType);
      if (typeof d.scheduledLocal === "string") setScheduledLocal(d.scheduledLocal);
      if (d.draft?.trim()) { setFurthest((f) => Math.max(f, 1)); }
    } catch { /* corrupted draft: ignore */ }
    dismissRestored();
  };

  const selectedAgent = useMemo(() => {
    const id = Number(agentId);
    return agents.find((a) => a.id === id) || null;
  }, [agents, agentId]);

  const pageId = selectedAgent?.page_id || 0;
  const selectedPage = pages.find((page) => page.id === pageId);
  const timezone = selectedAgent?.posting_schedule?.timezone || accountZone;
  const unsaved = draft.trim() && created?.content !== draft.trim();

  const captionAutoApplyAgentRef = useRef<number | null>(null);
  useEffect(() => {
    // Sync from the agent's guardrails once per agent selection; a
    // toggle in this panel is newer than the (stale) prop snapshot.
    if (!selectedAgent || captionAutoApplyAgentRef.current === selectedAgent.id) return;
    captionAutoApplyAgentRef.current = selectedAgent.id;
    const guardrails = (selectedAgent as { guardrails?: Record<string, unknown> }).guardrails;
    setCaptionAutoApply(guardrails?.caption_ab_auto_apply === true);
    setCaptionAutoApplyNote(null);
  }, [selectedAgent]);

  useEffect(() => {
    if (!unsaved) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  function generate() {
    if (!topic.trim() || !agentId) return;
    if (unsaved) {
      ask({
        title: "Replace your unsaved draft with newly generated content?",
        confirmLabel: "Replace draft", danger: true,
        onConfirm: () => void applyGenerate(),
      });
      return;
    }
    void applyGenerate();
  }

  async function applyGenerate() {
    setLoading(true);
    setErr(null);
    setCreated(null);
    try {
      const res = cleanContentResult(await runJob<unknown>("content", {
        agent_id: Number(agentId || 0),
        platform: "facebook",
        content_type: contentType,
        spec: {
          topic,
          tone: ["funny", "engaging", "short"],
          include_hook: true,
          include_insight: true,
          include_call_to_action: true,
          include_question: true,
        },
        max_chars: 600,
      }, setJob), contentType);
      setOut(res);
      setDraft(composeDraft(res));
      setMedia(null);
      setCarouselMedia([]);

      // Wave 13B: land on Review immediately — the extra "Review
      // draft" click after every generate was pure friction. Back
      // returns here with the topic intact.
      setFurthest((f) => Math.max(f, 1));
      setStep(1);
      if (res.content_type === "quote_image") {
        const o = res.output || {};
        setQuoteText(String(o["quote"] || "").trim());
        setQuoteAttribution(String(o["attribution"] || "").trim());
        setQuoteBackgroundPrompt(String(o["image_prompt"] || "").trim());
      }
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to generate");
    } finally {
      setLoading(false);
    }
  }

  async function compareCaptionAB() {
    if (!draft.trim()) return;
    setCaptionABLoading(true);
    setCaptionABErr(null);
    try {
      const raw: unknown = await apiPostJson("/workspace/caption-ab", {
        caption: draft,
        topic: topic.trim() || undefined,
        agent_id: agentId ? Number(agentId) : undefined,
      });
      // Wave 69: whole A/B payload wrong = honest error; bad
      // variants drop + count, good variants render.
      if (!isRec(raw) || !Array.isArray(raw.variants)) {
        throw new Error("Caption comparison could not be loaded — try Compare again in a moment.");
      }
      const cleaned = cleanRows(raw.variants, (row) => {
        const variantId = str(row.id, "", 100);
        const text = str(row.text, "", 10000);
        if (!variantId || !text) return null;
        return {
          id: variantId, label: str(row.label, "Variant", 200),
          change: str(row.change, "", 1000), text,
          judge_score: num(row.judge_score), judge_passed: bool(row.judge_passed),
          judge_reasons: Array.isArray(row.judge_reasons)
            ? row.judge_reasons.filter((r): r is string => typeof r === "string")
              .map((r) => r.slice(0, 500))
            : [],
          hook_score: num(row.hook_score),
          hook_grade: str(row.hook_grade, "", 20), rank: num(row.rank),
        } satisfies CaptionABVariant;
      }, (row) => row.id);
      setCaptionAB({
        variants: cleaned.rows,
        recommended_id: typeof raw.recommended_id === "string"
          ? raw.recommended_id : null,
        margin: typeof raw.margin === "number" ? raw.margin : null,
        note: str(raw.note, "", 1000)
          + (cleaned.dropped > 0 ? ` ${droppedNote(cleaned.dropped, "caption variant")}` : ""),
      });
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setCaptionABErr(msg || "Caption comparison failed");
    } finally {
      setCaptionABLoading(false);
    }
  }

  async function toggleCaptionAutoApply(enabled: boolean) {
    if (!agentId) return;
    setCaptionAutoApplyBusy(true);
    setCaptionAutoApplyNote(null);
    try {
      const raw: unknown = await apiPatchJson(
        "/workspace/caption-ab/auto-apply/opt-in",
        { agent_id: Number(agentId), enabled },
      );
      const applied = isRec(raw) && typeof raw.caption_ab_auto_apply === "boolean"
        ? raw.caption_ab_auto_apply : enabled;
      setCaptionAutoApply(applied);
      setCaptionAutoApplyNote(
        applied
          ? "Auto-apply is on for this agent: when a stronger opening line wins the quality check, it can replace the caption. Every change is recorded in Activity."
          : "Auto-apply off: captions are never rewritten automatically.",
      );
    } catch (e: unknown) {
      setCaptionAutoApplyNote(e instanceof Error ? e.message : "Could not update auto-apply.");
    } finally {
      setCaptionAutoApplyBusy(false);
    }
  }

  async function autoApplyCaption() {
    if (!agentId || draft.trim().length < 20) return;
    setCaptionAutoApplyBusy(true);
    setCaptionAutoApplyNote(null);
    try {
      const raw: unknown = await apiPostJson(
        "/workspace/caption-ab/auto-apply",
        { agent_id: Number(agentId), caption: draft, topic: topic.trim() || undefined },
      );
      if (!isRec(raw)) {
        throw new Error("Auto-apply could not be confirmed — your caption is unchanged.");
      }
      if (bool(raw.applied) && typeof raw.caption === "string" && raw.caption) {
        setDraft(raw.caption.slice(0, 20000));
      }
      setCaptionAutoApplyNote(str(raw.reason, "Auto-apply finished.", 1000));
    } catch (e: unknown) {
      setCaptionAutoApplyNote(e instanceof Error ? e.message : "Auto-apply failed.");
    } finally {
      setCaptionAutoApplyBusy(false);
    }
  }

  const suggestedMediaReq = useMemo(() => {
    if (!out) return null;
    const o = out.output || {};
    const get = (k: string) => o[k];
    if (out.content_type === "meme_post") {
      return {
        kind: "meme" as const,
        top_text: String(get("top_text") || "").trim(),
        bottom_text: String(get("bottom_text") || "").trim(),
        image_prompt: String(get("image_prompt") || "").trim() || undefined,
      };
    }
    if (out.content_type === "quote_image") {
      return {
        kind: "quote_image" as const,
        text: String(get("quote") || "").trim(),
        attribution: String(get("attribution") || "").trim() || undefined,
        image_prompt: String(get("image_prompt") || "").trim() || undefined,
      };
    }
    if (out.content_type === "carousel_post") {
      const slides = Array.isArray(get("slides")) ? (get("slides") as unknown[]) : [];
      return {
        kind: "carousel_slide" as const,
        title: String(get("title") || "").trim() || "Carousel",
        text: String(slides[0] || "").trim(),
        image_prompt: String(get("cover_image_prompt") || "").trim() || undefined,
      };
    }
    return null;
  }, [out]);

  const quoteTemplates = useMemo(
    () => [
      { id: "auto", label: "Auto (Agent selection)" },
      { id: "quote_1_black_serif_big", label: "1. Black serif (big)" },
      { id: "quote_2_white_minimal_left", label: "2. White minimal (left)" },
      { id: "quote_3_photo_bold_center", label: "3. Photo dark (center bold)" },
      { id: "quote_4_photo_bottom_center", label: "4. Photo dark (bottom)" },
      { id: "quote_5_paper_angle", label: "5. Paper angle" },
      { id: "quote_6_sunset_serif", label: "6. Sunset serif" },
      { id: "quote_7_handdrawn", label: "7. Handwritten" },
      { id: "quote_8_black_center", label: "8. Black center" },
      { id: "quote_9_white_center", label: "9. White center" },
      { id: "twitter_light", label: "Twitter card (light)" },
      { id: "twitter_dark", label: "Twitter card (dark)" },
    ],
    [],
  );

  const mediaJob = async (payload: unknown) =>
    cleanMediaResult(await runJob<unknown>("media", payload, setJob));

  async function generateMedia() {
    if (!suggestedMediaReq) return;
    setErr(null);
    setLoading(true);
    try {
      if (out?.content_type === "carousel_post") {
        const slides = Array.isArray(out.output.slides) ? out.output.slides.slice(0, 10) : [];
        if (slides.length < 2) throw new Error("A carousel needs at least two slides.");
        const assets: MediaAssetResponse[] = [];
        for (const text of slides) {
          assets.push(await mediaJob( {
            agent_id: Number(agentId), provider: "render", kind: "carousel_slide",
            size: "1024x1024", title: String(out.output.title || "Carousel"), text: String(text),
          }));
        }
        setCarouselMedia(assets);
        setMedia(assets[0]);
        return;
      }
      const res = await mediaJob( {
        agent_id: Number(agentId || 0),
        provider: "render",
        size: "1024x1024",
        ...suggestedMediaReq,
        ...(suggestedMediaReq.kind === "quote_image" && quoteTemplate !== "auto"
          ? { template: quoteTemplate }
          : {}),
      });
      setMedia(res);
      setCarouselMedia([]);
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to generate media");
    } finally {
      setLoading(false);
    }
  }

  async function renderQuoteCard() {
    // Backward-compatible handler name; now renders ANY template (quote templates + twitter templates).
    setErr(null);
    setLoading(true);
    setCarouselMedia([]);
    try {
      const a = selectedAgent;
      const text = quoteText.trim() || draft.trim() || " ";

      if (contentType === "story_image") {
        const asset = await mediaJob({
          agent_id: Number(agentId),
          kind: "twitter_style",
          provider: "render",
          size: "1080x1920",
          template: "twitter_dark",
          display_name: a?.name || "Agent",
          text: draft.trim() || text,
        });
        setMedia(asset);
        return;
      }

      // Twitter templates are rendered via the twitter_style renderer.
      if (quoteTemplate === "twitter_light" || quoteTemplate === "twitter_dark") {
        const res = await mediaJob( {
          agent_id: Number(agentId || 0),
          kind: "twitter_style",
          provider: "render",
          size: "1200x675",
          template: quoteTemplate,
          display_name: a?.name || "Agent",
          handle: a?.name ? `@${a.name.toLowerCase().replace(/[^a-z0-9_]+/g, "").slice(0, 15)}` : "@agent",
          verified: true,
          text: text,
        });
        setMedia(res);
        return;
      }

      // All other templates use quote_image.
      const res = await mediaJob( {
        agent_id: Number(agentId || 0),
        kind: "quote_image",
        provider: "render",
        size: "1024x1024",
        text: text,
        attribution: quoteAttribution.trim() || undefined,
        image_prompt: quoteBackgroundPrompt.trim() || undefined,
        ...(quoteTemplate !== "auto" ? { template: quoteTemplate } : {}),
      });
      setMedia(res);
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to render template");
    } finally {
      setLoading(false);
    }
  }

  async function createPost(mode: "draft" | "schedule" | "publish") {
    setCreating(true);
    setErr(null);
    try {
      if (!selectedAgent || !selectedPage) throw new Error("Select an agent connected to a Facebook Page.");
      if (!draft.trim()) throw new Error("Write or generate a draft before saving.");
      const scheduled_time = mode === "schedule" && scheduledLocal ? localInputToUtc(scheduledLocal, timezone) : null;
      if (mode === "schedule" && (!scheduled_time || new Date(scheduled_time).getTime() <= Date.now())) {
        throw new Error("Choose a future date and time before scheduling.");
      }
      if (out && (out.agent_id !== Number(agentId) || out.content_type !== contentType)) {
        throw new Error("Generate content for the selected agent and content type first.");
      }
      if (contentType === "carousel_post" && carouselMedia.length < 2) {
        throw new Error("Generate the carousel images before creating the post.");
      }
      if (media && media.agent_id !== selectedAgent.id) {
        throw new Error("Generate media for the selected agent.");
      }
      const isStoryOnly = contentType === "story_image";
      if (isStoryOnly && !media?.url) throw new Error("Render a Story preview before saving.");
      async function submitPost(payload: object) {
        const fingerprint = JSON.stringify(payload);
        const key = createKeys.current.get(fingerprint) || crypto.randomUUID();
        createKeys.current.set(fingerprint, key);
        return cleanPostResult(
          await apiPostJson<unknown>("/posts", { ...payload, idempotency_key: key }));
      }
      const res = await submitPost({
        agent_id: Number(agentId || 0),
        page_id: Number(pageId || 0),
        content: draft.trim(),
        media_url: media?.url || null,
        media_urls: contentType === "carousel_post" ? carouselMedia.map((asset) => asset.url).filter(Boolean) : [],
        content_type: isStoryOnly ? "story_image" : contentType === "carousel_post" ? "carousel_post" : (media?.url ? "image_post" : "text_post"),
        scheduled_time: mode === "schedule" ? scheduled_time : null,
        publish_now: mode === "publish",
        approved: mode !== "draft",
      });
      setCreated(res);
      clearDraft();
      onCreated();

      // Manual studio workflow: also create a Story post record next to the feed post.
      if (!isStoryOnly && alsoShareToStory && !(selectedAgent?.story_enabled && selectedAgent.story_share_all_posts)) {
        let storyUrl = media?.url || null;
        const previewInput = JSON.stringify([agentId, draft.trim()]);
        if (!storyUrl && storyPreview.current?.input === previewInput) storyUrl = storyPreview.current.url;
        if (!storyUrl) {
          const a = selectedAgent;
          const storyAsset = await mediaJob( {
            agent_id: Number(agentId || 0),
            kind: "twitter_style",
            provider: "render",
            size: "1080x1920",
            template: "twitter_dark",
            display_name: a?.name || "Agent",
            handle: a?.name ? `@${a.name.toLowerCase().replace(/[^a-z0-9_]+/g, "").slice(0, 15)}` : "@agent",
            verified: true,
            text: draft.trim() || " ",
          });
          storyUrl = storyAsset.url || null;
          if (storyUrl) storyPreview.current = { input: previewInput, url: storyUrl };
        }

        if (storyUrl) {
          await submitPost({
            agent_id: Number(agentId || 0),
            page_id: Number(pageId || 0),
            content: draft.trim(),
            media_url: storyUrl,
            content_type: "story_image",
            scheduled_time: mode === "schedule" ? scheduled_time : null,
            publish_now: mode === "publish",
            approved: mode !== "draft",
          });
          onCreated();
        }
      }
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to create post");
    } finally {
      setCreating(false);
    }
  }

  // Wizard state lives in the parent, so Back never loses typed input.
  const STEPS: WizardStepDef[] = [
    { id: "generate", label: td(locale, "aiStepGenerate", "Generate"), hint: td(locale, "aiStepGenerateHint", "Pick the agent and content type, give it a topic, and generate a draft.") },
    { id: "review", label: td(locale, "aiStepReview", "Review & media"), hint: td(locale, "aiStepReviewHint", "Edit the draft, add media, and set a schedule time.") },
    { id: "publish", label: td(locale, "aiStepPublish", "Publish & done"), hint: td(locale, "aiStepPublishHint", "Save as a draft, schedule it, or publish it now.") },
  ];
  const [step, setStep] = useState(0);
  const [furthest, setFurthest] = useState(0);
  const lastStep = STEPS.length - 1;

  function goTo(index: number) {
    if (index < 0 || index >= STEPS.length || index > furthest) return;
    setStep(index);
  }
  function nextStep() {
    const n = Math.min(step + 1, lastStep);
    setFurthest((f) => Math.max(f, n));
    setStep(n);
  }
  function prevStep() {
    setStep((s) => Math.max(0, s - 1));
  }
  function createAnother() {
    clearDraft();
    setCreated(null);
    setOut(null);
    setDraft("");
    setMedia(null);
    setCarouselMedia([]);
    setTopic("");
    setQuoteText(null);
    setQuoteAttribution("");
    setQuoteBackgroundPrompt("");
    setScheduledLocal("");
    setAlsoShareToStory(false);
    setErr(null);
    setStep(0);
    setFurthest(0);
  }

  const nextDisabled = step === 0 ? !agentId || !draft.trim() : step === 1 ? !draft.trim() : false;
  const nextHidden = step === lastStep;
  const nextLabel = step === 0 ? td(locale, "reviewDraft", "Review draft") : td(locale, "continueToPublish", "Continue to publish");

  return (
    <div className="mx-auto w-full max-w-3xl rounded-2xl border border-stroke bg-surface p-5">
      {confirmElement}
      {restored ? (
        <div className="mb-3"><DraftBanner onRestore={restoreAutosave} onDiscard={clearDraft} /></div>
      ) : savedAt && !created ? (
        <p role="status" className="mb-2 text-xs text-muted">{td(locale, "draftAutosavedAt", "Draft autosaved on this device at {time}.", { time: savedAt.toLocaleTimeString(locale) })}</p>
      ) : null}
      <WizardProgress steps={STEPS} current={step} furthest={furthest} onStep={goTo} stepLabel={td(locale, "wizStepOf", "Step {current} of {total} — {label}", { current: String(step + 1), total: String(STEPS.length), label: STEPS[step]?.label ?? "" })} />
      {err ? <div className="mt-3 rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-xs text-danger">{err}</div> : null}

      <div className="mt-4 space-y-3">
        {step === 0 ? (
          <div className="space-y-3">
            <div className="text-sm text-muted">{td(locale, "generateDraft", "Generate draft")}</div>
            <div className="mt-3"><JobNotice job={job} /></div>
            <SearchableSelect label={td(locale, "agentWord", "Agent")} value={agentId}
              options={agents.map((a) => ({ value: String(a.id), label: `${a.name} (#${a.id})` }))}
              placeholder={agents.length ? td(locale, "searchAgentsTypePh", "Type to search agents…") : td(locale, "noAgentsYet", "No agents yet")}
              onChange={(v) => { setAgentId(v); setMedia(null); setCarouselMedia([]); }} />

            <p className="text-sm text-foreground/70">{td(locale, "pageColon", "Page: {page}", { page: selectedPage?.page_name || selectedPage?.page_id || td(locale, "noPageSelected", "No Page selected") })}</p>

            <label className="block text-xs text-muted">
              {td(locale, "contentType", "Content Type")}
              <select
                value={contentType}
                onChange={(e) => {
                  setContentType(e.target.value as ContentType);
                  setMedia(null);
                  setCarouselMedia([]);
                }}
                disabled={loading || creating}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              >
                <option value="text_post">{td(locale, "ctTextPost", "Text Post")}</option>
                <option value="story_image">{td(locale, "ctStoryImage", "Story (Image)")}</option>
                <option value="hashtags">{td(locale, "ctHashtags", "Hashtags Only")}</option>
                <option value="caption">{td(locale, "ctCaption", "Caption")}</option>
                <option value="meme_post">{td(locale, "ctMeme", "Meme Post")}</option>
                <option value="quote_image">{td(locale, "ctQuote", "Quote Image")}</option>
                <option value="carousel_post">{td(locale, "ctCarousel", "Carousel")}</option>
                <option value="reel_script">{td(locale, "ctReel", "Reel Script")}</option>
              </select>
            </label>
            <label className="block text-xs text-muted">
              {td(locale, "topicPrompt", "Topic / Prompt")}
              <textarea
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && topic.trim() && agentId && !loading) {
                    e.preventDefault(); generate();
                  }
                }}
                placeholder={td(locale, "topicPh", "What should this post be about? (Ctrl/⌘+Enter generates)")}
                rows={5}
                className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              />
            </label>

            <button
              type="button"
              onClick={generate}
              disabled={loading || creating || !agentId || !topic.trim()}
              className={[
                "min-h-11 w-full rounded-xl px-4 py-2 text-sm font-medium transition",
                "border border-stroke bg-surface hover:bg-surface-2",
                loading ? "opacity-70" : "",
              ].join(" ")}
            >
              {loading ? td(locale, "generating", "Generating...") : td(locale, "generateWord", "Generate")}
            </button>

            {suggestedMediaReq ? (
              <button
                type="button"
                onClick={generateMedia}
                disabled={loading || !agentId}
                className={[
                  "min-h-11 w-full rounded-xl px-4 py-2 text-sm font-medium transition",
                  "border border-stroke bg-inset hover:bg-inset-2",
                  loading ? "opacity-70" : "",
                ].join(" ")}
              >
                {media?.url ? td(locale, "regenerateImage", "Regenerate Image") : td(locale, "generateImage", "Generate Image")}
              </button>
            ) : null}
            <BatchLimitsNote kind="image" />

            {!topic.trim() && agentId ? <p className="text-xs text-muted-2">{td(locale, "typeTopicHint", "Type a topic above to enable Generate — one line is enough.")}</p> : null}
            {out ? <p className="text-xs text-success">{td(locale, "draftReadyReview", "Draft ready — continue to review it.")}</p> : null}
            {!agentId ? (
              <div className="text-xs text-muted-2">{td(locale, "createAgentFirstBody", "Create an agent first (Agents page), then come back to generate drafts.")}</div>
            ) : null}
          </div>
        ) : null}

        {step === 1 ? (
          <div className="space-y-4">
            <div>
              <div className="text-sm text-muted">{td(locale, "aiStepReview", "Review & media")}</div>
              <div className="mt-2 text-xs text-muted-2">{td(locale, "postTextEditable", "Post text (editable)")}</div>
              <textarea
                aria-label={td(locale, "postTextEditable", "Post text (editable)")}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={10}
                className="mt-2 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                placeholder={td(locale, "draftEditPh", "Generate a draft to start editing...")}
              />

              <div className="mt-3">
                <HookLibrary
                  currentText={draft}
                  target={contentType === "reel_script" ? "script" : "caption"}
                  onApplied={(next) => setDraft(next)}
                />
              </div>

              <div className="mt-3 rounded-xl border border-stroke bg-inset p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs text-muted-2">{td(locale, "captionAbTitle", "Caption A/B — different versions of your text, scored for quality")}</div>
                  <button
                    type="button"
                    onClick={compareCaptionAB}
                    disabled={captionABLoading || draft.trim().length < 20}
                    className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
                  >
                    {captionABLoading ? td(locale, "comparing", "Comparing...") : td(locale, "compareCaptionAb", "Compare caption A/B")}
                  </button>
                </div>
                {draft.trim().length < 20 ? (
                  <div className="mt-2 text-xs text-muted">{td(locale, "captionAbMinChars", "Write at least 20 characters to compare variants.")}</div>
                ) : null}
                {captionABErr ? <div className="mt-2 text-xs text-warning">{captionABErr}</div> : null}
                {captionAB ? (
                  <div className="mt-3 space-y-2">
                    {captionAB.variants.map((v) => (
                      <div key={v.id} className="rounded-xl border border-stroke bg-inset-2 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span className="font-medium text-foreground/85">
                            #{v.rank} {v.label}
                            {captionAB.recommended_id === v.id ? ` — ${td(locale, "recommendedSuffix", "recommended")}` : ""}
                          </span>
                          <span className="text-muted">
                            Judge {v.judge_score}/100{v.judge_passed ? "" : " (held)"} · Hook {v.hook_score}/100 ({v.hook_grade})
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-muted">{v.change}</p>
                        <p className="mt-2 whitespace-pre-wrap break-words text-sm text-foreground/85">{v.text}</p>
                        {!v.judge_passed && v.judge_reasons.length ? (
                          <p className="mt-1 text-xs text-warning">{v.judge_reasons.join(" ")}</p>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => setDraft(v.text)}
                          disabled={draft === v.text}
                          className="mt-2 min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
                        >
                          {draft === v.text ? td(locale, "inUse", "In use") : td(locale, "useThisCaption", "Use this caption")}
                        </button>
                      </div>
                    ))}
                    <p className="text-xs text-muted">{captionAB.note}</p>
                  </div>
                ) : null}
                <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-stroke pt-3">
                  <label className="flex min-h-11 items-center gap-2 text-xs text-foreground/70">
                    <input
                      type="checkbox"
                      checked={captionAutoApply === true}
                      disabled={!agentId || captionAutoApplyBusy || captionAutoApply === null}
                      onChange={(e) => void toggleCaptionAutoApply(e.target.checked)}
                    />
                    {td(locale, "autoApplyLabel", "Auto-apply the winning opening line for this agent (off by default)")}
                  </label>
                  <button
                    type="button"
                    onClick={() => void autoApplyCaption()}
                    disabled={!agentId || captionAutoApplyBusy || captionAutoApply !== true || draft.trim().length < 20}
                    className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
                  >
                    {captionAutoApplyBusy ? td(locale, "working", "Working…") : td(locale, "autoApplyNow", "Auto-apply winner now")}
                  </button>
                </div>
                {captionAutoApplyNote ? (
                  <div className="mt-2 text-xs text-muted">{captionAutoApplyNote}</div>
                ) : null}
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="flex items-center gap-2 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-xs text-foreground/70">
                  <input
                    type="checkbox"
                    checked={alsoShareToStory}
                    onChange={(e) => setAlsoShareToStory(e.target.checked)}
                    disabled={contentType === "story_image"}
                  />
                  {td(locale, "alsoShareStories", "Also share this post to Stories")}
                </label>
                <div className="text-xs text-muted">
                  <label className="block">
                    {td(locale, "scheduleTimeOptional", "Schedule time (optional, {zone})", { zone: timezone })}
                    <input
                      type="datetime-local"
                      value={scheduledLocal}
                      onChange={(e) => setScheduledLocal(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                    />
                  </label>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <DateTimePresets value={scheduledLocal} zone={timezone} onPick={setScheduledLocal} />
                    {scheduledLocal ? (
                      <button type="button" onClick={() => setScheduledLocal("")}
                        className="min-h-11 rounded-full border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2">{td(locale, "clearWord", "Clear")}</button>
                    ) : null}
                  </div>
                </div>
              </div>

              {media?.url && media.url.startsWith("/") ? (
                <div className="mt-3 text-xs text-warning">
                  Note: this image URL is local to the backend. For real Facebook image posting, set
                  `PUBLIC_BASE_URL` (or use S3 storage) so Facebook can fetch it.
                </div>
              ) : null}

              <div className="mt-3 text-xs text-muted">{td(locale, "selectedOn", "Selected: {agent} on {page}", { agent: selectedAgent ? `${selectedAgent.name} (#${selectedAgent.id})` : "-", page: selectedPage ? selectedPage.page_name || selectedPage.page_id : "-" })}</div>
            </div>

            <div className="rounded-xl border border-stroke bg-inset p-4">
              <div className="text-xs text-muted-2">{td(locale, "mediaWord", "Media")}</div>
              {carouselMedia.length > 1 ? <MediaPreview urls={carouselMedia.map((m) => m.url)} caption={td(locale, "carouselPreview", "Carousel preview")} /> : null}
              {media?.url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img loading="lazy" decoding="async"
                  src={mediaPreviewUrl(media.url)}
                  alt={td(locale, "generatedMedia", "Generated media")}
                  className="mt-3 aspect-square w-full rounded-xl border border-stroke object-cover"
                />
              ) : (
                <div className="mt-3 rounded-xl border border-stroke bg-inset-2 p-4 text-sm text-muted-2">
                  {suggestedMediaReq
                    ? td(locale, "generateImageAttach", "Generate an image to attach to this post.")
                    : td(locale, "renderTemplateOptional", "Optional: render a template image from your text.")}
                </div>
              )}

              <div className="mt-3 space-y-2">
                <div className="text-xs text-muted-2">{td(locale, "templateWord", "Template")}</div>
                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <SearchableSelect label={td(locale, "templateWord", "Template")} value={quoteTemplate}
                      options={quoteTemplates.map((t) => ({ value: t.id, label: t.label }))}
                      onChange={setQuoteTemplate} />
                  </div>
                  <button
                    type="button"
                    onClick={renderQuoteCard}
                    disabled={loading || !agentId || !(quoteText.trim() || draft.trim())}
                    className={[
                      "min-h-11 rounded-xl px-4 py-2 text-sm font-medium transition",
                      "border border-stroke bg-surface hover:bg-surface-2",
                      loading ? "opacity-70" : "",
                    ].join(" ")}
                  >
                    {loading ? td(locale, "rendering", "Rendering…") : contentType === "story_image" ? td(locale, "renderStoryPreview", "Render Story preview") : media?.url ? td(locale, "regenerateWord", "Regenerate") : td(locale, "renderWord", "Render")}
                  </button>
                </div>
                <div className="text-xs text-muted-2">
                  Works for all templates. Auto uses the agent&apos;s allowed quote templates. Twitter Light/Dark renders a twitter-style card.
                </div>
                {carouselMedia.length > 0 ? <div className="text-xs text-muted">{td(locale, "carouselSlidesReady", "{count} carousel slides ready", { count: String(carouselMedia.length) })}</div> : null}
              </div>

              <div className="mt-3 space-y-2">
                <label className="block text-xs text-muted-2">
                  {td(locale, "imageTextLabel", "Image text (used on the template)")}
                  <textarea
                    value={quoteText}
                    onChange={(e) => setQuoteText(e.target.value)}
                    rows={4}
                    className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                    placeholder={td(locale, "imageTextPh", "Type the text you want on the image...")}
                  />
                </label>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                  <label className="block text-xs text-muted-2">
                    {td(locale, "attributionOptional", "Attribution (optional)")}
                    <input
                      value={quoteAttribution}
                      onChange={(e) => setQuoteAttribution(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                      placeholder=""
                    />
                  </label>
                  <label className="block text-xs text-muted-2">
                    {td(locale, "backgroundPromptOptional", "Background prompt (optional)")}
                    <input
                      value={quoteBackgroundPrompt}
                      onChange={(e) => setQuoteBackgroundPrompt(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                      placeholder="moody close-up lion face, dramatic shadows..."
                    />
                  </label>
                </div>
              </div>
              <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                <button type="button" disabled={creating || !draft.trim() || !agentId || !pageId}
                  onClick={() => { setFurthest(2); setStep(2); void createPost("draft"); }}
                  className="min-h-11 flex-1 rounded-xl border border-stroke bg-inset px-4 py-2 text-sm hover:bg-inset-2 disabled:opacity-50">
                  {td(locale, "saveDraftNow", "Save draft now")}
                </button>
                <button type="button" disabled={creating || !draft.trim() || !agentId || !pageId}
                  onClick={() => askPublish(() => { setFurthest(2); setStep(2); void createPost("publish"); })}
                  className="min-h-11 flex-1 rounded-xl border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-4 py-2 text-sm text-success hover:bg-[color-mix(in_srgb,var(--success)_15%,transparent)] disabled:opacity-50">
                  {td(locale, "publishNow", "Publish now")}
                </button>
              </div>
              <p className="mt-1 text-xs text-muted-2">{td(locale, "orContinuePublish", "Or Continue to publish for scheduling and the summary.")}{scheduledLocal ? ` (${scheduledLocal})` : ""}</p>
              {out ? (
                <details className="mt-4">
                  <summary className="cursor-pointer text-xs text-muted-2">{td(locale, "technicalDetails", "Technical details")}</summary>
                  <pre className="mt-2 max-h-[240px] overflow-auto rounded-xl border border-stroke bg-inset-2 p-3 text-xs text-foreground/70">
                    {JSON.stringify(out, null, 2)}
                  </pre>
                </details>
              ) : null}
            </div>
          </div>
        ) : null}

        {step === 2 && created ? (
          <WizardDone title={td(locale, "postCreated", "Post created")} message={created.post_status === "scheduled"
            ? `Post #${created.id} is scheduled${created.scheduled_time ? ` for ${new Date(created.scheduled_time).toLocaleString()}` : ""}. See it on the calendar to check or move it.`
            : created.post_status === "draft"
              ? `Post #${created.id} is saved as a draft — it will not publish until you approve, schedule or publish it from Saved content.`
              : `Created post #${created.id} (${created.post_status}).`}>
            <Link href="/scheduler" className="action action-primary">{td(locale, "seeOnCalendar", "See it on the calendar")}</Link>
            <button type="button" onClick={() => onOpenSaved?.()} className="action">{td(locale, "openSavedContent", "Open saved content")}</button>
            <button type="button" onClick={createAnother} className="action">{td(locale, "createAnother", "Create another")}</button>
          </WizardDone>
        ) : null}

        {step === 2 && !created ? (
          <div className="space-y-3">
            <div className="text-sm text-muted">{td(locale, "aiStepPublish", "Publish & done")}</div>
            <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
              <div className="font-medium text-foreground/85">{td(locale, "summaryWord", "Summary")}</div>
              <p className="mt-1 whitespace-pre-wrap break-words">{draft.trim() || td(locale, "emptyDraft", "(empty draft)")}</p>
              <p className="mt-2">{td(locale, "summaryAgentPage", "Agent: {agent} · Page: {page}", { agent: selectedAgent ? `${selectedAgent.name} (#${selectedAgent.id})` : "-", page: selectedPage ? selectedPage.page_name || selectedPage.page_id : "-" })}</p>
              <p>{td(locale, "summaryContentType", "Content type: {type}", { type: contentType })}{media?.url ? ` · ${td(locale, "mediaAttached", "Media attached")}` : ` · ${td(locale, "noMedia", "No media")}`}</p>
              <p>{td(locale, "summarySchedule", "Schedule: {when}", { when: scheduledLocal || td(locale, "noTimeScheduleOff", "No time set yet — Schedule stays off until you pick one. Save draft keeps it unpublished; Publish now sends it immediately.") })}</p>
            </div>
            {!scheduledLocal ? (
              <p className="flex flex-wrap items-center gap-2 text-sm text-muted" role="status">
                {td(locale, "wantLaterPickTime", "Want this to go out later? Pick a time first, then Schedule lights up.")}
                <button type="button" className="action min-h-11" onClick={() => setStep(1)}>{td(locale, "pickATime", "Pick a time")}</button>
              </p>
            ) : null}
            {/* Wave 26: Save/Schedule/Publish stick in thumb reach on
                mobile; Publish is the taller thumb-primary target. */}
            <div className="sticky-action-bar flex flex-col gap-2 sm:flex-row">
              <button
                type="button"
                onClick={() => createPost("draft")}
                disabled={creating || Boolean(created) || !draft.trim() || !agentId || !pageId}
                className={[
                  "min-h-11 flex-1 rounded-xl px-4 py-2 text-sm font-medium transition",
                  "border border-stroke bg-inset hover:bg-inset-2 text-foreground/80",
                  creating ? "opacity-70" : "",
                ].join(" ")}
              >
                {creating ? td(locale, "saving", "Saving…") : td(locale, "saveDraft", "Save draft")}
              </button>
              <button
                type="button"
                onClick={() => createPost("schedule")}
                disabled={creating || Boolean(created) || !draft.trim() || !agentId || !pageId || !scheduledLocal}
                className={[
                  "min-h-11 flex-1 rounded-xl px-4 py-2 text-sm font-medium transition",
                  "border border-stroke bg-surface hover:bg-surface-2",
                  creating ? "opacity-70" : "",
                ].join(" ")}
              >
                {creating ? td(locale, "saving", "Saving…") : td(locale, "scheduleWord", "Schedule")}
              </button>
              <button
                type="button"
                onClick={() => askPublish(() => void createPost("publish"))}
                disabled={creating || Boolean(created) || !draft.trim() || !agentId || !pageId}
                className={[
                  "thumb-primary min-h-11 flex-1 rounded-xl px-4 py-2 text-sm font-medium transition",
                  "border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] hover:bg-[color-mix(in_srgb,var(--success)_15%,transparent)] text-success",
                  creating ? "opacity-70" : "",
                ].join(" ")}
              >
                {creating ? td(locale, "queueing", "Queueing...") : td(locale, "publishNow", "Publish now")}
              </button>
            </div>
          </div>
        ) : null}
      </div>

      {!created ? (
        <div className="mt-4">
          <WizardNav
            onBack={prevStep}
            onNext={nextStep}
            nextLabel={nextLabel}
            nextDisabled={nextDisabled}
            nextHidden={nextHidden}
            backHidden={step === 0}
            backLabel={td(locale, "wizBack", "Back")}
            busy={loading || creating}
            sticky={step !== lastStep}
          />
        </div>
      ) : null}
    </div>
  );
}
