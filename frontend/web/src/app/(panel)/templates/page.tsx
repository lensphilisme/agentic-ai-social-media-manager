import { TopBar } from "@/components/TopBar";
import { SectionTabs } from "@/components/SectionTabs";
import dynamic from "next/dynamic";
import { MotionTemplateCard } from "@/components/MotionTemplateCard";
import { LazyPreviewImage } from "@/components/LazyPreviewImage";
import { ListSkeleton } from "@/components/Skeleton";
import { GalleryFilter } from "@/components/GalleryFilter";

// Wave 21: tab panels load on first visit, not with the gallery.
// (CaptionStylesSection pulls the 34kB caption editor behind it.)
const PanelLoading = () => <ListSkeleton label="Loading panel…" rows={2} />;
const CaptionStylesSection = dynamic(
  () => import("@/components/CaptionStylesSection").then((m) => m.CaptionStylesSection),
  { loading: PanelLoading },
);
const MediaPoolsPanel = dynamic(
  () => import("@/components/MediaPoolsPanel").then((m) => m.MediaPoolsPanel),
  { loading: PanelLoading },
);
const TemplateStyleEditor = dynamic(
  () => import("@/components/TemplateStyleEditor").then((m) => m.TemplateStyleEditor),
  { loading: PanelLoading },
);
import { cleanDescription, humanTitle } from "@/lib/template-names";
import { apiGetJson } from "@/lib/server-api";
import { asArr, bool, cleanRows, isRec, num, str } from "@/lib/api-shape";
import Link from "next/link";

/** Wave 13A per-route tab/history title. */
export const metadata = { title: "Templates · Agentic Panel" };

type Template = {
  id: string;
  name: string;
  size: number[];
  form: string;
  description: string;
  family?: string;
  fonts?: string[];
  palette?: { background?: string; text?: string; accent?: string };
  preview_text?: string;
  engines?: string[];
  is_carousel_family?: boolean;
  carousel_set?: string[] | null;
  slide_role?: string | null;
  spec_ref?: string;
};

type CarouselSetSlide = {
  id: string;
  role: string;
  size: number[];
  bytes: number;
  word_count: number;
  preview_url: string;
};
type CarouselSet = {
  slides: CarouselSetSlide[];
  keyword?: string;
  hook_formula?: string;
  cover_hook?: string;
  total_slides?: number;
};

// Sample carousel shown live on this page. The set endpoint returns roles
// + the cover hook but not the slide text, so the slide texts below mirror
// the deterministic defaults in backend/orchestrator/carousel.py
// (build_carousel) for exactly these inputs — cover hook comes from the
// API, everything else is reconstructed from the same inputs.
const CAROUSEL_SAMPLE = {
  topic: "Weekly meal prep",
  style: "educational",
  keyword: "GUIDE",
  hookFormula: "numbered",
  ideas: [
    { heading: "Rice, beans, one good sauce", body: "Cheap, filling, and endlessly remixable with spices." },
    { heading: "Buy frozen veg in bulk", body: "Same nutrition, half the price, zero waste." },
    { heading: "Cook once, eat three times", body: "Batch cooking turns one hour into three dinners." },
  ],
};

const HOOK_FORMULAS: { id: string; key: string; name: string; pattern: string }[] = [
  { id: "H-01", key: "numbered", name: "numbered promise", pattern: "[N] [topic] tips that [result]" },
  { id: "H-02", key: "contrarian", name: "contrarian", pattern: "Why [topic] actually [negates it]" },
  { id: "H-04", key: "question", name: "question / cognitive gap", pattern: "Why do some [topic] get [result]?" },
  { id: "H-05", key: "save_promise", name: "specific “Save This” promise", pattern: "Save this: [N] [topic] tips to keep" },
  { id: "H-10", key: "stop_doing", name: "“Stop doing this”", pattern: "Stop making these [topic] mistakes today" },
  { id: "H-13", key: "numbered_pain", name: "numbered list with pain spoiler", pattern: "[N] [topic] mistakes (#K will hurt)" },
];

