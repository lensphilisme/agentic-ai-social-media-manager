"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiPostJson } from "@/lib/api";
import { HelpTip } from "./HelpTip";
import { openHelp } from "@/lib/help-open";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

/**
 * Wave 13B one-click clone: copies the full configuration (pages,
 * templates, voice/persona, schedule, guardrails, topic sources,
 * keywords) into a new paused copy and opens it. Replaces re-walking
 * the whole creation wizard to make a variant.
 */
export function CloneButton({
  kind,
  id,
  name,
}: {
  kind: "agents" | "influencers";
  id: number;
  name: string;
}) {
  const [locale] = useLocale();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function clone() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const created = await apiPostJson<{ id: number; name: string }>(
        `/${kind}/${id}/clone`,
        {},
      );
      router.push(`/${kind}/${created.id}`);
      router.refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : kind === "agents" ? td(locale, "couldNotCloneAgent", "Could not clone that agent.") : td(locale, "couldNotCloneInfluencer", "Could not clone that influencer."));
      setBusy(false);
    }
  }

  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <button
        type="button"
        className="action"
        disabled={busy}
        aria-label={td(locale, "cloneAria", "Clone {name} (full copy, starts paused)", { name })}
        title={td(locale, "cloneTitle", "Full copy of every setting — starts paused, nothing posts twice")}
        onClick={() => void clone()}
      >
        {busy ? td(locale, "cloning", "Cloning…") : td(locale, "cloneWord", "Clone")}
      </button>
      <HelpTip
        label={kind === "agents" ? td(locale, "cloneThisAgent", "Clone this agent") : td(locale, "cloneThisInfluencer", "Clone this influencer")}
        text={td(locale, "cloneHelp", "Full copy of every setting (Pages, voice, templates, schedule). The copy starts paused, so nothing posts twice. Posts and history are not copied.")}
        topic="clone-agent"
      />
      {error ? (
        <span role="alert" className="text-sm text-danger">
          {error}{" "}
          <span className="text-muted">{td(locale, "cloneUnchanged", "Nothing was changed — check your connection and try Clone again.")}</span>{" "}
          <button type="button" className="min-h-11 font-medium underline underline-offset-2" onClick={() => openHelp("clone-agent")}>
            {td(locale, "getHelp", "Get help")}
          </button>
        </span>
      ) : null}
    </span>
  );
}
