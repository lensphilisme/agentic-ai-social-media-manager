"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import {runJob, type Job} from "@/lib/jobs";
import {JobNotice} from "@/components/JobNotice";
import {MediaPreview} from "@/components/MediaPreview";
import {localInputToUtc} from "@/lib/display-time";
import Link from "next/link";

import { mediaPreviewUrl, apiPatchJson, apiPostJson } from "@/lib/api";
import { HookLibrary } from "@/components/HookLibrary";
import { BatchLimitsNote } from "@/components/GatewayHealth";
import { WizardDone, WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import type { WorkspaceAgent, WorkspacePage } from "@/lib/workspace";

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

function joinHashtags(raw: unknown) {
  const tags = Array.isArray(raw) ? raw : [];
  const cleaned = tags
    .map((t) => String(t || "").trim())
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
    const beats = Array.isArray(get("beats")) ? (get("beats") as unknown[]).map((x) => `- ${String(x)}`) : [];
    const cta = String(get("call_to_action") || "").trim();
    const body = [hook, beats.join("\n"), cta].filter(Boolean).join("\n\n");
    return `${caption ? `${caption}\n\n` : ""}${body}${joinHashtags(get("hashtags"))}`.trim();
  }
  return JSON.stringify(out, null, 2);
}

type Props = { agents: WorkspaceAgent[]; pages: WorkspacePage[]; accountZone: string; onCreated: () => void; onOpenSaved?: () => void };