const ROLE_BLURBS: Record<string, string> = {
  cover: "Cover — the hook, 5–10 words",
  second_hook: "Second hook — why this matters",
  stake: "Stake — the problem",
  body: "Body — one idea per slide",
  proof: "Proof — the payoff",
  summary: "Summary — the short version (most-saved slide)",
  end: "End — keyword CTA, exactly one ask",
};

function sampleSlideText(role: string, bodyIndex: number, coverHook: string): string {
  const short = CAROUSEL_SAMPLE.topic.split(" ").slice(0, 3).join(" ");
  const n = CAROUSEL_SAMPLE.ideas.length;
  switch (role) {
    case "cover":
      return coverHook;
    case "second_hook":
      return `Why this matters\n\nHere is what changes when you get ${short} right.`;
    case "stake":
      return `The problem\n\nMost people get ${short} wrong in the same small ways.`;
    case "body": {
      const idea = CAROUSEL_SAMPLE.ideas[bodyIndex];
      return idea ? `${idea.heading}\n\n${idea.body}` : "";
    }
    case "proof":
      return `The payoff\n\nPut these ${n} steps together and the result shows up fast.`;
    case "summary":
      return `The short version\n\n${CAROUSEL_SAMPLE.ideas.map((i, k) => `${k + 1}. ${i.heading}`).join("; ")}`;
    case "end":
      return "Save this for later.";
    default:
      return "";
  }
}

async function carouselSample(): Promise<{ set: CarouselSet; texts: string[] } | null> {
  try {
    const items = CAROUSEL_SAMPLE.ideas.map((i) => `${i.heading}: ${i.body}`).join(" | ");
    const rawSet = await apiGetJson<unknown>(
      `/templates/carousel/set?style=${CAROUSEL_SAMPLE.style}` +
      `&title=${encodeURIComponent(CAROUSEL_SAMPLE.topic)}` +
      `&items=${encodeURIComponent(items)}` +
      `&keyword=${CAROUSEL_SAMPLE.keyword}&hook_formula=${CAROUSEL_SAMPLE.hookFormula}`
    );
    if (!isRec(rawSet) || !Array.isArray(rawSet.slides)) return null;
    const slides = cleanRows<CarouselSetSlide>(rawSet.slides, (row) => {
      const id = str(row.id, "", 120);
      const role = str(row.role, "", 60);
      if (!id || !role) return null;
      const size = asArr(row.size).map((v) => num(v, 0));
      return {
        id, role,
        size: [size[0] || 1080, size[1] || 1350],
        bytes: Math.max(0, num(row.bytes, 0)),
        word_count: Math.max(0, num(row.word_count, 0)),
        preview_url: str(row.preview_url, "", 2000),
      };
    }, (slide, i) => `${slide.role}-${i}`).rows;
    if (!slides.length) return null;
    const set: CarouselSet = {
      slides,
      keyword: str(rawSet.keyword, "", 120) || undefined,
      hook_formula: str(rawSet.hook_formula, "", 120) || undefined,
      cover_hook: str(rawSet.cover_hook, "", 500) || undefined,
      total_slides: Math.max(0, num(rawSet.total_slides, slides.length)),
    };
    // The style-aware endpoint returns the cover hook; older responses
    // don't, so fall back to the H-01 numbered-promise hook for this sample
    // instead of rendering "undefined" on the cover.
    const coverHook =
      set.cover_hook ||
      `${CAROUSEL_SAMPLE.ideas.length} ${CAROUSEL_SAMPLE.topic.split(" ").slice(0, 2).join(" ").toLowerCase()} tips that save you money`;
    let bodyIndex = 0;
    const texts = set.slides.map((s) => {
      const text = sampleSlideText(s.role, bodyIndex, coverHook);
      if (s.role === "body") bodyIndex += 1;
      return text;
    });
    // Slide previews load lazily in the browser (LazyPreviewImage) —
    // rendering every slide here made the page wait on all of them.
    return { set, texts };
  } catch {
    return null;
  }
}
function previewPath(templateId: string, text: string): string {
  return `/templates/${templateId}/preview?text=${encodeURIComponent(text)}`;
}

