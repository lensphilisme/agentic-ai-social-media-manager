"use client";

import type { Dispatch, SetStateAction } from "react";

/**
 * Wave 113: wizard steps 5-6 (Safety & topics, Review) split out of
 * agents/new and lazy-loaded (ssr:false in page.tsx) — they are only
 * reached after four earlier steps (or Skip to review), so their JSX
 * no longer rides in the route's sync JS. All state stays in the
 * wizard page; these are the same JSX with plain props.
 */
export function NewAgentSafetyStep({ previewMode, setPreviewMode, captionAutoApply, setCaptionAutoApply, autolikeEnabled, setAutolikeEnabled, likeCommentsEnabled, setLikeCommentsEnabled, pinEnabled, setPinEnabled, maxRepliesPerHour, setMaxRepliesPerHour, maxLikesPerHour, setMaxLikesPerHour, pinMinLikeCount, setPinMinLikeCount, forbiddenWords, setForbiddenWords, allowDomains, setAllowDomains, seedTopicsText, setSeedTopicsText, rssUrl, setRssUrl }: {
  previewMode: boolean; setPreviewMode: Dispatch<SetStateAction<boolean>>;
  captionAutoApply: boolean; setCaptionAutoApply: Dispatch<SetStateAction<boolean>>;
  autolikeEnabled: boolean; setAutolikeEnabled: Dispatch<SetStateAction<boolean>>;
  likeCommentsEnabled: boolean; setLikeCommentsEnabled: Dispatch<SetStateAction<boolean>>;
  pinEnabled: boolean; setPinEnabled: Dispatch<SetStateAction<boolean>>;
  maxRepliesPerHour: number; setMaxRepliesPerHour: Dispatch<SetStateAction<number>>;
  maxLikesPerHour: number; setMaxLikesPerHour: Dispatch<SetStateAction<number>>;
  pinMinLikeCount: number; setPinMinLikeCount: Dispatch<SetStateAction<number>>;
  forbiddenWords: string; setForbiddenWords: Dispatch<SetStateAction<string>>;
  allowDomains: string; setAllowDomains: Dispatch<SetStateAction<string>>;
  seedTopicsText: string; setSeedTopicsText: Dispatch<SetStateAction<string>>;
  rssUrl: string; setRssUrl: Dispatch<SetStateAction<string>>;
}) {
  return (
    <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
      <div className="text-sm text-muted">Safety &amp; topics</div>
      <div className="rounded-xl border border-stroke bg-surface p-3">
        <div className="text-xs text-muted">Safety + Approval</div>
        <label className="mt-3 flex items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={previewMode}
            onChange={(e) => setPreviewMode(e.target.checked)}
          />
          Preview mode (requires approval before posting)
        </label>
        <label className="mt-3 flex items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={captionAutoApply}
            onChange={(e) => setCaptionAutoApply(e.target.checked)}
          />
          Caption A/B auto-apply: let the winning opening line replace captions automatically
          (opt-in, off by default; every decision is audited)
        </label>
        <label className="mt-3 block text-xs text-muted">
          Max replies per hour
          <input
            type="number"
            value={maxRepliesPerHour}
            onChange={(e) => setMaxRepliesPerHour(Number(e.target.value))}
            className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
          />
        </label>
        <label className="mt-3 block text-xs text-muted">
          Forbidden words (comma-separated)
          <input
            value={forbiddenWords}
            onChange={(e) => setForbiddenWords(e.target.value)}
            placeholder="e.g. guaranteed, get-rich-quick"
            className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
          />
        </label>
        <label className="mt-3 block text-xs text-muted">
          Allowed link domains (comma-separated, optional)
          <input
            value={allowDomains}
            onChange={(e) => setAllowDomains(e.target.value)}
            placeholder="example.com, mysite.com"
            className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
          />
        </label>
      </div>

      <div className="rounded-xl border border-stroke bg-surface p-3">
        <div className="text-xs text-muted">Engagement Settings</div>
        <label className="mt-3 flex items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={autolikeEnabled}
            onChange={(e) => setAutolikeEnabled(e.target.checked)}
          />
          Autolike posts
        </label>
        <label className="mt-2 flex items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={likeCommentsEnabled}
            onChange={(e) => setLikeCommentsEnabled(e.target.checked)}
          />
          Like comments
        </label>
        <label className="mt-3 block text-xs text-muted">
          Max likes per hour
          <input
            type="number"
            value={maxLikesPerHour}
            onChange={(e) => setMaxLikesPerHour(Number(e.target.value))}
            className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
          />
        </label>
        <label className="mt-3 flex items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={pinEnabled}
            onChange={(e) => setPinEnabled(e.target.checked)}
          />
          Auto-pin top comment (internal)
        </label>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <label className="text-xs text-muted">
            Pin min likes
            <input
              type="number"
              value={pinMinLikeCount}
              onChange={(e) => setPinMinLikeCount(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-sm text-foreground outline-none"
            />
          </label>
        </div>
      </div>

      <div className="rounded-xl border border-stroke bg-surface p-3">
        <div className="text-xs text-muted">Topic Sources</div>
        <label className="mt-3 block text-xs text-muted">
          Seed topics (one per line)
          <textarea
            value={seedTopicsText}
            onChange={(e) => setSeedTopicsText(e.target.value)}
            rows={4}
            placeholder="Write 5-20 topics your audience cares about..."
            className="mt-1 w-full resize-none rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
          />
        </label>
        <label className="mt-3 block text-xs text-muted">
          RSS feed URL (optional)
          <input
            value={rssUrl}
            onChange={(e) => setRssUrl(e.target.value)}
            placeholder="https://example.com/rss"
            className="mt-1 w-full rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-sm text-foreground outline-none"
          />
        </label>
        <div className="mt-2 text-xs text-muted">
          You can add/edit sources later in the Topics page.
        </div>
      </div>
    </div>
  );
}

export function NewAgentReviewStep({ name, selectedPagesSummary, personality, tone,
  postingFrequency, mixSummary, preferredTemplateCount, scheduleSummary,
  engagementStyle, autoReplyEnabled, previewMode, storyEnabled,
  storyShareAllPosts, permanentHashtags, hashtagsStrategy }: {
  name: string;
  selectedPagesSummary: string;
  personality: string;
  tone: string;
  postingFrequency: number;
  mixSummary: string;
  preferredTemplateCount: number;
  scheduleSummary: string;
  engagementStyle: string;
  autoReplyEnabled: boolean;
  previewMode: boolean;
  storyEnabled: boolean;
  storyShareAllPosts: boolean;
  permanentHashtags: string;
  hashtagsStrategy: string;
}) {
  return (
    <div className="space-y-3 rounded-2xl border border-stroke bg-surface p-5">
      <div className="text-sm text-muted">Review &amp; create</div>
      <p className="text-sm text-muted">Check the key choices below. Go back to any step to change them — nothing is lost.</p>
      <dl className="space-y-3 text-sm">
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Name</dt>
          <dd>{name.trim() || "—"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Pages</dt>
          <dd>{selectedPagesSummary || "No pages selected"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Personality</dt>
          <dd>{personality || "—"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Tone</dt>
          <dd>{tone || "—"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Posting frequency</dt>
          <dd>{postingFrequency} per day</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Content mix</dt>
          <dd>{mixSummary}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Templates</dt>
          <dd>{preferredTemplateCount ? `${preferredTemplateCount} selected` : "Defaults"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Schedule</dt>
          <dd>{scheduleSummary}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Engagement style</dt>
          <dd>{engagementStyle || "—"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Auto-reply</dt>
          <dd>{autoReplyEnabled ? "Allowed — enable auto-send rules in Comments" : "Off"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Approval</dt>
          <dd>{previewMode ? "Review before posting" : "Autonomous — posts without approval"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Stories</dt>
          <dd>{storyEnabled ? (storyShareAllPosts ? "Share every post" : "On") : "Off"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Permanent hashtags</dt>
          <dd>{permanentHashtags.trim() || "None"}</dd>
        </div>
        <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
          <dt className="w-36 shrink-0 text-muted">Hashtags strategy</dt>
          <dd>{hashtagsStrategy || "—"}</dd>
        </div>
      </dl>
    </div>
  );
}
