"use client";

import { useRouter } from "next/navigation";
import { scrollIntoViewSafe } from "@/lib/motion";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import { useTemplateCatalog } from "@/lib/template-catalog";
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

import { DraftBanner, useAutosaveDraft } from "@/components/FormKit";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

type Page = { id: number; platform: string; page_name?: string; page_id: string };
type Template = { id: string; name: string; form: string; description: string };
type Niche = {
  id: string;
  name: string;
  description: string;
  formats: string[];
  hook_style: string;
  payoff_interval_s: number;
  chapter_rhythm_s: number;
  caption_template_key: string;
  caption_label: string;
  example_creators: string[];
  difficulty: string;
  difficulty_note: string;
};

// Wave 112: wizard step labels/hints localize at render (td keys);
// ids stay stable. Wizard itself stays i18n-free (Wave 80).
const STEP_DEFS = [
  { id: "identity", labelKey: "identityWord", labelEn: "Identity", hintKey: "stepIdentityHint", hintEn: "Name, handle and how often it posts." },
  { id: "niche", labelKey: "nicheWord", labelEn: "Niche", hintKey: "stepNicheHint", hintEn: "Pick a niche from the bank, or use a custom one." },
  { id: "pages", labelKey: "pagesWord", labelEn: "Pages", hintKey: "stepPagesHint", hintEn: "Choose the pages this influencer feeds." },
  { id: "templates", labelKey: "templatesWord", labelEn: "Templates", hintKey: "stepTemplatesHint", hintEn: "Preferred templates — leave all unchecked for the defaults." },
  { id: "review", labelKey: "reviewWord", labelEn: "Review", hintKey: "stepReviewHint", hintEn: "Check everything, then create the influencer." },
] as const;
const STEPS = STEP_DEFS;

