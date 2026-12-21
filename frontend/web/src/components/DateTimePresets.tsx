"use client";

// Wave 96: DateTimePresets split out of FormKit.tsx (whole-module
// sync bytes, same reason as FormKitToast/FormKitConfirm): topics
// and agents/new import FormKit but never schedule with presets.
import { toDateTimeLocalValue } from "@/lib/form-utils";

export type DateTimePreset = { id: string; label: string; value: string };
/** Presets as datetime-local strings. With `zone`, the wall clock is the
 *  account/agent timezone the field is interpreted in (so "Tomorrow 9 AM"
 *  means 9 AM there, not in the browser's zone); without it, browser-local. */
export function dateTimePresets(now = new Date(), zone?: string): DateTimePreset[] {
  let wall = new Date(now);
  if (zone) {
    try {
      const parts: Record<string, string> = {};
      for (const part of new Intl.DateTimeFormat("en-CA", {
        timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hourCycle: "h23",
      }).formatToParts(now)) parts[part.type] = part.value;
      wall = new Date(Number(parts.year), Number(parts.month) - 1, Number(parts.day),
        Number(parts.hour), Number(parts.minute));
    } catch { /* unknown zone: fall back to browser-local */ }
  }
  const at = (offsetDays: number, hour: number) => {
    const d = new Date(wall);
    d.setDate(d.getDate() + offsetDays);
    d.setHours(hour, 0, 0, 0);
    return toDateTimeLocalValue(d);
  };
  const inHour = new Date(wall.getTime() + 60 * 60 * 1000);
  return [
    { id: "1h", label: "In 1 hour", value: toDateTimeLocalValue(inHour) },
    { id: "today-18", label: "Today 6 PM", value: at(0, 18) },
    { id: "tomorrow-9", label: "Tomorrow 9 AM", value: at(1, 9) },
    { id: "tomorrow-18", label: "Tomorrow 6 PM", value: at(1, 18) },
    { id: "week", label: "In 1 week, 9 AM", value: at(7, 9) },
  ].filter((p) => p.value > toDateTimeLocalValue(wall));
}

/* ---------------- date/time preset chips ---------------- */
const presetChip = (active: boolean) =>
  `min-h-11 rounded-full border px-3 py-1 text-xs ${active ? "border-stroke-2 bg-surface-2 font-semibold text-foreground" : "border-stroke bg-surface text-foreground/75 hover:bg-surface-2"}`;
export function DateTimePresets({ value, onPick, zone }: { value: string; onPick: (value: string) => void; zone?: string }) {
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Schedule shortcuts">
      {dateTimePresets(new Date(), zone).map((preset) => (
        <button key={preset.id} type="button" aria-pressed={preset.value === value}
          onClick={() => onPick(preset.value)}
          className={presetChip(preset.value === value)}>
          {preset.label}
        </button>
      ))}
    </div>
  );
}

