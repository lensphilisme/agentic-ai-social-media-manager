"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

type InstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

declare global {
  interface Window {
    __deferredInstallPrompt?: InstallPromptEvent | null;
  }
}

/**
 * PWA plumbing, mounted once in the panel: registers the offline-shell
 * service worker (public/sw.js — static assets only, never the
 * authenticated API) and captures the browser install prompt so the
 * Install button in Account can offer it later.
 */
export function PwaManager() {
  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
        /* Offline shell is a progressive enhancement; never block the app. */
      });
    }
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
  return null;
}

/** "Install app" button; explains the manual route when no prompt exists. */
function subscribeInstallState(onChange: () => void) {
  window.addEventListener("pwa-install-available", onChange);
  window.addEventListener("pwa-installed", onChange);
  return () => {
    window.removeEventListener("pwa-install-available", onChange);
    window.removeEventListener("pwa-installed", onChange);
  };
}

export function InstallAppButton() {
  const available = useSyncExternalStore(
    subscribeInstallState,
    () => Boolean(window.__deferredInstallPrompt),
    () => false,
  );
  const installed = useSyncExternalStore(
    subscribeInstallState,
    () => window.matchMedia("(display-mode: standalone)").matches,
    () => false,
  );
  const [note, setNote] = useState("");

  async function install() {
    const prompt = window.__deferredInstallPrompt;
    if (!prompt) {
      setNote(
        "No install prompt from this browser yet. On iPhone/iPad use Share → Add to Home Screen; " +
        "on Android/Chrome use the browser menu → Install app / Add to Home screen.");
      return;
    }
    await prompt.prompt();
    const choice = await prompt.userChoice.catch(() => null);
    window.__deferredInstallPrompt = null;
    window.dispatchEvent(new Event("pwa-install-available"));
    setNote(choice?.outcome === "accepted"
      ? "Installing — the app will appear on your home screen."
      : "Install dismissed. You can install any time from here or the browser menu.");
  }

  if (installed) {
    return <p className="text-sm text-success" role="status">This app is installed on this device.</p>;
  }
  return (
    <div className="space-y-2">
      <button type="button" className="action action-primary min-h-11" onClick={() => void install()}>
        {available ? "Install app" : "Install app…"}
      </button>
      <p className="text-xs text-muted">
        Installs the panel as an app with an offline shell. Your data still
        loads live from your account — nothing private is cached on the device.
      </p>
      {note ? <p className="text-sm text-muted" role="status">{note}</p> : null}
    </div>
  );
}
