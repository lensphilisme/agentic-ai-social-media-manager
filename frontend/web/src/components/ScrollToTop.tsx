"use client";
import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";

/** Land at the top of every new section instead of keeping the previous
 * page's scroll position (which hid headers behind blank skeletons). */
export function ScrollToTop() {
  const pathname = usePathname();
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    window.scrollTo({ top: 0, left: 0, behavior: "instant" as ScrollBehavior });
  }, [pathname]);
  return null;
}
