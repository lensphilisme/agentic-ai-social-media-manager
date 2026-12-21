/**
 * Wave 41 pure PWA decisions: install state, platform instructions,
 * banner snoozing, update flow, and storage formatting. Kept free of
 * DOM access so the rules are node-testable; PwaManager feeds it the
 * browser facts.
 */

export type InstallPlatform = "ios" | "android" | "desktop" | "unknown";

export type InstallState =
  | "installed"
  | "prompt-available"
  | "manual-ios"
  | "manual-other"
  | "unsupported";

export const INSTALL_SNOOZE_KEY = "pwa-install-dismissed-at";
export const INSTALL_SNOOZE_MS = 14 * 24 * 60 * 60 * 1000;
export const UPDATE_DISMISS_KEY = "pwa-update-dismissed-version";

/** iPadOS reports a Mac UA; touch points are the tell. */
export function detectInstallPlatform(
  userAgent: string,
  maxTouchPoints: number,
): InstallPlatform {
  const ua = userAgent.toLowerCase();
  if (/iphone|ipad|ipod/.test(ua)) return "ios";
  if (ua.includes("macintosh") && maxTouchPoints > 1) return "ios";
  if (ua.includes("android")) return "android";
  if (/windows|macintosh|linux|cros/.test(ua)) return "desktop";
  return "unknown";
}

export function installState(input: {
  standalone: boolean;
  iosStandalone: boolean;
  hasPrompt: boolean;
  platform: InstallPlatform;
  serviceWorkerSupported: boolean;
}): InstallState {
  if (input.standalone || input.iosStandalone) return "installed";
  if (input.hasPrompt) return "prompt-available";
  if (input.platform === "ios") return "manual-ios";
  if (!input.serviceWorkerSupported) return "unsupported";
  return "manual-other";
}

/** Plain-language route for browsers that never fire the prompt. */
export function manualInstallSteps(platform: InstallPlatform): string {
  switch (platform) {
    case "ios":
      return "In Safari, tap Share, then “Add to Home Screen”, then Add.";
    case "android":
      return "Open the browser menu (⋮), then “Install app” or “Add to Home screen”.";
    case "desktop":
      return "Use the install icon in the address bar, or the browser menu → “Install Agentic Panel”.";
    default:
      return "Use your browser menu → “Install app” / “Add to Home screen”.";
  }
}

/**
 * The install banner is an offer, not a nag: only when install is
 * actually possible (real prompt, or iOS manual route), never when
 * already installed, and not again for 14 days after a dismissal.
 * A corrupt/future dismissal stamp never suppresses forever.
 */
export function shouldShowInstallBanner(input: {
  state: InstallState;
  dismissedAt: number | null;
  now: number;
}): boolean {
  if (input.state !== "prompt-available" && input.state !== "manual-ios") {
    return false;
  }
  if (input.dismissedAt === null || !Number.isFinite(input.dismissedAt)) {
    return true;
  }
  const age = input.now - input.dismissedAt;
  if (age < 0) return true;
  return age >= INSTALL_SNOOZE_MS;
}

export function parseDismissedAt(raw: string | null): number | null {
  if (!raw) return null;
  const value = Number(raw);
  return Number.isFinite(value) && value > 0 ? value : null;
}

/** Update banner: show for a waiting worker unless dismissed for that version. */
export function shouldShowUpdateBanner(input: {
  waitingVersion: string | null;
  dismissedVersion: string | null;
}): boolean {
  return Boolean(
    input.waitingVersion &&
      input.waitingVersion !== input.dismissedVersion,
  );
}

/** Throttle registration.update() checks on focus/visibility returns. */
export const UPDATE_CHECK_MIN_INTERVAL_MS = 60 * 60 * 1000;

export function shouldCheckForUpdate(
  lastCheckedAt: number | null,
  now: number,
): boolean {
  if (lastCheckedAt === null) return true;
  return now - lastCheckedAt >= UPDATE_CHECK_MIN_INTERVAL_MS;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) {
    return "unknown";
  }
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  const units = ["kB", "MB", "GB"];
  let value = bytes / 1024;
  let unit = units[0];
  for (let i = 1; i < units.length && value >= 1024; i += 1) {
    value /= 1024;
    unit = units[i];
  }
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${unit}`;
}

/** Honest one-liner for the Account install card. */
export function storageLine(input: {
  usage: number | null;
  quota: number | null;
  shellCached: boolean;
}): string {
  if (!input.shellCached) {
    return "Offline shell is not stored yet — it is saved after the panel loads once online.";
  }
  if (input.usage === null) {
    return "Offline shell is stored on this device (public files only, no account data).";
  }
  const quota =
    input.quota && input.quota > 0
      ? ` of ${formatBytes(input.quota)} available to this site`
      : "";
  return `This site stores ${formatBytes(input.usage)} on this device${quota} — public shell files only, no account data.`;
}