const SAMPLE_TEXT: Record<string, string> = {
  quote: "Every tune tells a story, but most analyzers never say a word.",
  x_post: "Every tune tells a story, but most analyzers never say a word.",
  x_post_light: "Every tune tells a story, but most analyzers never say a word.",
  x_post_square: "Every tune tells a story, but most analyzers never say a word.",
  bold_type: "TURN IT UP",
  minimal: "Less noise. More signal.",
  minimal_dark: "Less noise. More signal.",
  minimal_white: "Less noise. More signal.",
  serif_quote: "Every tune tells a story, but most analyzers never say a word.",
  portrait_quote: "Every tune tells a story, but most analyzers never say a word.",
  news_headline: "Local band's new single tops the charts in a single weekend",
  story_9_16: "Your sound, your story. Tonight, 8 PM.",
  story_headline: "Your sound, your story.",
  gradient_bar: "One thing you need to know today.",
  gradient_top_bar: "One thing you need to know today.",
  stat_card: "87%",
  question_card: "Which one should we open next?",
  question_binary: "Studio or live?",
  carousel_cover: "7 budget meals under $5",
  carousel_body: "Meal 1: Rice, beans, and one good sauce.",
  carousel_end: "Save this for later.",
  mono_type: "Less noise. More signal.",
};

type VideoTemplate = {
  key: string;
  name: string;
  system: string;
  description: string;
  default: boolean;
  visual_grammar: { framing: string; text_placement: string; text_size_pct: number; broll_rules: string; cut_rhythm_s: string; cuts_per_min: string; transitions: string; color_palette: string; caption_template: string; caption_notes: string; shot_hold_s: string; zoom_rules: string; sound: string; ending: string };
  pipeline: { caption_template: string; pacing_niche: string; bpm_category: string; hold_kind: string; render_style: string; mpt_overrides: Record<string, unknown> };
  thumbnail_url: string;
  thumbnail_exists: boolean;
};

type MotionTemplate = {
  key: string;
  name: string;
  kind: string;
  description: string;
  path: string;
  has_template_py: boolean;
  has_readme: boolean;
  has_script_example: boolean;
  thumbnail_url: string;
  thumbnail_exists: boolean;
};