export function StudioClient({ agents, pages, accountZone, onCreated, onOpenSaved }: Props) {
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

  async function generate() {
    if (!topic.trim() || !agentId) return;
    if (unsaved && !window.confirm("Replace your unsaved draft with newly generated content?")) return;
    setLoading(true);
    setErr(null);
    setCreated(null);
    try {
      const res = await runJob<ContentGenerateResponse>("content", {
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
      }, setJob);
      setOut(res);
      setDraft(composeDraft(res));
      setMedia(null);
      setCarouselMedia([]);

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
      const res = await apiPostJson<CaptionABResponse>("/workspace/caption-ab", {
        caption: draft,
        topic: topic.trim() || undefined,
        agent_id: agentId ? Number(agentId) : undefined,
      });
      setCaptionAB(res);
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
      const res = await apiPatchJson<{ caption_ab_auto_apply: boolean }>(
        "/workspace/caption-ab/auto-apply/opt-in",
        { agent_id: Number(agentId), enabled },
      );
      setCaptionAutoApply(res.caption_ab_auto_apply);
      setCaptionAutoApplyNote(
        res.caption_ab_auto_apply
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
      const res = await apiPostJson<{ applied: boolean; caption: string; reason: string }>(
        "/workspace/caption-ab/auto-apply",
        { agent_id: Number(agentId), caption: draft, topic: topic.trim() || undefined },
      );
      if (res.applied) setDraft(res.caption);
      setCaptionAutoApplyNote(res.reason);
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

  const mediaJob=(payload:unknown)=>runJob<MediaAssetResponse>("media",payload,setJob);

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
        return apiPostJson<PostResponse>("/posts", { ...payload, idempotency_key: key });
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
    { id: "generate", label: "Generate", hint: "Pick the agent and content type, give it a topic, and generate a draft." },
    { id: "review", label: "Review & media", hint: "Edit the draft, add media, and set a schedule time." },
    { id: "publish", label: "Publish & done", hint: "Save as a draft, schedule it, or publish it now." },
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

  const nextDisabled = step === 0 ? !agentId : step === 1 ? !draft.trim() : false;
  const nextHidden = step === lastStep;
  const nextLabel = step === 0 ? "Review draft" : "Continue to publish";

  return (
    <div className="mx-auto w-full max-w-3xl rounded-2xl border border-stroke bg-surface p-5">
      <WizardProgress steps={STEPS} current={step} furthest={furthest} onStep={goTo} />
      {err ? <div className="mt-3 rounded-xl border border-rose-300/20 bg-rose-300/10 p-3 text-xs text-danger">{err}</div> : null}

      <div className="mt-4 space-y-3">
        {step === 0 ? (
          <div className="space-y-3">
            <div className="text-sm text-muted">Generate draft</div>
            <div className="mt-3"><JobNotice job={job} /></div>
            <label className="block text-xs text-muted">
              Agent
              <select
                value={agentId}
                onChange={(e) => {
                  setAgentId(e.target.value);
                  setMedia(null);
                  setCarouselMedia([]);
                }}
                disabled={loading || creating}
                className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
              >
                {agents.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.name} (#{a.id})
                  </option>
                ))}
                {agents.length === 0 ? <option value="">No agents yet</option> : null}
              </select>
            </label>

            <p className="text-sm text-foreground/70">Page: {selectedPage?.page_name || selectedPage?.page_id || "No Page selected"}</p>

            <label className="block text-xs text-muted">
              Content Type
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
                <option value="text_post">Text Post</option>
                <option value="story_image">Story (Image)</option>
                <option value="hashtags">Hashtags Only</option>
                <option value="caption">Caption</option>
                <option value="meme_post">Meme Post</option>
                <option value="quote_image">Quote Image</option>
                <option value="carousel_post">Carousel</option>
                <option value="reel_script">Reel Script</option>
              </select>
            </label>
            <label className="block text-xs text-muted">
              Topic / Prompt
              <textarea
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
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
              {loading ? "Generating..." : "Generate"}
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
                {media?.url ? "Regenerate Image" : "Generate Image"}
              </button>
            ) : null}
            <BatchLimitsNote kind="image" />

            {out ? <p className="text-xs text-success">Draft ready — continue to review it.</p> : null}
            {!agentId ? (
              <div className="text-xs text-muted-2">
                Create an agent first (Agents page), then come back to generate drafts.
              </div>
            ) : null}
          </div>
        ) : null}

        {step === 1 ? (
          <div className="space-y-4">
            <div>
              <div className="text-sm text-muted">Review &amp; media</div>
              <div className="mt-2 text-xs text-muted-2">Post text (editable)</div>
              <textarea
                aria-label="Post text (editable)"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={10}
                className="mt-2 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                placeholder="Generate a draft to start editing..."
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
                  <div className="text-xs text-muted-2">
                    Caption A/B — different versions of your text, scored for quality
                  </div>
                  <button
                    type="button"
                    onClick={compareCaptionAB}
                    disabled={captionABLoading || draft.trim().length < 20}
                    className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
                  >
                    {captionABLoading ? "Comparing..." : "Compare caption A/B"}
                  </button>
                </div>
                {draft.trim().length < 20 ? (
                  <div className="mt-2 text-xs text-muted">Write at least 20 characters to compare variants.</div>
                ) : null}
                {captionABErr ? <div className="mt-2 text-xs text-warning">{captionABErr}</div> : null}
                {captionAB ? (
                  <div className="mt-3 space-y-2">
                    {captionAB.variants.map((v) => (
                      <div key={v.id} className="rounded-xl border border-stroke bg-inset-2 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span className="font-medium text-foreground/85">
                            #{v.rank} {v.label}
                            {captionAB.recommended_id === v.id ? " — recommended" : ""}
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
                          {draft === v.text ? "In use" : "Use this caption"}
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
                    Auto-apply the winning opening line for this agent (off by default)
                  </label>
                  <button
                    type="button"
                    onClick={() => void autoApplyCaption()}
                    disabled={!agentId || captionAutoApplyBusy || captionAutoApply !== true || draft.trim().length < 20}
                    className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
                  >
                    {captionAutoApplyBusy ? "Working…" : "Auto-apply winner now"}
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
                  Also share this post to Stories
                </label>
                <label className="block text-xs text-muted">
                  Schedule time (optional)
                  <input
                    type="datetime-local"
                    value={scheduledLocal}
                    onChange={(e) => setScheduledLocal(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                  />
                </label>
              </div>

              {media?.url && media.url.startsWith("/") ? (
                <div className="mt-3 text-xs text-warning">
                  Note: this image URL is local to the backend. For real Facebook image posting, set
                  `PUBLIC_BASE_URL` (or use S3 storage) so Facebook can fetch it.
                </div>
              ) : null}

              <div className="mt-3 text-xs text-muted">
                Selected: {selectedAgent ? `${selectedAgent.name} (#${selectedAgent.id})` : "-"} on{" "}
                {selectedPage ? selectedPage.page_name || selectedPage.page_id : "-"}
              </div>
            </div>

            <div className="rounded-xl border border-stroke bg-inset p-4">
              <div className="text-xs text-muted-2">Media</div>
              {carouselMedia.length > 1 ? <MediaPreview urls={carouselMedia.map((m) => m.url)} caption="Carousel preview" /> : null}
              {media?.url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={mediaPreviewUrl(media.url)}
                  alt="Generated media"
                  className="mt-3 aspect-square w-full rounded-xl border border-stroke object-cover"
                />
              ) : (
                <div className="mt-3 rounded-xl border border-stroke bg-inset-2 p-4 text-sm text-muted-2">
                  {suggestedMediaReq
                    ? "Generate an image to attach to this post."
                    : "Optional: render a template image from your text."}
                </div>
              )}

              <div className="mt-3 space-y-2">
                <div className="text-xs text-muted-2">Template</div>
                <div className="flex gap-2">
                  <select
                    aria-label="Template"
                    value={quoteTemplate}
                    onChange={(e) => setQuoteTemplate(e.target.value)}
                    className="min-w-0 flex-1 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                  >
                    {quoteTemplates.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.label}
                      </option>
                    ))}
                  </select>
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
                    {loading ? "Rendering…" : contentType === "story_image" ? "Render Story preview" : media?.url ? "Regenerate" : "Render"}
                  </button>
                </div>
                <div className="text-xs text-muted-2">
                  Works for all templates. Auto uses the agent&apos;s allowed quote templates. Twitter Light/Dark renders a twitter-style card.
                </div>
                {carouselMedia.length > 0 ? <div className="text-xs text-muted">{carouselMedia.length} carousel slides ready</div> : null}
              </div>

              <div className="mt-3 space-y-2">
                <label className="block text-xs text-muted-2">
                  Image text (used on the template)
                  <textarea
                    value={quoteText}
                    onChange={(e) => setQuoteText(e.target.value)}
                    rows={4}
                    className="mt-1 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                    placeholder="Type the text you want on the image..."
                  />
                </label>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                  <label className="block text-xs text-muted-2">
                    Attribution (optional)
                    <input
                      value={quoteAttribution}
                      onChange={(e) => setQuoteAttribution(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                      placeholder=""
                    />
                  </label>
                  <label className="block text-xs text-muted-2">
                    Background prompt (optional)
                    <input
                      value={quoteBackgroundPrompt}
                      onChange={(e) => setQuoteBackgroundPrompt(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
                      placeholder="moody close-up lion face, dramatic shadows..."
                    />
                  </label>
                </div>
              </div>
              {out ? (
                <details className="mt-4">
                  <summary className="cursor-pointer text-xs text-muted-2">Technical details</summary>
                  <pre className="mt-2 max-h-[240px] overflow-auto rounded-xl border border-stroke bg-inset-2 p-3 text-xs text-foreground/70">
                    {JSON.stringify(out, null, 2)}
                  </pre>
                </details>
              ) : null}
            </div>
          </div>
        ) : null}

        {step === 2 && created ? (
          <WizardDone title="Post created" message={`Created post #${created.id} (${created.post_status}).`}>
            <button type="button" onClick={createAnother} className="action action-primary">Create another</button>
            <button type="button" onClick={() => onOpenSaved?.()} className="action">Open saved content</button>
          </WizardDone>
        ) : null}

        {step === 2 && !created ? (
          <div className="space-y-3">
            <div className="text-sm text-muted">Publish &amp; done</div>
            <div className="rounded-xl border border-stroke bg-inset p-3 text-xs text-foreground/70">
              <div className="font-medium text-foreground/85">Summary</div>
              <p className="mt-1 whitespace-pre-wrap break-words">{draft.trim() || "(empty draft)"}</p>
              <p className="mt-2">Agent: {selectedAgent ? `${selectedAgent.name} (#${selectedAgent.id})` : "-"} · Page: {selectedPage ? selectedPage.page_name || selectedPage.page_id : "-"}</p>
              <p>Content type: {contentType}{media?.url ? " · Media attached" : " · No media"}</p>
              <p>Schedule: {scheduledLocal || "Not set — saves as a draft unless you publish now"}</p>
            </div>
            <div className="flex flex-col gap-2 sm:flex-row">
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
                {creating ? "Saving..." : "Save draft"}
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
                {creating ? "Saving..." : "Schedule"}
              </button>
              <button
                type="button"
                onClick={() => { if (window.confirm("Publish this reviewed content to Facebook now?")) void createPost("publish"); }}
                disabled={creating || Boolean(created) || !draft.trim() || !agentId || !pageId}
                className={[
                  "min-h-11 flex-1 rounded-xl px-4 py-2 text-sm font-medium transition",
                  "border border-emerald-300/20 bg-emerald-300/10 hover:bg-emerald-300/15 text-success",
                  creating ? "opacity-70" : "",
                ].join(" ")}
              >
                {creating ? "Queueing..." : "Publish now"}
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
            busy={loading || creating}
          />
        </div>
      ) : null}
    </div>
  );
}
