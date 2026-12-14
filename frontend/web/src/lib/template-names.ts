/** "big-number" -> "Big Number"; leaves already-human names alone. */
export function humanTitle(name: string, key?: string): string {
  const raw = name && name !== key ? name : key || name;
  if (!/[-_]/.test(raw)) return raw;
  return raw
    .split(/[-_]+/)
    .filter(Boolean)
    .map((w) => (w.length <= 2 ? w.toUpperCase() : w[0]!.toUpperCase() + w.slice(1)))
    .join(" ");
}

/** Strip internal file references (`script_example.py`, paths) from copy. */
export function cleanDescription(text: string): string {
  return text
    .replace(/\s*Proven by[^.]*\./g, "")
    .replace(/`[^`]*`/g, "")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([.,])/g, "$1")
    .trim();
}
