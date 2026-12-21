/**
 * Wave 30: saved-reply starter templates for engagement drafts.
 *
 * Deliberately placeholder-free: a template inserted into a draft is
 * ready to post as-is (no "[name]" ever reaches Facebook), and each
 * one asks a real question instead of reading as copy-paste spam.
 * EN/ES/HT to match the audience languages used across the panel.
 */
export type ReplyTemplate = { id: string; label: string; text: string };

export const REPLY_TEMPLATES: ReplyTemplate[] = [
  {
    id: "thanks-question",
    label: "Thank + ask",
    text: "Thank you for sharing this — what part helped you the most?",
  },
  {
    id: "agree-add",
    label: "Agree + add value",
    text: "This is such a good point. The step most people skip is starting small and staying consistent — how did you get started?",
  },
  {
    id: "new-here",
    label: "New here",
    text: "Just found your page and this was exactly what I needed today. Do you post about this every week?",
  },
  {
    id: "es-gracias",
    label: "ES · Gracias + pregunta",
    text: "¡Gracias por compartir esto! ¿Qué parte te ayudó más?",
  },
  {
    id: "ht-mesi",
    label: "HT · Mèsi + kesyon",
    text: "Mèsi anpil pou pataj sa a! Ki pati ki te ede w plis?",
  },
  {
    id: "price-ask",
    label: "Ask price / details",
    text: "Love this! Could you share the price and how to order?",
  },
];
