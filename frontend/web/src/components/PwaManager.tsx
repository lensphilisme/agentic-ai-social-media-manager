"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import {
  INSTALL_SNOOZE_KEY,
  UPDATE_DISMISS_KEY,
  detectInstallPlatform,
  installState,
  manualInstallSteps,
  parseDismissedAt,
  shouldCheckForUpdate,
  shouldShowInstallBanner,
  shouldShowUpdateBanner,
  storageLine,
  type InstallState,
} from "@/lib/pwa-ux";

type InstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

declare global {
  interface Window {
    __deferredInstallPrompt?: InstallPromptEvent | null;
  }
}

function browserInstallState(): InstallState {
  const nav = navigator as Navigator & { standalone?: boolean };
  return installState({
    standalone: window.matchMedia("(display-mode: standalone)").matches,
    iosStandalone: nav.standalone === true,
    hasPrompt: Boolean(window.__deferredInstallPrompt),
    platform: detectInstallPlatform(navigator.userAgent, navigator.maxTouchPoints),
    serviceWorkerSupported: "serviceWorker" in navigator,
  });
}

function subscribeInstallState(onChange: () => void) {
  window.addEventListener("pwa-install-available", onChange);
  window.addEventListener("pwa-installed", onChange);
  return () => {
    window.removeEventListener("pwa-install-available", onChange);
    window.removeEventListener("pwa-installed", onChange);
  };
}

function useInstallState(): InstallState {
  return useSyncExternalStore(
    subscribeInstallState,
    browserInstallState,
    () => "manual-other" as InstallState,
  );
}

const subscribeNever = () => () => {};
/** False during SSR/hydration, true after — without a setState effect. */
function useMounted(): boolean {
  return useSyncExternalStore(subscribeNever, () => true, () => false);
}

async function runInstallPrompt(): Promise<"accepted" | "dismissed" | "none"> {
  const prompt = window.__deferredInstallPrompt;
  if (!prompt) return "none";
  await prompt.prompt();
  const choice = await prompt.userChoice.catch(() => null);
  window.__deferredInstallPrompt = null;
  window.dispatchEvent(new Event("pwa-install-available"));
  return choice?.outcome ?? "dismissed";
}

function workerVersion(worker: ServiceWorker): Promise<string> {
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    const timer = window.setTimeout(() => resolve("new"), 800);
    channel.port1.onmessage = (event: MessageEvent) => {
      window.clearTimeout(timer);
      resolve(String(event.data?.version ?? "new"));
    };
    worker.postMessage({ type: "GET_VERSION" }, [channel.port2]);
  });
}

/**
 * PWA plumbing, mounted once in the panel (on idle via DeferredChrome):
 * registers the offline-shell service worker (public/sw.js — static
 * assets only, never the authenticated API), captures the install
 * prompt, and offers install / update as dismissible banners. An
 * update never reloads the tab on its own: the waiting worker only
 * activates after the user taps "Reload now", so a deploy cannot swap
 * code under a half-filled form.
 */
