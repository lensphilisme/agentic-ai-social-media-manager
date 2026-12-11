import { cookies } from "next/headers";
import { TopBar } from "@/components/TopBar";
import { SectionTabs } from "@/components/SectionTabs";
import { CaptionStylesSection } from "@/components/CaptionStylesSection";
import { apiGetJson } from "@/lib/server-api";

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
      return `Comment '${CAROUSEL_SAMPLE.keyword}' and I'll DM you the guide`;
    default:
      return "";
  }
}

async function carouselSample(): Promise<{ set: CarouselSet; texts: string[]; previews: (string | null)[] } | null> {
  try {
    const items = CAROUSEL_SAMPLE.ideas.map((i) => `${i.heading}: ${i.body}`).join(" | ");
    const set = await apiGetJson<CarouselSet>(
      `/templates/carousel/set?style=${CAROUSEL_SAMPLE.style}` +
      `&title=${encodeURIComponent(CAROUSEL_SAMPLE.topic)}` +
      `&items=${encodeURIComponent(items)}` +
      `&keyword=${CAROUSEL_SAMPLE.keyword}&hook_formula=${CAROUSEL_SAMPLE.hookFormula}`
    );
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
    const previews = await Promise.all(set.slides.map((s, i) => previewDataUri(s.id, texts[i])));
    return { set, texts, previews };
  } catch {
    return null;
  }
}
function internalBase() {
  const publicBase = process.env.NEXT_PUBLIC_API_BASE_URL || "";
  return process.env.API_BASE_URL || (/^https?:\/\//.test(publicBase) ? publicBase : "http://localhost:8000");
}

async function previewDataUri(templateId: string, text: string): Promise<string | null> {
  try {
    const cookie = (await cookies()).toString();
    const res = await fetch(
      `${internalBase()}/templates/${templateId}/preview?text=${encodeURIComponent(text)}`,
      { headers: { Cookie: cookie }, cache: "no-store", signal: AbortSignal.timeout(30000) }
    );
    if (!res.ok) return null;
    const buf = Buffer.from(await res.arrayBuffer());
    return `data:image/png;base64,${buf.toString("base64")}`;
  } catch {
    return null;
  }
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

async function videoThumbnailDataUri(key: string): Promise<string | null> {
  try {
    const cookie = (await cookies()).toString();
    const res = await fetch(
      `${internalBase()}/templates/video/${key}/thumbnail`,
      { headers: { Cookie: cookie }, cache: "no-store", signal: AbortSignal.timeout(30000) }
    );
    if (!res.ok) return null;
    const buf = Buffer.from(await res.arrayBuffer());
    return `data:image/jpeg;base64,${buf.toString("base64")}`;
  } catch {
    return null;
  }
}

async function motionThumbnailDataUri(key: string): Promise<string | null> {
  try {
    const cookie = (await cookies()).toString();
    const res = await fetch(
      `${internalBase()}/templates/motion/${key}/thumbnail`,
      { headers: { Cookie: cookie }, cache: "no-store", signal: AbortSignal.timeout(30000) }
    );
    if (!res.ok) return null;
    const buf = Buffer.from(await res.arrayBuffer());
    return `data:image/jpeg;base64,${buf.toString("base64")}`;
  } catch {
    return null;
  }
}

export default async function TemplatesPage() {
  const [{ templates }, sample, videoTemplates, motionTemplates] = await Promise.all([
    apiGetJson<{ templates: Template[] }>("/templates"),
    carouselSample(),
    apiGetJson<{ templates: VideoTemplate[] }>("/templates/video").catch(() => ({ templates: [] as VideoTemplate[] })),
    apiGetJson<{ templates: MotionTemplate[] }>("/templates/motion").catch(() => ({ templates: [] as MotionTemplate[] })),
  ]);
  const videoThumbs = await Promise.all(videoTemplates.templates.map((t) => videoThumbnailDataUri(t.key)));
  const motionThumbs = await Promise.all(motionTemplates.templates.map((t) => motionThumbnailDataUri(t.key)));
  const previews = await Promise.all(
    templates.map((t) => previewDataUri(t.id, SAMPLE_TEXT[t.id] ?? t.preview_text ?? "Hello, world."))
  );
  const families = [...new Set(templates.map((t) => t.family ?? "other"))];
  return (
    <div className="space-y-7">
      <TopBar title="Templates" />
      <p className="text-sm text-white/65">
        Quote-with-text posts are always rendered from these templates — never from an
        AI image generator. The AI picks the first preferred template that fits the channel form; an
        influencer with no preference gets the per-form default. {templates.length} templates
        in {families.length} families ({families.join(", ")}), rendered by Pillow and Satori
        from the same ids. Each template takes per-render colours and a per-influencer
        watermark (on by default, bottom-right).
      </p>

      {/* One family at a time: the full page used to stack video templates,
          the carousel sample and all 22 quote templates into one endless
          scroll. Tabs keep each family one focused screen. */}
      <SectionTabs
        defaultTab="video"
        keepMounted
        tabs={[
          {
            id: "video",
            label: "Video templates",
            count: String(videoTemplates.templates.length),
            content: (
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Video templates — pick by looking, not by name</h2>
        <p className="text-sm text-white/65">
          Each video template is a visual system — framing, captions, cuts, colour.
          The thumbnail under each one is a real frame from a test render with that
          template, not a stock photo. Pick one in Studio → Prompt / link → AI video.
        </p>
        {videoTemplates.templates.length ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {videoTemplates.templates.map((t, i) => (
              <article className="panel space-y-3" key={t.key}>
                {videoThumbs[i] ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={videoThumbs[i]!} alt={`${t.name} — real frame from a test render`} className="mx-auto aspect-[9/16] w-48 rounded-xl border border-white/10 object-cover" />
                ) : (
                  <div className="rounded-xl border border-white/10 p-6 text-sm text-white/60">Thumbnail unavailable — no render yet for this template</div>
                )}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-semibold">{t.name}{t.default ? " · default" : ""}</h3>
                </div>
                <p className="text-sm text-white/65">{t.description}</p>
              </article>
            ))}
          </div>
        ) : (
          <div className="panel text-sm text-white/65">
            The video templates could not be loaded (the backend video endpoint did not answer).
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
        <h2 className="text-lg font-semibold">Motion templates — rendered locally, pick by looking</h2>
        <p className="text-sm text-white/65">
          Each motion template is a local render — an HTML + animation composition
          built from a script and rendered on this machine, no AI video model
          involved. The thumbnail under each one is a real frame from that
          template&apos;s own render, not a stock photo.
        </p>
        {motionTemplates.templates.length ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {motionTemplates.templates.map((t, i) => (
              <article className="panel space-y-3" key={t.key}>
                {motionThumbs[i] ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={motionThumbs[i]!} alt={`${t.name} — real frame from a render`} className="mx-auto aspect-[9/16] w-48 rounded-xl border border-white/10 object-cover" />
                ) : (
                  <div className="rounded-xl border border-white/10 p-6 text-sm text-white/60">Thumbnail unavailable — no render yet for this template</div>
                )}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-semibold">{t.name}</h3>
                  {t.kind !== "template" ? (
                    <span className="status-pill">{t.kind === "film" ? "film" : "motifs"}</span>
                  ) : null}
                </div>
                <p className="text-sm text-white/65">{t.description}</p>
              </article>
            ))}
          </div>
        ) : (
          <div className="panel text-sm text-white/65">
            The motion templates could not be loaded (the backend motion endpoint did not answer).
          </div>
        )}
      </section>
            ),
          },
          {
            id: "carousel",
            label: "Carousel family",
            count: sample ? `${sample.set.slides.length} slides` : undefined,
            content: (
      <section className="space-y-4">
        <h2 className="text-lg font-semibold">Carousel family — a full 7-role set, rendered live</h2>
        <p className="text-sm text-white/65">
          One carousel is cover → second hook → stake → one body slide per idea → proof →
          summary → end. Every slide is 1080×1350 and shares one visual system. The end slide
          carries exactly one ask: comment the keyword and the influencer DMs the guide. Sample
          below: “{CAROUSEL_SAMPLE.topic}”, {CAROUSEL_SAMPLE.style} style, keyword{" "}
          <span className="font-mono">{CAROUSEL_SAMPLE.keyword}</span>, hook formula{" "}
          <span className="font-mono">{CAROUSEL_SAMPLE.hookFormula}</span>.
        </p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {HOOK_FORMULAS.map((f) => (
            <div key={f.key} className="rounded-xl border border-white/10 bg-black/20 px-3 py-2 text-xs text-white/70">
              <span className="font-mono text-white/90">{f.id}</span> · {f.name}
              <span className="mt-0.5 block font-mono text-white/50">{f.pattern}</span>
            </div>
          ))}
        </div>
        <p className="text-xs text-white/45">
          Cover-hook formulas — every produced hook is validated to 5–10 words, and the judge
          enforces the same range. Build your own set from Studio → Create carousel.
        </p>
        {sample ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {sample.set.slides.map((s, i) => (
              <article className="panel space-y-3" key={`${s.role}-${i}`}>
                {sample.previews[i] ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={sample.previews[i]!} alt={`${s.role} slide preview`} className="w-full rounded-xl border border-white/10" />
                ) : (
                  <div className="rounded-xl border border-white/10 p-6 text-sm text-white/60">Preview unavailable</div>
                )}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-semibold">
                    Slide {i + 1} · {s.role}
                  </h3>
                  <span className="status-pill">
                    {s.id} · {s.size[0]}×{s.size[1]}
                  </span>
                </div>
                <p className="text-sm text-white/65">{ROLE_BLURBS[s.role] ?? s.role}</p>
                <p className="whitespace-pre-line text-sm text-white/80">{sample.texts[i]}</p>
                {s.role === "end" ? (
                  <p className="text-xs text-white/50">
                    Keyword CTA — comment <span className="font-mono">{sample.set.keyword ?? CAROUSEL_SAMPLE.keyword}</span> to trigger the DM guide.
                  </p>
                ) : null}
              </article>
            ))}
          </div>
        ) : (
          <div className="panel text-sm text-white/65">
            The live carousel sample could not be rendered (the backend set endpoint did not
            answer) — the three carousel templates are still listed below.
          </div>
        )}
      </section>
            ),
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
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {templates.map((t, i) => (
          <article className="panel space-y-3" key={t.id}>
            {previews[i] ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={previews[i]!} alt={`${t.name} preview`} className="w-full rounded-xl border border-white/10" />
            ) : (
              <div className="rounded-xl border border-white/10 p-6 text-sm text-white/60">Preview unavailable</div>
            )}
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="font-semibold">{t.name}</h2>
              <span className="status-pill">
                {t.form} · {t.size[0]}×{t.size[1]}
              </span>
            </div>
            <p className="text-sm text-white/65">{t.description}</p>
            <p className="font-mono text-xs text-white/50">
              {t.id}
              {t.family ? ` · ${t.family}` : ""}
              {t.slide_role ? ` · ${t.slide_role}` : ""}
              {t.is_carousel_family ? " · carousel family" : ""}
              {(t.engines ?? []).length ? ` · ${(t.engines ?? []).join("+")}` : ""}
            </p>
            {t.palette ? (
              <p className="flex items-center gap-2 text-xs text-white/50">
                <span className="inline-block h-3 w-3 rounded-full border border-white/20" style={{ backgroundColor: t.palette.background }} />
                <span className="inline-block h-3 w-3 rounded-full border border-white/20" style={{ backgroundColor: t.palette.text }} />
                <span className="inline-block h-3 w-3 rounded-full border border-white/20" style={{ backgroundColor: t.palette.accent }} />
                <span>{(t.fonts ?? []).join(", ")}</span>
              </p>
            ) : null}
            {t.spec_ref ? <p className="text-xs text-white/40">{t.spec_ref}</p> : null}
          </article>
        ))}
      </div>
            ),
          },
        ]}
      />
    </div>
  );
}
