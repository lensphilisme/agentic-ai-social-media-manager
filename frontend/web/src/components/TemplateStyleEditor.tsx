"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiDeleteJson, apiGetJson, apiPostJson } from "@/lib/api";
import { SearchableSelect } from "@/components/FormKit";
import { ToastStack, useToasts } from "@/components/FormKitToast";

export type EditorTemplate = {
  id: string;
  name: string;
  form: string;
  palette?: { background?: string; text?: string; accent?: string };
  preview_text?: string;
};

type UserStyle = {
  id: number;
  picker_id: string;
  name: string;
  base_template_id: string;
  base_name: string;
  style: {
    background?: string; text_color?: string; accent?: string;
    watermark_text?: string; watermark_enabled?: boolean;
    watermark_position?: string; preview_text?: string;
  };
  preview_path: string;
};

const POSITIONS = ["bottom-right", "bottom-left", "bottom-center", "top-right", "top-left"];

/**
 * Wave 4 template editor: preview any quote/story/carousel template with
 * your own text and colours, duplicate a built-in look, and save it as a
 * named user style (it then appears as "My styles" in the template picker).
 * Video/motion/legacy templates don't accept per-style colours in the
 * registry, so they are not offered here.
 */
export function TemplateStyleEditor({ templates }: { templates: EditorTemplate[] }) {
  const first = templates[0];
  const [baseId, setBaseId] = useState(first?.id || "");
  const [text, setText] = useState(first?.preview_text || "Your words here.");
  const [background, setBackground] = useState(first?.palette?.background || "#0B0F0E");
  const [textColor, setTextColor] = useState(first?.palette?.text || "#F7F4EC");
  const [accent, setAccent] = useState(first?.palette?.accent || "#00D09E");
  const [watermark, setWatermark] = useState("");
  const [watermarkOn, setWatermarkOn] = useState(true);
  const [position, setPosition] = useState("bottom-right");
  const [name, setName] = useState("");
  const [styles, setStyles] = useState<UserStyle[]>([]);
  const [thumbs, setThumbs] = useState<Record<number, string>>({});
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();
  const urls = useRef<string[]>([]);

  const base = templates.find((t) => t.id === baseId);

  const loadStyles = useCallback(async () => {
    try {
      const data = await apiGetJson<{ styles: UserStyle[] }>("/templates/styles");
      setStyles(data.styles || []);
      for (const style of data.styles || []) {
        fetch(`/api/backend${style.preview_path}`, { credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(60000) })
          .then((res) => (res.ok ? res.blob() : Promise.reject(new Error(String(res.status)))))
          .then((blob) => {
            const url = URL.createObjectURL(blob);
            urls.current.push(url);
            setThumbs((prev) => ({ ...prev, [style.id]: url }));
          })
          .catch(() => {});
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your styles.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadStyles(), 0);
    const owned = urls.current;
    return () => { window.clearTimeout(timer); owned.forEach((u) => URL.revokeObjectURL(u)); };
  }, [loadStyles]);

  function selectBase(id: string) {
    const next = templates.find((t) => t.id === id);
    setBaseId(id);
    if (next) {
      setBackground(next.palette?.background || "#0B0F0E");
      setTextColor(next.palette?.text || "#F7F4EC");
      setAccent(next.palette?.accent || "#00D09E");
    }
  }

  // Live preview with the user's own text/colours (debounced).
  useEffect(() => {
    if (!baseId) return;
    const params = new URLSearchParams({
      text: text || "Your words here.", background, text_color: textColor, accent,
      watermark_enabled: String(watermarkOn), watermark_position: position,
    });
    if (watermark.trim()) params.set("watermark", watermark.trim());
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      fetch(`/api/backend/templates/${baseId}/preview?${params}`, {
        credentials: "same-origin", cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(60000)]),
      })
        .then((res) => (res.ok ? res.blob() : Promise.reject(new Error(String(res.status)))))
        .then((blob) => {
          const url = URL.createObjectURL(blob);
          urls.current.push(url);
          setPreview(url);
        })
        .catch(() => { if (!controller.signal.aborted) setPreview(null); });
    }, 350);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [baseId, text, background, textColor, accent, watermark, watermarkOn, position]);

  const stylePayload = () => ({
    background, text_color: textColor, accent,
    watermark_text: watermark.trim() || undefined,
    watermark_enabled: watermarkOn, watermark_position: position,
    preview_text: text.trim() || undefined,
  });

  async function run(label: string, action: () => Promise<string>) {
    setBusy(label); setError(""); setNotice("");
    try {
      setNotice(await action());
      await loadStyles();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work. Try again.");
    } finally {
      setBusy("");
    }
  }

  const save = () => run("save", async () => {
    const data = await apiPostJson<{ style: UserStyle }>("/templates/styles", {
      name: name.trim() || `${base?.name || "Template"} style`,
      base_template_id: baseId, style: stylePayload(),
    });
    return `Saved “${data.style.name}”. It now appears under My styles in the template picker.`;
  });

  const duplicateBase = () => run("duplicate", async () => {
    const data = await apiPostJson<{ style: UserStyle }>("/templates/styles/duplicate", {
      base_template_id: baseId,
    });
    return `Duplicated as “${data.style.name}” — edit it below or pick it in the picker.`;
  });

  const duplicateOwn = (style: UserStyle) => run(`dup-${style.id}`, async () => {
    const data = await apiPostJson<{ style: UserStyle }>("/templates/styles/duplicate", {
      style_id: style.id,
    });
    return `Duplicated as “${data.style.name}”.`;
  });

  const remove = (style: UserStyle) => {
    // Wave 17: optimistic remove + toast Undo; DELETE commits on expiry.
    const index = styles.findIndex((row) => row.id === style.id);
    const restore = () => setStyles((cur) => {
      if (cur.some((row) => row.id === style.id)) return cur;
      const next = [...cur];
      next.splice(Math.min(index, next.length), 0, style);
      return next;
    });
    setStyles((cur) => cur.filter((row) => row.id !== style.id));
    undoable(
      `Deleted “${style.name}”. Agents already using it fall back to ${style.base_name}.`,
      () => {
        void apiDeleteJson(`/templates/styles/${style.id}`)
          .then(() => setStyles((cur) => cur.filter((row) => row.id !== style.id)))
          .catch((e) => {
            restore();
            setError(e instanceof Error ? e.message : "Could not delete that style.");
          });
      },
      restore,
    );
  };

  function apply(style: UserStyle) {
    setBaseId(style.base_template_id);
    setBackground(style.style.background || "#0B0F0E");
    setTextColor(style.style.text_color || "#F7F4EC");
    setAccent(style.style.accent || "#00D09E");
    setWatermark(style.style.watermark_text || "");
    setWatermarkOn(style.style.watermark_enabled !== false);
    setPosition(style.style.watermark_position || "bottom-right");
    if (style.style.preview_text) setText(style.style.preview_text);
    setName(style.name);
    setNotice(`Loaded “${style.name}” into the editor. Save under a new name to keep both.`);
  }

  const colorField = (label: string, value: string, set: (v: string) => void) => (
    <label className="min-w-0 flex-1 text-xs text-muted">
      {label}
      <span className="mt-1 flex items-center gap-2">
        <input type="color" aria-label={`${label} colour`} value={value || "#000000"}
          onChange={(e) => set(e.target.value.toUpperCase())}
          className="h-11 w-12 shrink-0 rounded-lg border border-stroke bg-surface" />
        <input value={value} onChange={(e) => set(e.target.value.toUpperCase())}
          className="field min-h-11 min-w-0" maxLength={7} aria-label={`${label} hex`} />
      </span>
    </label>
  );

  return (
    <section className="space-y-4" aria-label="Template style editor">
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
      <h2 className="text-lg font-semibold">Style editor — your text, your colours, your saved styles</h2>
      <p className="text-sm text-muted">
        Preview with your own words, duplicate a built-in look, then save it as your
        style. Saved styles show up as “My styles” wherever templates are picked.
        Only quote, story and carousel templates take custom colours.
      </p>
      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="panel text-sm text-success">{notice}</p> : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="panel space-y-3">
          <SearchableSelect label="Template" value={baseId}
            options={templates.map((t) => ({ value: t.id, label: `${t.name} (${t.form.replace("_", " ")})` }))}
            onChange={selectBase} />
          <label className="block text-xs text-muted">
            Your preview text
            <textarea className="field mt-1 min-h-11" rows={3} maxLength={500}
              value={text} onChange={(e) => setText(e.target.value)}
              placeholder="Type the words you want to see on the card…" />
          </label>
          <div className="flex flex-col gap-3 sm:flex-row">
            {colorField("Background", background, setBackground)}
            {colorField("Text", textColor, setTextColor)}
            {colorField("Accent", accent, setAccent)}
          </div>
          <div className="flex flex-col gap-3 sm:flex-row">
            <label className="min-w-0 flex-1 text-xs text-muted">
              Watermark handle
              <input className="field mt-1 min-h-11" value={watermark} maxLength={80}
                onChange={(e) => setWatermark(e.target.value)} placeholder="@yourhandle" />
            </label>
            <label className="min-w-0 flex-1 text-xs text-muted">
              Watermark position
              <select className="field mt-1 min-h-11" value={position}
                onChange={(e) => setPosition(e.target.value)}>
                {POSITIONS.map((p) => <option key={p} value={p}>{p.replace("-", " ")}</option>)}
              </select>
            </label>
            <label className="flex min-h-11 items-center gap-2 self-end text-sm text-foreground">
              <input type="checkbox" className="h-5 w-5" checked={watermarkOn}
                onChange={(e) => setWatermarkOn(e.target.checked)} />
              Watermark on
            </label>
          </div>
          <label className="block text-xs text-muted">
            Style name
            <input className="field mt-1 min-h-11" value={name} maxLength={80}
              onChange={(e) => setName(e.target.value)}
              placeholder={base ? `${base.name} style` : "My style"} />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="action action-primary min-h-11"
              disabled={Boolean(busy) || !baseId} onClick={() => void save()}>
              {busy === "save" ? "Saving…" : "Save as my style"}
            </button>
            <button type="button" className="action min-h-11"
              disabled={Boolean(busy) || !baseId} onClick={() => void duplicateBase()}>
              {busy === "duplicate" ? "Duplicating…" : "Duplicate this template's style"}
            </button>
          </div>
        </div>

        <div className="panel space-y-3">
          <h3 className="font-semibold">Preview{base ? ` — ${base.name}` : ""}</h3>
          {preview ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img loading="lazy" decoding="async" src={preview} alt="Preview with your text and colours"
              className="mx-auto max-h-[32rem] w-auto max-w-full rounded-xl border border-stroke object-contain" />
          ) : (
            <div className="rounded-xl border border-stroke bg-inset p-6 text-sm text-muted">
              Rendering your preview…
            </div>
          )}
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="font-semibold">My styles ({styles.length})</h3>
        {styles.length === 0 ? (
          <p className="panel text-sm text-muted">
            No saved styles yet. Tweak the colours above and save your first one.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {styles.map((style) => (
              <article key={style.id} className="panel space-y-2">
                {thumbs[style.id] ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img loading="lazy" decoding="async" src={thumbs[style.id]} alt={`${style.name} preview`}
                    className="w-full rounded-xl border border-stroke object-cover" />
                ) : (
                  <div className="rounded-xl border border-stroke bg-inset p-6 text-sm text-muted">
                    Loading preview…
                  </div>
                )}
                <h4 className="break-words font-semibold">{style.name}</h4>
                <p className="text-xs text-muted">Based on {style.base_name}</p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="action min-h-11" onClick={() => apply(style)}>
                    Edit in editor
                  </button>
                  <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                    onClick={() => void duplicateOwn(style)}>
                    Duplicate
                  </button>
                  <button type="button" className="action min-h-11" disabled={Boolean(busy)}
                    onClick={() => remove(style)}>
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