export function PwaManager() {
  const state = useInstallState();
  const mounted = useMounted();
  const [installDismissedAt, setInstallDismissedAt] = useState<number | null>(() => {
    try {
      return parseDismissedAt(localStorage.getItem(INSTALL_SNOOZE_KEY));
    } catch {
      return null;
    }
  });
  const [mountedAt] = useState(() => Date.now());
  const [installHidden, setInstallHidden] = useState(false);
  const [installNote, setInstallNote] = useState("");
  const [waiting, setWaiting] = useState<{ worker: ServiceWorker; version: string } | null>(null);
  const [updateDismissed, setUpdateDismissed] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem(UPDATE_DISMISS_KEY);
    } catch {
      return null;
    }
  });
  const reloadingRef = useRef(false);
  const acceptedUpdateRef = useRef(false);
  const lastCheckRef = useRef<number | null>(null);

  useEffect(() => {
    function onBeforeInstall(event: Event) {
      event.preventDefault();
      window.__deferredInstallPrompt = event as InstallPromptEvent;
      window.dispatchEvent(new Event("pwa-install-available"));
    }
    function onInstalled() {
      window.__deferredInstallPrompt = null;
      window.dispatchEvent(new Event("pwa-installed"));
    }
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    let registration: ServiceWorkerRegistration | null = null;
    let cancelled = false;

    const watchWorker = (worker: ServiceWorker | null) => {
      if (!worker) return;
      worker.addEventListener("statechange", () => {
        // Installed while an older worker controls the page = update.
        if (worker.state === "installed" && navigator.serviceWorker.controller) {
          void workerVersion(worker).then((version) => {
            if (!cancelled) setWaiting({ worker, version });
          });
        }
      });
    };

    navigator.serviceWorker
      .register("/sw.js", { scope: "/" })
      .then((reg) => {
        if (cancelled) return;
        registration = reg;
        if (reg.waiting && navigator.serviceWorker.controller) {
          void workerVersion(reg.waiting).then((version) => {
            if (!cancelled && reg.waiting) {
              setWaiting({ worker: reg.waiting, version });
            }
          });
        }
        reg.addEventListener("updatefound", () => watchWorker(reg.installing));
      })
      .catch(() => {
        /* Offline shell is a progressive enhancement; never block the app. */
      });

    const onControllerChange = () => {
      // Reload only for an update the user accepted, exactly once.
      if (!acceptedUpdateRef.current || reloadingRef.current) return;
      reloadingRef.current = true;
      window.location.reload();
    };
    navigator.serviceWorker.addEventListener("controllerchange", onControllerChange);

    const checkForUpdate = () => {
      if (!registration || document.hidden) return;
      const now = Date.now();
      if (!shouldCheckForUpdate(lastCheckRef.current, now)) return;
      lastCheckRef.current = now;
      void registration.update().catch(() => {});
    };
    window.addEventListener("focus", checkForUpdate);
    document.addEventListener("visibilitychange", checkForUpdate);
    return () => {
      cancelled = true;
      navigator.serviceWorker.removeEventListener("controllerchange", onControllerChange);
      window.removeEventListener("focus", checkForUpdate);
      document.removeEventListener("visibilitychange", checkForUpdate);
    };
  }, []);

  const dismissInstall = useCallback(() => {
    const now = Date.now();
    // Wave 100: hide in-session too — the snooze check compares
    // against mount time, so a fresh dismissal read as "future"
    // and the banner stayed up after Not now.
    setInstallHidden(true);
    setInstallDismissedAt(now);
    try {
      localStorage.setItem(INSTALL_SNOOZE_KEY, String(now));
    } catch {
      /* snooze is best-effort */
    }
  }, []);

  const showInstall = !installHidden && shouldShowInstallBanner({
    state,
    dismissedAt: installDismissedAt,
    now: mountedAt,
  });
  const showUpdate = shouldShowUpdateBanner({
    waitingVersion: waiting?.version ?? null,
    dismissedVersion: updateDismissed,
  });

  if (!mounted || (!showInstall && !showUpdate)) return null;

  const platform = detectInstallPlatform(
    typeof navigator === "undefined" ? "" : navigator.userAgent,
    typeof navigator === "undefined" ? 0 : navigator.maxTouchPoints,
  );

  // Wave 100: banners persist until dismissed — body passes clicks
  // through, only buttons take them. Portal to body: mounted in the
  // sticky header (DeferredChrome) whose mobile backdrop-blur is a
  // containing block for position:fixed, so on phones (the manual-iOS
  // install case) the banner rendered offscreen above the viewport.
  return createPortal(
    <div className="pointer-events-none fixed inset-x-4 bottom-[calc(var(--mobile-nav-h,0px)+env(safe-area-inset-bottom,0px)+0.75rem)] z-40 mx-auto flex max-w-md flex-col gap-2 md:bottom-6 [&_button]:pointer-events-auto">
      {showUpdate && waiting ? (
        <section
          aria-label="App update ready"
          className="rounded-xl border border-stroke-2 bg-popover px-4 py-3 shadow-lg"
        >
          <p className="text-sm font-medium" role="status">
            A new version of the panel is ready.
          </p>
          <p className="mt-1 text-xs text-muted">
            Reload when you are ready — nothing reloads on its own, so
            unsaved typing is safe until you choose.
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              className="action action-primary min-h-11"
              onClick={() => {
                acceptedUpdateRef.current = true;
                waiting.worker.postMessage({ type: "SKIP_WAITING" });
              }}
            >
              Reload now
            </button>
            <button
              type="button"
              className="action min-h-11"
              onClick={() => {
                setUpdateDismissed(waiting.version);
                try {
                  sessionStorage.setItem(UPDATE_DISMISS_KEY, waiting.version);
                } catch {
                  /* dismissal is best-effort */
                }
              }}
            >
              Later
            </button>
          </div>
        </section>
      ) : null}
      {showInstall ? (
        <section
          aria-label="Install this app"
          className="rounded-xl border border-stroke-2 bg-popover px-4 py-3 shadow-lg"
        >
          <p className="text-sm font-medium">Install Agentic Panel</p>
          <p className="mt-1 text-xs text-muted">
            {state === "manual-ios"
              ? manualInstallSteps(platform)
              : "Open it from your home screen like an app. Your data still loads live — nothing private is stored on the device."}
          </p>
          {installNote ? (
            <p className="mt-1 text-xs text-muted" role="status">{installNote}</p>
          ) : null}
          <div className="mt-2 flex flex-wrap gap-2">
            {state === "prompt-available" ? (
              <button
                type="button"
                className="action action-primary min-h-11"
                onClick={() => {
                  void runInstallPrompt().then((outcome) => {
                    if (outcome === "dismissed") dismissInstall();
                    if (outcome === "none") {
                      setInstallNote(manualInstallSteps(platform));
                    }
                  });
                }}
              >
                Install app
              </button>
            ) : null}
            <button type="button" className="action min-h-11" onClick={dismissInstall}>
              Not now
            </button>
          </div>
        </section>
      ) : null}
    </div>,
    document.body,
  );
}