export function InfluencerForm({ pages }: { pages: Page[]; templates?: Template[] }) {
  const [locale] = useLocale();
  const steps: WizardStepDef[] = STEP_DEFS.map((st) => ({
    id: st.id, label: td(locale, st.labelKey, st.labelEn), hint: td(locale, st.hintKey, st.hintEn),
  }));
  const { families: templateFamilies, catalogError, retryCatalog } = useTemplateCatalog();
  const catalogNames = new Map(
    templateFamilies.flatMap((f) => f.templates.map((t) => [t.id, t.name] as const)),
  );
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [username, setUsername] = useState("");
  const [adjectives, setAdjectives] = useState("");
  const [selectedPages, setSelectedPages] = useState<number[]>(pages[0] ? [pages[0].id] : []); // wave 13B: pre-select first Page (agent wizard already did)
  const [selectedTemplates, setSelectedTemplates] = useState<string[]>([]);
  const [frequency, setFrequency] = useState(1);
  const [instagramCrosspost, setInstagramCrosspost] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const errorRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (error) {
      scrollIntoViewSafe(errorRef.current, { block: "center" });
      errorRef.current?.focus({ preventScroll: true });
    }
  }, [error]);

  // Wizard state lives here in the parent, so Back never loses typed input.
  const [step, setStep] = useState(0);
  const [furthest, setFurthest] = useState(0);

  // P4 niche bank: the user picks a niche from the bank. Nothing here
  // auto-assigns one — no selection means no niche (global defaults).
  const [niches, setNiches] = useState<Niche[]>([]);
  const [nichesError, setNichesError] = useState("");
  const [nicheQuery, setNicheQuery] = useState("");
  const [selectedNiche, setSelectedNiche] = useState("");
  const [customMode, setCustomMode] = useState(false);
  const [customNiche, setCustomNiche] = useState("");

  const [nichesLoading, setNichesLoading] = useState(true);

  // Wave 17 autosave: the whole wizard survives refresh/crash.
  const autosaveFields = {
    name, description, username, adjectives, selectedPages, selectedTemplates,
    frequency, instagramCrosspost, selectedNiche, customMode, customNiche, step,
  };
  const autosaveMeaningful = [name, description, username, adjectives, customNiche]
    .some((v) => v.trim()) || selectedNiche !== "" || selectedTemplates.length > 0;
  const { restored, savedAt, clearDraft, dismissRestored } = useAutosaveDraft(
    "agentic:influencer:new-draft",
    autosaveMeaningful ? JSON.stringify(autosaveFields) : "",
  );
  const restoreAutosave = () => {
    if (!restored) return;
    try {
      const d = JSON.parse(restored) as Partial<typeof autosaveFields>;
      if (typeof d.name === "string") setName(d.name);
      if (typeof d.description === "string") setDescription(d.description);
      if (typeof d.username === "string") setUsername(d.username);
      if (typeof d.adjectives === "string") setAdjectives(d.adjectives);
      if (Array.isArray(d.selectedPages)) {
        const valid = d.selectedPages.filter((id) => pages.some((pg) => pg.id === id));
        if (valid.length) setSelectedPages(valid);
      }
      if (Array.isArray(d.selectedTemplates)) setSelectedTemplates(d.selectedTemplates);
      if (typeof d.frequency === "number") setFrequency(d.frequency);
      if (typeof d.instagramCrosspost === "boolean") setInstagramCrosspost(d.instagramCrosspost);
      if (typeof d.selectedNiche === "string") setSelectedNiche(d.selectedNiche);
      if (typeof d.customMode === "boolean") setCustomMode(d.customMode);
      if (typeof d.customNiche === "string") setCustomNiche(d.customNiche);
      if (typeof d.step === "number") {
        const target = Math.min(Math.max(0, d.step), STEPS.length - 1);
        setFurthest(target); setStep(target);
      }
    } catch { /* corrupted draft: ignore */ }
    dismissRestored();
  };

  // Fetch only — state updates land in the promise callbacks, so the
  // mount effect below never sets state synchronously. nichesLoading
  // already starts true for the first load.
  const fetchNiches = useCallback(() => {
    return apiGetJson<{ niches: Niche[] }>("/niches")
      .then((data) => setNiches(data.niches || []))
      .catch(() =>
        setNichesError(td(locale, "nicheBankLoadFailed", "The niche bank could not be loaded right now. Retry, or use a custom niche below — you can also continue with no niche.")),
      )
      .finally(() => setNichesLoading(false));
  }, [locale]);

  // Retry button (event handler): show the loading state immediately.
  function loadNiches() {
    setNichesLoading(true);
    setNichesError("");
    void fetchNiches();
  }

  // Load the niche bank on mount (and if the UI language changes,
  // so a load error is re-worded in the new language).
  useEffect(() => {
    void fetchNiches();
  }, [fetchNiches]);

  const filteredNiches = useMemo(() => {
    const q = nicheQuery.trim().toLowerCase();
    if (!q) return niches;
    return niches.filter(
      (n) =>
        n.id.includes(q) ||
        n.name.toLowerCase().includes(q) ||
        n.description.toLowerCase().includes(q),
    );
  }, [niches, nicheQuery]);

  const chosenNiche = niches.find((n) => n.id === selectedNiche);

  function toggle(list: number[] | string[], value: number | string, set: (v: never[]) => void) {
    const has = (list as (number | string)[]).includes(value);
    set((has ? list.filter((v) => v !== value) : [...list, value]) as never[]);
  }

  function goTo(index: number) {
    if (index < 0 || index >= STEPS.length || index > furthest) return;
    setError("");
    setStep(index);
  }

  function next() {
    // Per-step validation: block and show the error in-step, do not advance.
    if (step === 0 && !name.trim()) {
      setError(td(locale, "giveInfluencerName", "Give the influencer a name."));
      return;
    }
    if (step === 2 && !selectedPages.length) {
      setError(td(locale, "selectPageForInfluencer", "Select at least one page for the influencer to feed."));
      return;
    }
    setError("");
    const nextStep = Math.min(step + 1, STEPS.length - 1);
    setFurthest((f) => Math.max(f, nextStep));
    setStep(nextStep);
  }

  /** Fast path (wave 13B): niche and templates are optional and the
   *  first Page is pre-selected, so name alone reaches Review. */
  function skipToReview() {
    if (!name.trim()) { setStep(0); setError(td(locale, "giveInfluencerName", "Give the influencer a name.")); return; }
    if (!selectedPages.length) {
      setStep(2); setFurthest((f) => Math.max(f, 2));
      setError(td(locale, "selectPageForInfluencer", "Select at least one page for the influencer to feed."));
      return;
    }
    setError("");
    setFurthest(STEPS.length - 1);
    setStep(STEPS.length - 1);
  }

  function back() {
    if (step > 0) {
      setError("");
      setStep(step - 1);
    }
  }

  async function save() {
    setError("");
    if (!name.trim()) return setError(td(locale, "giveInfluencerName", "Give the influencer a name."));
    if (!selectedPages.length) return setError(td(locale, "selectPageForInfluencer", "Select at least one page for the influencer to feed."));
    const niche = customMode ? customNiche.trim() : selectedNiche;
    setBusy(true);
    try {
      // Backend requires user_id (must match the signed-in user). The api
      // helper rewrites this placeholder from the session, same as the
      // agent builder does — without it POST /influencers 422s and the
      // form can never create anything.
      const created = await apiPostJson<{ id: number }>("/influencers", {
        user_id: 1,
        name: name.trim(),
        niche,
        description: description.trim(),
        persona: {
          username: username.trim(),
          adjectives: adjectives.split(",").map((a) => a.trim()).filter(Boolean),
        },
        page_ids: selectedPages,
        preferred_templates: selectedTemplates,
        posting_frequency: frequency,
        instagram_crosspost_enabled: instagramCrosspost,
      });
      clearDraft();
      router.push(`/influencers/${created.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : td(locale, "couldNotCreateInfluencer", "Could not create the influencer"));
    } finally {
      setBusy(false);
    }
  }

  const nicheSummary = customMode
    ? customNiche.trim()
      ? td(locale, "customUnresearched", "{niche} (custom, unresearched)", { niche: customNiche.trim() })
      : td(locale, "customNicheNotEntered", "Custom niche (not entered yet)")
    : chosenNiche
      ? chosenNiche.name
      : td(locale, "noNicheDefaults", "No niche (global defaults)");
  const pageSummary = selectedPages.length
    ? selectedPages
        .map((id) => {
          const p = pages.find((pg) => pg.id === id);
          return p ? `${p.page_name || p.page_id} (${p.platform})` : td(locale, "pageNum", "Page {id}", { id: String(id) });
        })
        .join(", ")
    : td(locale, "noneSelected", "None selected");
  const templateSummary = selectedTemplates.length
    ? selectedTemplates
        .map((id) => catalogNames.get(id) || id)
        .join(", ")
    : td(locale, "defaultsNonePreferred", "Defaults (none preferred)");

  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (step < STEPS.length - 1) next();
        else void save();
      }}
    >
      <WizardProgress steps={steps} current={step} furthest={furthest} onStep={goTo} />
      {restored ? (
        <DraftBanner onRestore={restoreAutosave} onDiscard={clearDraft} />
      ) : savedAt ? (
        <p role="status" className="text-xs text-muted">{td(locale, "draftAutosavedAt", "Draft autosaved on this device at {time}.", { time: savedAt.toLocaleTimeString() })}</p>
      ) : null}
      {!pages.length ? (
        <div className="panel flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-warning">{td(locale, "noPageWizardWarn", "No Facebook Page is connected yet. An influencer needs at least one Page to feed, so connect a Page before you can finish this wizard.")}</p>
          <a href="/pages/connect" className="action action-primary">{td(locale, "connectAPage", "Connect a Page")}</a>
        </div>
      ) : null}
      {error ? (
        <p ref={errorRef} id="influencer-wizard-error" role="alert" tabIndex={-1} className="panel scroll-mt-24 border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] text-sm text-danger">
          {error}
        </p>
      ) : null}

      {step === 0 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">{td(locale, "identityWord", "Identity")}</h2>
          <p className="text-sm text-muted">{td(locale, "identityFormIntro", "The influencer runs itself once it has pages: it picks topics in its niche, drafts, passes a quality check, and adapts each post to every selected channel.")}</p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="block text-sm">
              {td(locale, "nameWord", "Name")}
              <input
                className={`field mt-1 ${error === td(locale, "giveInfluencerName", "Give the influencer a name.") ? "border-[color-mix(in_srgb,var(--danger)_70%,transparent)] ring-2 ring-[color-mix(in_srgb,var(--danger)_30%,transparent)]" : ""}`}
                aria-invalid={error === td(locale, "giveInfluencerName", "Give the influencer a name.") || undefined}
                aria-describedby={error === td(locale, "giveInfluencerName", "Give the influencer a name.") ? "influencer-wizard-error" : undefined}
                value={name}
                onChange={(e) => { setName(e.target.value); if (error === td(locale, "giveInfluencerName", "Give the influencer a name.")) setError(""); }}
                placeholder="Anna"
              />
            </label>
            <label className="block text-sm">
              {td(locale, "handleWord", "Handle")}
              <input className="field mt-1" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="@anna" />
            </label>
            <label className="block text-sm">
              {td(locale, "adjectivesComma", "Adjectives (comma-separated)")}
              <input className="field mt-1" value={adjectives} onChange={(e) => setAdjectives(e.target.value)} placeholder={td(locale, "traitsPh", "witty, warm, direct")} />
            </label>
          </div>
          <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
            <label className="block text-sm">
              {td(locale, "descriptionWord", "Description")}
              <textarea className="field mt-1" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
            </label>
            <label className="block text-sm">
              {td(locale, "postsPerDay", "Posts per day")}
              <input className="field mt-1" type="number" min={1} max={48} value={frequency} onChange={(e) => setFrequency(Number(e.target.value))} />
              <span className="mt-1.5 flex flex-wrap gap-1.5" role="group" aria-label={td(locale, "postingFreqPresets", "Posting frequency presets")}>
                {[1, 2, 3, 6].map((n) => (
                  <button key={n} type="button" aria-pressed={frequency === n}
                    onClick={() => setFrequency(n)}
                    className={`min-h-11 rounded-full border px-3 text-xs ${frequency === n ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] font-semibold" : "border-stroke bg-inset"}`}>
                    {td(locale, "perDayShort", "{count}/day", { count: String(n) })}
                  </button>
                ))}
              </span>
            </label>
          </div>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={instagramCrosspost} onChange={(e) => setInstagramCrosspost(e.target.checked)} />
            {td(locale, "igCrosspostDefaultOn", "Cross-post to linked Instagram (on by default for new influencers)")}
          </label>
        </section>
      ) : null}

      {step === 1 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">{td(locale, "nicheWord", "Niche")}</h2>
          <div>
            <span className="text-sm font-medium">{td(locale, "nichePickBank", "Niche — pick one from the bank")}</span>
            <p className="mt-1 text-sm text-muted">{td(locale, "nicheChooseHelp", "You choose the niche; the system never picks one for you. Picking a niche sets the influencer's pacing and caption style. Leave it blank for no niche (global defaults).")}</p>
            {nichesError ? (
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <p role="alert" className="text-sm text-danger">{nichesError}</p>
                <button type="button" className="action" onClick={loadNiches} disabled={nichesLoading}>
                  {nichesLoading ? td(locale, "retryingWord", "Retrying…") : td(locale, "retryWord", "Retry")}
                </button>
              </div>
            ) : null}
            {!customMode ? (
              <div className="mt-3 space-y-2">
                <input
                  className="field"
                  value={nicheQuery}
                  onChange={(e) => setNicheQuery(e.target.value)}
                  placeholder={td(locale, "searchNichesPh", "Search niches — e.g. science, finance, true crime")}
                  aria-label={td(locale, "searchNiches", "Search niches")}
                />
                <div className="max-h-72 space-y-2 overflow-y-auto pr-1" role="group" aria-label={td(locale, "nichesWord", "Niches")}>
                  <button
                    type="button"
                    aria-pressed={selectedNiche === ""}
                    onClick={() => setSelectedNiche("")}
                    className={`block w-full rounded-lg border p-3 text-left text-sm ${
                      selectedNiche === "" ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)]" : "border-stroke bg-surface"
                    }`}
                  >
                    <span className="font-medium">{td(locale, "noNicheWord", "No niche")}</span>
                    <span className="mt-0.5 block text-muted">{td(locale, "globalDefaultsNote", "Global defaults: payoff every 5s, chapter every 120s, bold captions.")}</span>
                  </button>
                  {filteredNiches.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      aria-pressed={selectedNiche === n.id}
                      onClick={() => setSelectedNiche(n.id)}
                      className={`block w-full rounded-lg border p-3 text-left text-sm ${
                        selectedNiche === n.id ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)]" : "border-stroke bg-surface"
                      }`}
                    >
                      <span className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="font-medium">{n.name}</span>
                        <span className="text-xs text-muted">{td(locale, "payoffChapter", "payoff {payoff}s · chapter {chapter}s · {caption}", { payoff: String(n.payoff_interval_s), chapter: String(n.chapter_rhythm_s), caption: n.caption_label })}</span>
                      </span>
                      <span className="mt-0.5 block text-muted">{n.description}</span>
                      <span className="mt-1 block text-xs text-muted">
                        {td(locale, "formatsHook", "Formats: {formats} · Hook: {hook} · {difficulty}", { formats: n.formats.join(", "), hook: n.hook_style, difficulty: n.difficulty })}
                        {n.example_creators.length ? ` · ${td(locale, "egList", "e.g. {list}", { list: n.example_creators.join(", ") })}` : ""}
                      </span>
                    </button>
                  ))}
                  {!filteredNiches.length && niches.length ? (
                    <p className="text-sm text-muted">{td(locale, "noNichesMatch", "No niches match that search.")}</p>
                  ) : null}
                  {nichesLoading && !niches.length ? <p className="text-sm text-muted">{td(locale, "loadingNiches", "Loading niches…")}</p> : null}
                </div>
                {chosenNiche ? (
                  <p className="text-sm text-muted">{td(locale, "selectedNicheNote", "Selected: {name} — {note}", { name: chosenNiche.name, note: chosenNiche.difficulty_note })}</p>
                ) : null}
                <button type="button" className="text-sm text-success underline" onClick={() => setCustomMode(true)}>
                  {td(locale, "useCustomNiche", "Use a custom niche instead")}
                </button>
              </div>
            ) : (
              <div className="mt-3 space-y-2">
                <label className="block text-sm">
                  {td(locale, "customNicheUnresearched", "Custom niche (unresearched)")}
                  <input
                    className="field mt-1"
                    value={customNiche}
                    onChange={(e) => setCustomNiche(e.target.value)}
                    placeholder={td(locale, "spaceNewsPh", "space news")}
                  />
                </label>
                <p className="text-sm text-warning">{td(locale, "customNicheWarn", "Unresearched custom niche — uses the global defaults (payoff 5s, chapter 120s, bold captions) because no research backs its pacing.")}</p>
                <button
                  type="button"
                  className="text-sm text-success underline"
                  onClick={() => {
                    setCustomMode(false);
                    setCustomNiche("");
                  }}
                >
                  {td(locale, "backToNicheBank", "Back to the niche bank")}
                </button>
              </div>
            )}
          </div>
        </section>
      ) : null}

      {step === 2 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">{td(locale, "pagesItFeeds", "Pages it feeds")}</h2>
          <p className="text-sm text-muted">{td(locale, "pagesPrimaryHelp", "The first selected page is the primary page. The same brand can appear on several channels.")}</p>
          {pages.length > 1 ? (
            <div className="flex flex-wrap gap-2">
              <button type="button" className="action" onClick={() => setSelectedPages(pages.map((pg) => pg.id))}>
                {td(locale, "selectAllPagesCount", "Select all {count} pages", { count: String(pages.length) })}
              </button>
              <button type="button" className="action" onClick={() => setSelectedPages(pages[0] ? [pages[0].id] : [])}>
                {td(locale, "primaryPageOnly", "Primary page only")}
              </button>
            </div>
          ) : null}
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {pages.map((p) => (
              <label key={p.id} className="flex min-h-11 items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={selectedPages.includes(p.id)}
                  onChange={() => toggle(selectedPages, p.id, setSelectedPages)}
                />
                {p.page_name || p.page_id} ({p.platform})
              </label>
            ))}
          </div>
          {!pages.length ? (
            <div className="space-y-3">
              <p className="text-sm text-muted">{td(locale, "noPagePickHelp", "No Facebook Page is connected yet — connect one first, then come back and pick it here.")}</p>
              <a href="/pages/connect" className="action action-primary inline-flex">{td(locale, "connectAPage", "Connect a Page")}</a>
            </div>
          ) : null}
        </section>
      ) : null}

      {step === 3 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">{td(locale, "preferredTemplates", "Preferred templates")}</h2>
          <p className="text-sm text-muted">{td(locale, "templatesPickHelp", "The AI picks the first preferred template that fits the channel form. Leave all unchecked for the defaults.")}</p>
          <TemplatePicker
            families={templateFamilies}
            catalogError={catalogError}
            retryCatalog={retryCatalog}
            selected={selectedTemplates}
            onChange={setSelectedTemplates}
          />
        </section>
      ) : null}

      {step === 4 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">{td(locale, "reviewCreate", "Review & create")}</h2>
          <p className="text-sm text-muted">{td(locale, "reviewHelp", "Check everything below. Go back to any step to change it — nothing is lost.")}</p>
          <dl className="grid gap-x-8 gap-y-3 text-sm lg:grid-cols-2">
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "nameWord", "Name")}</dt>
              <dd>{name.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "handleWord", "Handle")}</dt>
              <dd>{username.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "adjectivesWord", "Adjectives")}</dt>
              <dd>{adjectives.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "descriptionWord", "Description")}</dt>
              <dd>{description.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "postsPerDay", "Posts per day")}</dt>
              <dd>{frequency}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "instagramWord", "Instagram")}</dt>
              <dd>{instagramCrosspost ? td(locale, "crosspostOn", "Cross-post on") : td(locale, "crosspostOff", "Cross-post off")}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "nicheWord", "Niche")}</dt>
              <dd>{nicheSummary}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "pagesWord", "Pages")}</dt>
              <dd>{pageSummary}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">{td(locale, "templatesWord", "Templates")}</dt>
              <dd>{templateSummary}</dd>
            </div>
          </dl>
        </section>
      ) : null}

      {step === 2 && !selectedPages.length ? (
        <p className="text-sm text-muted">
          {pages.length
            ? td(locale, "selectPageContinue", "Select at least one page above to continue.")
            : td(locale, "connectPageContinue", "Connect a Page above to continue — there is nothing to select yet.")}
        </p>
      ) : null}
      <WizardNav
        onBack={back}
        onNext={step === STEPS.length - 1 ? () => void save() : next}
        nextLabel={
          step === STEPS.length - 1 ? td(locale, "createInfluencer", "Create influencer")
          : step === 1 && !selectedNiche && !customNiche.trim() ? td(locale, "skipNicheDefaults", "Skip niche — use defaults")
          : step === 3 && !selectedTemplates.length ? td(locale, "skipTemplatesDefaults", "Skip templates — use defaults")
          : td(locale, "nextWord2", "Next")
        }
        nextDisabled={step === 2 && !selectedPages.length}
        backHidden={step === 0}
        onSkip={step < STEPS.length - 1 ? skipToReview : undefined}
        skipLabel={td(locale, "skipReviewDefaults", "Skip to review — use defaults")}
        skipDisabled={!selectedPages.length}
        busy={busy}
      />
    </form>
  );
}