export default async function TemplatesPage() {
  const [templatesRaw, sample, videoRaw, motionRaw] = await Promise.all([
    apiGetJson<unknown>("/templates").catch(() => null),
    carouselSample(),
    apiGetJson<unknown>("/templates/video").catch(() => null),
    apiGetJson<unknown>("/templates/motion").catch(() => null),
  ]);
  // Wave 66: bad rows are dropped and counted; a feed in the wrong
  // shape degrades to its empty/error tab instead of white-screening
  // the page that hosts the caption + media-pool panels.
  const strList = (v: unknown) => asArr(v)
    .filter((x): x is string => typeof x === "string").map((x) => x.slice(0, 200)).slice(0, 50);
  const templatesClean = cleanRows<Template>(isRec(templatesRaw) ? templatesRaw.templates : null, (row) => {
    const id = str(row.id, "", 120);
    if (!id) return null;
    const size = asArr(row.size).map((v) => num(v, 0));
    const palette = isRec(row.palette) ? {
      background: str(row.palette.background, "", 40) || undefined,
      text: str(row.palette.text, "", 40) || undefined,
      accent: str(row.palette.accent, "", 40) || undefined,
    } : undefined;
    return {
      id,
      name: str(row.name, id, 200) || id,
      size: [size[0] || 1080, size[1] || 1350],
      form: str(row.form, "quote", 80) || "quote",
      description: str(row.description, "", 2000),
      family: str(row.family, "", 80) || undefined,
      fonts: strList(row.fonts),
      palette,
      preview_text: str(row.preview_text, "", 1000) || undefined,
      engines: strList(row.engines),
      is_carousel_family: bool(row.is_carousel_family),
      carousel_set: Array.isArray(row.carousel_set) ? strList(row.carousel_set) : null,
      slide_role: typeof row.slide_role === "string" ? row.slide_role.slice(0, 80) : null,
      spec_ref: str(row.spec_ref, "", 200) || undefined,
    };
  }, (t) => t.id);
  const templates = templatesClean.rows;
  const videoClean = cleanRows<VideoTemplate>(isRec(videoRaw) ? videoRaw.templates : null, (row) => {
    const key = str(row.key, "", 120);
    if (!key) return null;
    const grammar = isRec(row.visual_grammar) ? row.visual_grammar : {};
    const pipeline = isRec(row.pipeline) ? row.pipeline : {};
    const g = (k: string) => str(grammar[k], "", 500);
    return {
      key,
      name: str(row.name, key, 200) || key,
      system: str(row.system, "", 120),
      description: str(row.description, "", 2000),
      default: bool(row.default),
      visual_grammar: {
        framing: g("framing"), text_placement: g("text_placement"),
        text_size_pct: num(grammar.text_size_pct, 0),
        broll_rules: g("broll_rules"), cut_rhythm_s: g("cut_rhythm_s"),
        cuts_per_min: g("cuts_per_min"), transitions: g("transitions"),
        color_palette: g("color_palette"), caption_template: g("caption_template"),
        caption_notes: g("caption_notes"), shot_hold_s: g("shot_hold_s"),
        zoom_rules: g("zoom_rules"), sound: g("sound"), ending: g("ending"),
      },
      pipeline: {
        caption_template: str(pipeline.caption_template, "", 120),
        pacing_niche: str(pipeline.pacing_niche, "", 120),
        bpm_category: str(pipeline.bpm_category, "", 120),
        hold_kind: str(pipeline.hold_kind, "", 120),
        render_style: str(pipeline.render_style, "", 120),
        mpt_overrides: isRec(pipeline.mpt_overrides) ? pipeline.mpt_overrides : {},
      },
      thumbnail_url: str(row.thumbnail_url, "", 2000),
      thumbnail_exists: bool(row.thumbnail_exists),
    };
  }, (t) => t.key);
  const videoTemplates = { templates: videoClean.rows };
  const motionClean = cleanRows<MotionTemplate>(isRec(motionRaw) ? motionRaw.templates : null, (row) => {
    const key = str(row.key, "", 120);
    if (!key) return null;
    return {
      key,
      name: str(row.name, key, 200) || key,
      kind: str(row.kind, "", 80),
      description: str(row.description, "", 2000),
      path: str(row.path, "", 500),
      has_template_py: bool(row.has_template_py),
      has_readme: bool(row.has_readme),
      has_script_example: bool(row.has_script_example),
      thumbnail_url: str(row.thumbnail_url, "", 2000),
      thumbnail_exists: bool(row.thumbnail_exists),
    };
  }, (t) => t.key);
  const motionTemplates = { templates: motionClean.rows };
  const dropped = templatesClean.dropped + videoClean.dropped + motionClean.dropped
    + (isRec(templatesRaw) && Array.isArray(templatesRaw.templates) ? 0 : 1);
  // Previews/thumbnails are NOT fetched here: each card loads its own
  // image lazily when it nears the viewport (LazyPreviewImage), so this
  // page no longer renders ~50 preview images before first paint.
  const families = [...new Set(templates.map((t) => t.family ?? "other"))];
  return (
    <div className="space-y-4 sm:space-y-7">
      <TopBar title="Templates" />
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {dropped} template record{dropped === 1 ? "" : "s"} could not be shown because{" "}
          {dropped === 1 ? "its" : "their"} data was incomplete. The rest are shown below.{" "}
          <Link className="underline" href="/templates">Try again</Link>
        </p>
      ) : null}
      <p className="line-clamp-2 text-sm text-muted sm:line-clamp-none">
        Quote-with-text posts are always rendered from these templates — never from an
        AI image generator. The AI picks the first preferred template that fits the channel form; an
        influencer with no preference gets the per-form default. {templates.length} quote templates
        in {families.length} families. Each template takes per-render colours and a per-influencer
        watermark (on by default, bottom-right).
      </p>

      {/* One family at a time: the full page used to stack video templates,
          the carousel sample and all 22 quote templates into one endless
          scroll. Tabs keep each family one focused screen. */}
      <SectionTabs
        defaultTab="video"
        urlTabParam="tab"
        keepMounted
        tabs={[
          {
            id: "video",
            label: "Video templates",
            count: String(videoTemplates.templates.length),
            content: (
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Video templates ({videoTemplates.templates.length}) — pick by looking, not by name</h2>
        <p className="text-sm text-muted">
          Each video template is a visual system — framing, captions, cuts, colour.
          The thumbnail under each one is a real frame from a test render with that
          template, not a stock photo. Pick one in Studio → Prompt / link → AI video.
        </p>
        <GalleryFilter targetId="video-gallery" label="video templates" total={videoTemplates.templates.length} />
        {videoTemplates.templates.length ? (
          <div id="video-gallery" className="cv-grid grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {videoTemplates.templates.map((t) => (
              <article className="panel space-y-3" key={t.key} data-gallery-item data-search={`${t.name} ${t.key} ${t.system} ${cleanDescription(t.description)}`}>
                <LazyPreviewImage
                  path={`/templates/video/${t.key}/thumbnail`}
                  alt={`${t.name} — real frame from a test render`}
                  className="mx-auto aspect-[9/16] w-48 rounded-xl border border-stroke object-cover"
                  placeholderClassName="mx-auto aspect-[9/16] w-48 rounded-xl"
                  unavailableText="Thumbnail unavailable — no render yet for this template"
                />
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-semibold">{t.name}{t.default ? " · default" : ""}</h3>
                </div>
                <p className="text-sm text-muted">{cleanDescription(t.description)}</p>
              </article>
            ))}
          </div>
        ) : (
          <div className="panel text-sm text-muted">
            The video templates could not be loaded. Refresh the page to try again — the other template families below still work.
          </div>
        )}
      </section>
            ),
          },
          {
            id: "motion",
            label: "Motion templates",
            count: String(motionTemplates.templates.length),
            content: (
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Motion templates ({motionTemplates.templates.length}) — rendered locally, pick by looking</h2>
        <p className="text-sm text-muted">
          Each motion template is a local render — an HTML + animation composition
          built from a script and rendered on this machine, no AI video model
          involved. The thumbnail under each one is a real frame from that
          template&apos;s own render, not a stock photo.
        </p>
        <GalleryFilter targetId="motion-gallery" label="motion templates" total={motionTemplates.templates.length} />
        {motionTemplates.templates.length ? (
          <div id="motion-gallery" className="cv-grid grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {motionTemplates.templates.map((t) => (
              <MotionTemplateCard key={t.key} name={t.name} kind={t.kind} description={t.description} thumbnailPath={`/templates/motion/${t.key}/thumbnail`} />
            ))}
          </div>
        ) : (
          <div className="panel text-sm text-muted">
            The motion templates could not be loaded. Refresh the page to try again — the other template families still work.
          </div>
        )}
      </section>
            ),
          },
          {
            id: "media-pools",
            label: "Media pools",
            content: <MediaPoolsPanel />,
          },
          {
            id: "carousel",
            label: "Carousel family",
            count: sample ? `${sample.set.slides.length} slides` : undefined,
            content: (
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Carousel family ({sample ? sample.set.slides.length : 0} slides) — rendered live</h2>
        <p className="text-sm text-muted">
          One carousel is cover → second hook → stake → one body slide per idea → proof →
          summary → end. Every slide is 1080×1350 and shares one visual system. The end slide
          carries exactly one ask: comment the keyword and the influencer DMs the guide. Sample
          below: “{CAROUSEL_SAMPLE.topic}”, {CAROUSEL_SAMPLE.style} style, keyword{" "}
          “{CAROUSEL_SAMPLE.keyword}”, hook formula {humanTitle(CAROUSEL_SAMPLE.hookFormula)}.
        </p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {HOOK_FORMULAS.map((f) => (
            <div key={f.key} className="rounded-xl border border-stroke bg-inset px-3 py-2 text-xs text-foreground/70">
              <span className="font-medium text-foreground/90">{humanTitle(f.name)}</span>
              <span className="mt-0.5 block text-muted">{f.pattern}</span>
            </div>
          ))}
        </div>
        <p className="text-xs text-muted">
          Cover-hook formulas — every hook is kept to 5–10 words. Build your own set from
          Studio → Create carousel.
        </p>
        {sample ? (
          <div className="cv-grid grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {sample.set.slides.map((s, i) => (
              <article className="panel space-y-3" key={`${s.role}-${i}`}>
                <LazyPreviewImage
                  path={previewPath(s.id, sample.texts[i])}
                  alt={`${s.role} slide preview`}
                  className="aspect-[4/5] w-full rounded-xl border border-stroke bg-inset object-contain"
                  placeholderClassName="aspect-[4/5] w-full rounded-xl"
                />
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-semibold">
                    Slide {i + 1} · {humanTitle(s.role)}
                  </h3>
                  <span className="status-pill">
                    {s.size[0]}×{s.size[1]}
                  </span>
                </div>
                <p className="text-sm text-muted">{ROLE_BLURBS[s.role] ?? s.role}</p>
                <p className="whitespace-pre-line text-sm text-foreground/80">{sample.texts[i]}</p>
                {s.role === "end" ? (
                  <p className="text-xs text-muted">
                    Keyword call-to-action — comment “{sample.set.keyword ?? CAROUSEL_SAMPLE.keyword}” to trigger the DM guide.
                  </p>
                ) : null}
              </article>
            ))}
          </div>
        ) : (
          <div className="panel text-sm text-muted">
            The live carousel sample could not be loaded. Refresh to try
            again — the three carousel templates are still listed below.
          </div>
        )}
      </section>
            ),
          },
          {
            id: "editor",
            label: "Style editor",
            content: <TemplateStyleEditor templates={templates} />,
          },
          {
            id: "captions",
            label: "Caption styles",
            content: <CaptionStylesSection />,
          },
          {
            id: "quote",
            label: "Quote templates",
            count: String(templates.length),
            content: (
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Quote templates ({templates.length})</h2>
      <GalleryFilter targetId="quote-gallery" label="quote templates" total={templates.length} />
      <div id="quote-gallery" className="cv-grid grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {templates.map((t) => (
          <article className="panel space-y-3" key={t.id} data-gallery-item data-search={`${t.name} ${t.id} ${t.form} ${t.family ?? ""} ${t.description}`}>
            <LazyPreviewImage
              path={previewPath(t.id, SAMPLE_TEXT[t.id] ?? t.preview_text ?? "Hello, world.")}
              alt={`${t.name} preview`}
              className="aspect-[4/5] w-full rounded-xl border border-stroke bg-inset object-contain"
              placeholderClassName="aspect-[4/5] w-full rounded-xl"
            />
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="font-semibold">{t.name}</h3>
              <span className="status-pill">
                {humanTitle(t.form)} · {t.size[0]}×{t.size[1]}
              </span>
            </div>
            <p className="text-sm text-muted">{t.description}</p>
            <p className="text-xs text-muted">
              {[t.family ? humanTitle(t.family) : null, t.slide_role ? humanTitle(t.slide_role) : null, t.is_carousel_family ? "Carousel family" : null].filter(Boolean).join(" · ")}
            </p>
            {t.palette ? (
              <p className="flex items-center gap-2 text-xs text-muted">
                <span className="inline-block h-3 w-3 rounded-full border border-stroke-2" style={{ backgroundColor: t.palette.background }} />
                <span className="inline-block h-3 w-3 rounded-full border border-stroke-2" style={{ backgroundColor: t.palette.text }} />
                <span className="inline-block h-3 w-3 rounded-full border border-stroke-2" style={{ backgroundColor: t.palette.accent }} />
                <span>{(t.fonts ?? []).join(", ")}</span>
              </p>
            ) : null}
          </article>
        ))}
      </div>
      </section>
            ),
          },
        ]}
      />
    </div>
  );
}
