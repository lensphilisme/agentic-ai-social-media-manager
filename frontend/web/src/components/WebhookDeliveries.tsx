"use client";

/**
 * Wave 71: the delivery log is extracted from WebhooksPanel and
 * lazy-loaded — it sits at the bottom of the notifications page,
 * below the inbox and the webhook list, so its JSX no longer rides
 * in the /notifications sync chunk. Props are the exact state and
 * handlers the inline section used; behaviour unchanged.
 */
import { ErrorRetry } from "@/components/Skeleton";
import { webhookEventLabel } from "@/lib/webhook-ux";
import {
  canRetryDelivery, deliveryNextStep, deliveryStatusLabel, showingLabel,
} from "@/lib/ops-ux";

export type WebhookDelivery = {
  id: number; endpoint_id: number; event_type: string; status: string;
  attempts: number; last_status_code: number | null; last_error: string | null;
  created_at: string | null; delivered_at: string | null;
  event_id?: string; next_attempt_at?: string | null;
};

const input = "mt-1 min-h-11 w-full rounded-lg border border-stroke-2 bg-inset-2 px-3";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 disabled:opacity-50";

export function WebhookDeliveries({
  deliveries,
  hookUrlById,
  deliveryError,
  onReload,
  deliveryQuery,
  onDeliveryQuery,
  deliveryStatus,
  onDeliveryStatus,
  deliveryCounts,
  deliveryTotal,
  debouncedDeliveryQuery,
  busy,
  retryingId,
  onRetryDelivery,
  onLoadMore,
}: {
  deliveries: WebhookDelivery[];
  hookUrlById: Record<number, string>;
  deliveryError: string;
  onReload: () => void;
  deliveryQuery: string;
  onDeliveryQuery: (value: string) => void;
  deliveryStatus: string;
  onDeliveryStatus: (value: string) => void;
  deliveryCounts: Record<string, number>;
  deliveryTotal: number | null;
  debouncedDeliveryQuery: string;
  busy: boolean;
  retryingId: number | null;
  onRetryDelivery: (delivery: WebhookDelivery) => void;
  onLoadMore: () => void;
}) {
  return (
    <div className="space-y-3">
      <h3 className="font-semibold">Delivery log</h3>
      {deliveryError ? (
        <ErrorRetry message={deliveryError} retryLabel="Reload delivery log"
          onRetry={onReload} />
      ) : null}
      <label className="block text-sm">Search deliveries
        <input type="search" className={input} value={deliveryQuery}
          onChange={(e) => onDeliveryQuery(e.target.value)}
          placeholder="Event, event id, or error…" />
      </label>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Delivery status filter">
        {([["", "All"], ["failed", "Failed"], ["pending", "Waiting to retry"],
           ["delivered", "Delivered"]] as [string, string][]).map(([value, label]) => (
          <button key={value || "all"} type="button" aria-pressed={deliveryStatus === value}
            className={secondary + (deliveryStatus === value ? " font-semibold" : "")}
            onClick={() => onDeliveryStatus(value)}>
            {label}{value && deliveryCounts[value] ? ` (${deliveryCounts[value]})` : ""}
          </button>
        ))}
      </div>
      {deliveries.length ? (
        <>
          <p className="text-xs text-muted" role="status">
            {showingLabel(deliveries.length, deliveryTotal, "delivery")}
          </p>
          <ul className="divide-y divide-stroke text-sm">
            {deliveries.map((d) => {
              const hookUrl = hookUrlById[d.endpoint_id];
              return (
                <li key={d.id} className="space-y-1 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="min-w-0 break-words">
                      {webhookEventLabel(d.event_type)} →{" "}
                      {hookUrl ? <span className="break-all">{hookUrl}</span> : `webhook #${d.endpoint_id}`}
                    </span>
                    <span className={d.status === "failed" ? "text-danger"
                      : d.status === "delivered" ? "text-success" : "text-muted"}>
                      {deliveryStatusLabel(d.status)} · {d.attempts} attempt(s)
                      {d.last_status_code ? ` · HTTP ${d.last_status_code}` : ""}
                    </span>
                  </div>
                  {d.last_error ? (
                    <p className="break-words text-muted">{d.last_error}</p>
                  ) : null}
                  <p className="text-xs text-muted">
                    {d.event_id ? `Event ${d.event_id} · ` : ""}
                    {deliveryNextStep(d)}
                    {d.status === "pending" && d.next_attempt_at
                      ? ` Next automatic attempt ${new Date(d.next_attempt_at).toLocaleString()}.`
                      : ""}
                  </p>
                  {canRetryDelivery(d.status) ? (
                    <button type="button" className={secondary}
                      disabled={busy || retryingId !== null}
                      aria-label={`Retry delivery of ${webhookEventLabel(d.event_type)} now`}
                      onClick={() => onRetryDelivery(d)}>
                      {retryingId === d.id ? "Retrying…" : "Retry now"}
                    </button>
                  ) : null}
                </li>
              );
            })}
          </ul>
          {deliveryTotal !== null && deliveries.length < deliveryTotal ? (
            <button type="button" className={secondary} disabled={busy}
              onClick={onLoadMore}>
              Load more deliveries ({deliveries.length} of {deliveryTotal})
            </button>
          ) : null}
        </>
      ) : (
        <p className="text-sm text-muted">
          {deliveryStatus || debouncedDeliveryQuery
            ? "No deliveries match that search and filter."
            : "No deliveries yet. Send a test above, or wait for the next post event."}
        </p>
      )}
    </div>
  );
}
