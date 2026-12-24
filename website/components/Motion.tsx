"use client";

// Key moments only (owner's choice): the signboard paints in, chalk writes itself on the
// board as each part scrolls into view, the price tags swing once. GSAP + ScrollTrigger,
// each plays once; nothing moves with prefers-reduced-motion, and everything is fully
// visible without JavaScript (the hidden start states are set here, not in CSS).
import { useEffect } from "react";

export function Motion() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let cleanup = () => {};
    let cancelled = false;            // React may run this twice in development: only one copy animates
    void (async () => {
      const { gsap } = await import("gsap");
      const { ScrollTrigger } = await import("gsap/ScrollTrigger");
      if (cancelled) return;
      gsap.registerPlugin(ScrollTrigger);
      const ctx = gsap.context(() => {
        // 1. the signboard: the board drops in on its nails, then each painted line is brushed on
        const sign = gsap.timeline({ defaults: { ease: "power3.out" } });
        sign.from(".signboard", { y: -28, rotate: -2.5, autoAlpha: 0, duration: 0.6 })
            .from(".sign-line", { clipPath: "inset(0 100% 0 0)", duration: 0.7, stagger: 0.22, ease: "power2.inOut" }, "-=0.15")
            .from(".sign-strip", { scaleX: 0, transformOrigin: "left center", duration: 0.45 }, "-=0.35")
            .from(".hero-after > *", { y: 14, autoAlpha: 0, duration: 0.45, stagger: 0.08 }, "-=0.2")
            .from(".phone", { y: 40, rotate: 3, autoAlpha: 0, duration: 0.7 }, 0.35);
        // 2. chalk writes itself: each chalk line is revealed left to right, once
        gsap.utils.toArray<HTMLElement>("[data-chalk]").forEach((el) => {
          gsap.from(el.querySelectorAll(".chalk-line"), {
            clipPath: "inset(0 100% 0 0)", duration: 0.8, stagger: 0.18, ease: "power1.inOut",
            scrollTrigger: { trigger: el, start: "top 78%", once: true },
          });
        });
        // 3. the price tags swing once on their strings
        gsap.utils.toArray<HTMLElement>("[data-tags]").forEach((el) => {
          gsap.from(el.querySelectorAll(".tag"), {
            rotate: () => gsap.utils.random(-16, 16), y: -10, autoAlpha: 0, duration: 0.9, stagger: 0.04,
            ease: "elastic.out(1, 0.45)", transformOrigin: "50% -6px",
            scrollTrigger: { trigger: el, start: "top 80%", once: true },
          });
        });
        // 4. the rules board: each rule is painted on
        gsap.from(".rule", {
          x: -18, autoAlpha: 0, duration: 0.5, stagger: 0.12, ease: "power2.out",
          scrollTrigger: { trigger: ".rules", start: "top 78%", once: true },
        });
      });
      cleanup = () => ctx.revert();
    })();
    return () => { cancelled = true; cleanup(); };
  }, []);
  return null;
}
