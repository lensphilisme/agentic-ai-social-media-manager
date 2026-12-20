"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { WizardNav, WizardProgress, type WizardStepDef } from "@/components/Wizard";
import { TemplatePicker, useTemplateCatalog } from "@/components/TemplatePicker";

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

const STEPS: WizardStepDef[] = [
  { id: "identity", label: "Identity", hint: "Name, handle and how often it posts." },
  { id: "niche", label: "Niche", hint: "Pick a niche from the bank, or use a custom one." },
  { id: "pages", label: "Pages", hint: "Choose the pages this influencer feeds." },
  { id: "templates", label: "Templates", hint: "Preferred templates — leave all unchecked for the defaults." },
  { id: "review", label: "Review", hint: "Check everything, then create the influencer." },
];

export function InfluencerForm({ pages }: { pages: Page[]; templates?: Template[] }) {
  const { families: templateFamilies, catalogError } = useTemplateCatalog();
  const catalogNames = new Map(
    templateFamilies.flatMap((f) => f.templates.map((t) => [t.id, t.name] as const)),
  );
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [username, setUsername] = useState("");
  const [adjectives, setAdjectives] = useState("");
  const [selectedPages, setSelectedPages] = useState<number[]>([]);
  const [selectedTemplates, setSelectedTemplates] = useState<string[]>([]);
  const [frequency, setFrequency] = useState(1);
  const [instagramCrosspost, setInstagramCrosspost] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const errorRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (error) {
      errorRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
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

  function loadNiches() {
    setNichesLoading(true);
    setNichesError("");
    apiGetJson<{ niches: Niche[] }>("/niches")
      .then((data) => setNiches(data.niches || []))
      .catch(() =>
        setNichesError(
          "The niche bank could not be loaded right now. Retry, or use a custom niche below — you can also continue with no niche.",
        ),
      )
      .finally(() => setNichesLoading(false));
  }

  useEffect(() => {
    loadNiches();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
      setError("Give the influencer a name.");
      return;
    }
    if (step === 2 && !selectedPages.length) {
      setError("Select at least one page for the influencer to feed.");
      return;
    }
    setError("");
    const nextStep = Math.min(step + 1, STEPS.length - 1);
    setFurthest((f) => Math.max(f, nextStep));
    setStep(nextStep);
  }

  function back() {
    if (step > 0) {
      setError("");
      setStep(step - 1);
    }
  }

  async function save() {
    setError("");
    if (!name.trim()) return setError("Give the influencer a name.");
    if (!selectedPages.length) return setError("Select at least one page for the influencer to feed.");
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
      router.push(`/influencers/${created.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the influencer");
    } finally {
      setBusy(false);
    }
  }

  const nicheSummary = customMode
    ? customNiche.trim()
      ? `${customNiche.trim()} (custom, unresearched)`
      : "Custom niche (not entered yet)"
    : chosenNiche
      ? chosenNiche.name
      : "No niche (global defaults)";
  const pageSummary = selectedPages.length
    ? selectedPages
        .map((id) => {
          const p = pages.find((pg) => pg.id === id);
          return p ? `${p.page_name || p.page_id} (${p.platform})` : `Page ${id}`;
        })
        .join(", ")
    : "None selected";
  const templateSummary = selectedTemplates.length
    ? selectedTemplates
        .map((id) => catalogNames.get(id) || id)
        .join(", ")
    : "Defaults (none preferred)";

  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (step < STEPS.length - 1) next();
        else void save();
      }}
    >
      <WizardProgress steps={STEPS} current={step} furthest={furthest} onStep={goTo} />
      {!pages.length ? (
        <div className="panel flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-warning">
            No Facebook Page is connected yet. An influencer needs at least one Page to feed,
            so connect a Page before you can finish this wizard.
          </p>
          <a href="/pages/connect" className="action action-primary">Connect a Page</a>
        </div>
      ) : null}
      {error ? (
        <p ref={errorRef} id="influencer-wizard-error" role="alert" tabIndex={-1} className="panel scroll-mt-24 border-rose-400/40 bg-rose-400/10 text-sm text-danger">
          {error}
        </p>
      ) : null}

      {step === 0 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">Identity</h2>
          <p className="text-sm text-muted">
            The influencer runs itself once it has pages: it picks topics in its niche, drafts,
            passes a quality check, and adapts each post to every selected channel.
          </p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="block text-sm">
              Name
              <input
                className={`field mt-1 ${error === "Give the influencer a name." ? "border-rose-400/70 ring-2 ring-rose-400/30" : ""}`}
                aria-invalid={error === "Give the influencer a name." || undefined}
                aria-describedby={error === "Give the influencer a name." ? "influencer-wizard-error" : undefined}
                value={name}
                onChange={(e) => { setName(e.target.value); if (error === "Give the influencer a name.") setError(""); }}
                placeholder="Anna"
              />
            </label>
            <label className="block text-sm">
              Handle
              <input className="field mt-1" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="@anna" />
            </label>
            <label className="block text-sm">
              Adjectives (comma-separated)
              <input className="field mt-1" value={adjectives} onChange={(e) => setAdjectives(e.target.value)} placeholder="witty, warm, direct" />
            </label>
          </div>
          <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
            <label className="block text-sm">
              Description
              <textarea className="field mt-1" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
            </label>
            <label className="block text-sm">
              Posts per day
              <input className="field mt-1" type="number" min={1} max={48} value={frequency} onChange={(e) => setFrequency(Number(e.target.value))} />
            </label>
          </div>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={instagramCrosspost} onChange={(e) => setInstagramCrosspost(e.target.checked)} />
            Cross-post to linked Instagram (on by default for new influencers)
          </label>
        </section>
      ) : null}

      {step === 1 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">Niche</h2>
          <div>
            <span className="text-sm font-medium">Niche — pick one from the bank</span>
            <p className="mt-1 text-sm text-muted">
              You choose the niche; the system never picks one for you. Picking a niche sets the
              influencer&apos;s pacing and caption style. Leave it blank for no niche (global defaults).
            </p>
            {nichesError ? (
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <p role="alert" className="text-sm text-danger">{nichesError}</p>
                <button type="button" className="action" onClick={loadNiches} disabled={nichesLoading}>
                  {nichesLoading ? "Retrying…" : "Retry"}
                </button>
              </div>
            ) : null}
            {!customMode ? (
              <div className="mt-3 space-y-2">
                <input
                  className="field"
                  value={nicheQuery}
                  onChange={(e) => setNicheQuery(e.target.value)}
                  placeholder="Search niches — e.g. science, finance, true crime"
                  aria-label="Search niches"
                />
                <div className="max-h-72 space-y-2 overflow-y-auto pr-1" role="group" aria-label="Niches">
                  <button
                    type="button"
                    aria-pressed={selectedNiche === ""}
                    onClick={() => setSelectedNiche("")}
                    className={`block w-full rounded-lg border p-3 text-left text-sm ${
                      selectedNiche === "" ? "border-emerald-400/70 bg-emerald-400/10" : "border-stroke bg-white/[0.03]"
                    }`}
                  >
                    <span className="font-medium">No niche</span>
                    <span className="mt-0.5 block text-muted">Global defaults: payoff every 5s, chapter every 120s, bold captions.</span>
                  </button>
                  {filteredNiches.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      aria-pressed={selectedNiche === n.id}
                      onClick={() => setSelectedNiche(n.id)}
                      className={`block w-full rounded-lg border p-3 text-left text-sm ${
                        selectedNiche === n.id ? "border-emerald-400/70 bg-emerald-400/10" : "border-stroke bg-white/[0.03]"
                      }`}
                    >
                      <span className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="font-medium">{n.name}</span>
                        <span className="text-xs text-muted">
                          payoff {n.payoff_interval_s}s · chapter {n.chapter_rhythm_s}s · {n.caption_label}
                        </span>
                      </span>
                      <span className="mt-0.5 block text-muted">{n.description}</span>
                      <span className="mt-1 block text-xs text-muted">
                        Formats: {n.formats.join(", ")} · Hook: {n.hook_style} · {n.difficulty}
                        {n.example_creators.length ? ` · e.g. ${n.example_creators.join(", ")}` : ""}
                      </span>
                    </button>
                  ))}
                  {!filteredNiches.length && niches.length ? (
                    <p className="text-sm text-muted">No niches match that search.</p>
                  ) : null}
                  {nichesLoading && !niches.length ? <p className="text-sm text-muted">Loading niches…</p> : null}
                </div>
                {chosenNiche ? (
                  <p className="text-sm text-muted">
                    Selected: <strong className="text-foreground/85">{chosenNiche.name}</strong> — {chosenNiche.difficulty_note}
                  </p>
                ) : null}
                <button type="button" className="text-sm text-success underline" onClick={() => setCustomMode(true)}>
                  Use a custom niche instead
                </button>
              </div>
            ) : (
              <div className="mt-3 space-y-2">
                <label className="block text-sm">
                  Custom niche (unresearched)
                  <input
                    className="field mt-1"
                    value={customNiche}
                    onChange={(e) => setCustomNiche(e.target.value)}
                    placeholder="space news"
                  />
                </label>
                <p className="text-sm text-warning">
                  Unresearched custom niche — uses the global defaults (payoff 5s, chapter 120s,
                  bold captions) because no research backs its pacing.
                </p>
                <button
                  type="button"
                  className="text-sm text-success underline"
                  onClick={() => {
                    setCustomMode(false);
                    setCustomNiche("");
                  }}
                >
                  Back to the niche bank
                </button>
              </div>
            )}
          </div>
        </section>
      ) : null}

      {step === 2 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">Pages it feeds</h2>
          <p className="text-sm text-muted">The first selected page is the primary page. The same brand can appear on several channels.</p>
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
              <p className="text-sm text-muted">
                No Facebook Page is connected yet — connect one first, then come back and pick it here.
              </p>
              <a href="/pages/connect" className="action action-primary inline-flex">Connect a Page</a>
            </div>
          ) : null}
        </section>
      ) : null}

      {step === 3 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">Preferred templates</h2>
          <p className="text-sm text-muted">The AI picks the first preferred template that fits the channel form. Leave all unchecked for the defaults.</p>
          <TemplatePicker
            families={templateFamilies}
            catalogError={catalogError}
            selected={selectedTemplates}
            onChange={setSelectedTemplates}
          />
        </section>
      ) : null}

      {step === 4 ? (
        <section className="panel space-y-4">
          <h2 className="font-semibold">Review &amp; create</h2>
          <p className="text-sm text-muted">Check everything below. Go back to any step to change it — nothing is lost.</p>
          <dl className="grid gap-x-8 gap-y-3 text-sm lg:grid-cols-2">
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Name</dt>
              <dd>{name.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Handle</dt>
              <dd>{username.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Adjectives</dt>
              <dd>{adjectives.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Description</dt>
              <dd>{description.trim() || "—"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Posts per day</dt>
              <dd>{frequency}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Instagram</dt>
              <dd>{instagramCrosspost ? "Cross-post on" : "Cross-post off"}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Niche</dt>
              <dd>{nicheSummary}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Pages</dt>
              <dd>{pageSummary}</dd>
            </div>
            <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
              <dt className="w-32 shrink-0 text-muted">Templates</dt>
              <dd>{templateSummary}</dd>
            </div>
          </dl>
        </section>
      ) : null}

      {step === 2 && !selectedPages.length ? (
        <p className="text-sm text-muted">
          {pages.length
            ? "Select at least one page above to continue."
            : "Connect a Page above to continue — there is nothing to select yet."}
        </p>
      ) : null}
      <WizardNav
        onBack={back}
        onNext={step === STEPS.length - 1 ? () => void save() : next}
        nextLabel={step === STEPS.length - 1 ? "Create influencer" : "Next"}
        nextDisabled={step === 2 && !selectedPages.length}
        backHidden={step === 0}
        busy={busy}
      />
    </form>
  );
}
