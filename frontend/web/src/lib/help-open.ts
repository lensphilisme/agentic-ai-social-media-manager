/**
 * Wave 62: the "open the Help Center" signal, split out of
 * lib/help-content.ts (same pattern as lib/shortcuts.ts, Wave 56).
 * HelpTip / CloneButton / OnboardingChecklist only need to fire this
 * event, but importing it from help-content dragged all ~21kB of
 * HELP_TOPICS into every route's synchronous JS via EmptyState ->
 * HelpTip, pushing activity/comments/studio over the sync budget
 * even after the ES/HT dictionaries went lazy. The topics now ship
 * only in the lazy HelpCenter chunk; this module is a few hundred
 * bytes. lib/help-content.ts re-exports these for existing callers.
 */
const PENDING_KEY = "agentic:help-topic";

/** Open the Help Center, optionally on one topic. The dialog mounts
 *  lazily (idle chrome), so a pending topic is stashed for it to pick
 *  up if the event arrives before it exists. */
export function openHelp(topicId?: string): void {
  if (typeof window === "undefined") return;
  try {
    if (topicId) window.sessionStorage.setItem(PENDING_KEY, topicId);
  } catch { /* private mode: event below still works once mounted */ }
  window.dispatchEvent(new CustomEvent("agentic:open-help", { detail: { topic: topicId } }));
}

export function takePendingHelpTopic(): string | undefined {
  try {
    const value = window.sessionStorage.getItem(PENDING_KEY) ?? undefined;
    window.sessionStorage.removeItem(PENDING_KEY);
    return value;
  } catch {
    return undefined;
  }
}