/** "Install app" card for Account; platform steps + shell storage truth. */
export function InstallAppButton() {
  const state = useInstallState();
  const mounted = useMounted();
  const [note, setNote] = useState("");
  const [storage, setStorage] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);

  const refreshStorage = useCallback(async () => {
    let shellCached = false;
    try {
      if ("caches" in window) {
        const keys = await caches.keys();
        shellCached = keys.some((k) => k.startsWith("agentic-shell-"));
      }
    } catch {
      /* Cache Storage unavailable: report as not stored */
    }
    let usage: number | null = null;
    let quota: number | null = null;
    try {
      const estimate = await navigator.storage?.estimate?.();
      usage = estimate?.usage ?? null;
      quota = estimate?.quota ?? null;
    } catch {
      /* estimate is optional */
    }
    setStorage(storageLine({ usage, quota, shellCached }));
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      await refreshStorage();
      if (cancelled) return;
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshStorage]);

  async function install() {
    const outcome = await runInstallPrompt();
    if (outcome === "none") {
      const platform = detectInstallPlatform(
        navigator.userAgent,
        navigator.maxTouchPoints,
      );
      setNote(`No install prompt from this browser yet. ${manualInstallSteps(platform)}`);
      return;
    }
    setNote(
      outcome === "accepted"
        ? "Installing — the app will appear on your home screen."
        : "Install dismissed. You can install any time from here or the browser menu.",
    );
  }

  async function clearShell() {
    setClearing(true);
    try {
      if ("caches" in window) {
        const keys = await caches.keys();
        await Promise.all(
          keys
            .filter((k) => k.startsWith("agentic-shell-"))
            .map((k) => caches.delete(k)),
        );
      }
      setNote(
        "Offline shell cleared from this device. It is saved again the next time the panel loads online.",
      );
    } catch {
      setNote("Could not clear the offline shell in this browser.");
    } finally {
      setClearing(false);
      void refreshStorage();
    }
  }

  const platform = !mounted
    ? "unknown"
    : detectInstallPlatform(navigator.userAgent, navigator.maxTouchPoints);
  const effectiveState = mounted ? state : "manual-other";

  return (
    <div className="space-y-2">
      {effectiveState === "installed" ? (
        <p className="text-sm text-success" role="status">
          This app is installed on this device.
        </p>
      ) : (
        <>
          <button
            type="button"
            className="action action-primary min-h-11"
            onClick={() => void install()}
          >
            {effectiveState === "prompt-available" ? "Install app" : "Install app…"}
          </button>
          <p className="text-xs text-muted">
            Installs the panel as an app with an offline shell. Your data
            still loads live from your account — nothing private is cached
            on the device.
            {mounted && effectiveState !== "prompt-available" ? ` ${manualInstallSteps(platform)}` : ""}
          </p>
        </>
      )}
      {storage ? <p className="text-xs text-muted">{storage}</p> : null}
      <button
        type="button"
        className="action min-h-11"
        disabled={clearing}
        onClick={() => void clearShell()}
      >
        {clearing ? "Clearing…" : "Clear offline shell"}
      </button>
      {note ? (
        <p className="text-sm text-muted" role="status">{note}</p>
      ) : null}
    </div>
  );
}
