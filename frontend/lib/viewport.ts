"use client";

// Keep the app exactly as tall as the visible area, so the composer sits just
// above the on-screen keyboard. Chrome on Android resizes the layout itself
// (viewport interactive-widget=resizes-content); iOS Safari only shrinks the
// visual viewport, so we mirror its height into --app-height there.
import { useEffect } from "react";

export function useVisibleHeight() {
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return;
    const root = document.documentElement;
    // the on-screen keyboard is open when the view is much shorter than it has been at this width:
    // the tab bar steps aside so the message box and the conversation keep the space
    let width = 0, tallest = 0;
    const update = () => {
      if (vv.width !== width) { width = vv.width; tallest = 0; }
      tallest = Math.max(tallest, vv.height);
      root.toggleAttribute("data-keyboard", window.matchMedia("(pointer: coarse)").matches && vv.height < tallest - 140);
      root.style.setProperty("--app-height", `${Math.round(vv.height)}px`);
      // iOS can scroll the page under the keyboard; keep the shell pinned.
      if (window.scrollY !== 0) window.scrollTo(0, 0);
    };
    update();
    vv.addEventListener("resize", update);
    return () => vv.removeEventListener("resize", update);
  }, []);
}
