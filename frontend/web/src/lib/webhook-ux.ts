/**
 * Wave 71: webhook labels/health + copyText extracted from
 * account-ux.ts. WebhooksPanel imported three helpers from there,
 * which dragged the whole account module (settings index included)
 * into the /notifications sync chunk. account-ux re-exports these
 * so existing importers are unchanged.
 */

export const WEBHOOK_EVENT_LABELS: Record<string, string> = {
  "post.published": "Post published",
  "post.failed": "Post failed",
  "approval.needed": "Approval needed",
  quota: "Daily limit warning / reached",
};

export function webhookEventLabel(eventType: string): string {
  return WEBHOOK_EVENT_LABELS[eventType] ?? eventType;
}

export type DeliveryLike = {
  endpoint_id: number; status: string; attempts: number;
  last_status_code: number | null; last_error: string | null;
  created_at: string | null; delivered_at: string | null;
};

/** One-line health for a webhook from its most recent delivery. */
export function webhookHealth(
  hook: { id: number; enabled: boolean },
  deliveries: DeliveryLike[],
): { tone: "ok" | "warn" | "bad" | "muted"; label: string } {
  if (!hook.enabled) return { tone: "muted", label: "Disabled — nothing is sent" };
  const mine = deliveries.filter((d) => d.endpoint_id === hook.id);
  if (!mine.length) return { tone: "muted", label: "No deliveries yet — send a test" };
  const last = mine[0];
  const failed = mine.filter((d) => d.status === "failed").length;
  if (last.status === "delivered")
    return { tone: "ok", label: `Last delivery succeeded${failed ? ` (${failed} earlier failure${failed === 1 ? "" : "s"})` : ""}` };
  if (last.status === "failed")
    return {
      tone: "bad",
      label: `Last delivery failed after ${last.attempts} attempt${last.attempts === 1 ? "" : "s"}${last.last_status_code ? ` (HTTP ${last.last_status_code})` : ""}${last.last_error ? ` — ${last.last_error}` : ""}. Check the receiver, then send a test.`,
    };
  return { tone: "warn", label: `Delivery ${last.status} (${last.attempts} attempt${last.attempts === 1 ? "" : "s"} so far)` };
}

/** Copy with a fallback for non-secure contexts; resolves to success. */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch {
      return false;
    }
  }
}

