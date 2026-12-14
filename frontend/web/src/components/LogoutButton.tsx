"use client";

import { apiPostJson, clearSessionCache } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useState } from "react";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return <button className="min-h-11 px-2 font-medium text-foreground/85 underline-offset-4 hover:text-foreground hover:underline" disabled={busy} onClick={async () => {
    setBusy(true);
    try { await apiPostJson("/auth/logout", {}); }
    finally { clearSessionCache(); router.replace("/login"); router.refresh(); setBusy(false); }
  }}>Sign out</button>;
}
