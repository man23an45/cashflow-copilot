"use client";

// The board behaves like one: the mouse leaves a little chalk dust that settles and fades. Mouse only,
// behind the words, nothing with reduced motion, and no frames are drawn once the dust is gone.
import { useEffect, useRef } from "react";

type Dust = { x: number; y: number; vx: number; vy: number; r: number; life: number };

export function ChalkTrail() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current, hero = cv?.closest<HTMLElement>(".hero"), g = cv?.getContext("2d");
    if (!cv || !hero || !g || !window.matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)").matches) return;
    let dust: Dust[] = [], raf = 0, last: { x: number; y: number } | null = null;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const size = () => { cv.width = hero.clientWidth * dpr; cv.height = hero.clientHeight * dpr; };
    const ro = new ResizeObserver(size);
    ro.observe(hero);
    const draw = () => {
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, cv.width, cv.height);
      dust = dust.filter((d) => d.life > 0);
      for (const d of dust) {
        d.x += d.vx; d.y += d.vy; d.vy += 0.008; d.life -= 0.014;
        g.fillStyle = `rgba(255,252,225,${Math.max(0, d.life) * 0.42})`;
        g.beginPath(); g.arc(d.x, d.y, d.r, 0, 7); g.fill();
      }
      raf = dust.length ? requestAnimationFrame(draw) : 0;
    };
    const move = (e: PointerEvent) => {
      const b = hero.getBoundingClientRect();
      const p = { x: e.clientX - b.left, y: e.clientY - b.top };
      if (last && dust.length < 420) {
        const len = Math.hypot(p.x - last.x, p.y - last.y), n = Math.min(14, Math.ceil(len / 4));
        for (let i = 0; i < n; i++) {
          const k = i / n;
          dust.push({ x: last.x + (p.x - last.x) * k + (Math.random() - 0.5) * 7, y: last.y + (p.y - last.y) * k + (Math.random() - 0.5) * 7,
                      vx: (Math.random() - 0.5) * 0.25, vy: Math.random() * 0.2, r: 0.5 + Math.random() * 1.3, life: 0.6 + Math.random() * 0.4 });
        }
        if (!raf) raf = requestAnimationFrame(draw);
      }
      last = p;
    };
    const leave = () => { last = null; };
    hero.addEventListener("pointermove", move, { passive: true });
    hero.addEventListener("pointerleave", leave);
    return () => { ro.disconnect(); cancelAnimationFrame(raf); hero.removeEventListener("pointermove", move); hero.removeEventListener("pointerleave", leave); };
  }, []);
  return <canvas ref={ref} className="chalk-trail" aria-hidden="true" />;
}
