"use client";

// The board comes alive (GSAP + ScrollTrigger). On load: the headline rises line by line, chalk
// circles "chat mein", the khata is written and Gupta's 32,500 is struck out and rewritten as
// 27,500 when his UPI comes in, and the 3D phone swings in and turns to face you as you scroll.
// Feature moments play once as they come into view: the voice question and its matching figures,
// the morning summary travelling to WhatsApp, the pay card and its QR, the try-it cards. On scroll: section labels open their
// braces, headings rise word by word, "Dukaan ka ek din" runs down a timeline with a clock that keeps
// up (wide screens) and a chalk shop whose shutter opens and closes with it, the rules are ticked off
// as you read them, the lit shapes drift.
// The big three: loose chits land as one page (driven by the scroll on wide screens, by itself on phones),
// the khata page lifts open, and the shop's shutter rolls up over "Join the pilot".
// With prefers-reduced-motion nothing moves, and without JavaScript everything is simply visible:
// every hidden start state is set here, never in CSS.
import { useEffect } from "react";

// once an entrance has played, hand the element back to CSS (so hover effects can move it)
const CLEAR = "transform,translate,rotate,scale,opacity";

function splitWords(el: HTMLElement) {
  if (el.dataset.done) return;
  el.dataset.done = "1";
  const words = (el.textContent ?? "").split(/(\s+)/);
  el.textContent = "";
  for (const w of words) {
    if (/^\s+$/.test(w)) { el.append(w); continue; }
    const s = document.createElement("span");
    s.className = "w";
    s.textContent = w;
    el.append(s);
  }
}

export function Motion() {
  useEffect(() => {
    const header = document.querySelector(".site-header");
    const coin = document.querySelector<HTMLElement>(".road-coin");
    const onScroll = () => {
      header?.classList.toggle("is-scrolled", window.scrollY > 8);
      // a rupee rolls along the header's edge as you read: where you are on the page
      const all = document.documentElement.scrollHeight - window.innerHeight;
      if (coin && all > 0) {
        const x = Math.min(1, window.scrollY / all) * (window.innerWidth - 20);
        coin.style.transform = `translateX(${x.toFixed(1)}px) rotate(${(x / 10).toFixed(3)}rad)`;
      }
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return () => window.removeEventListener("scroll", onScroll);
    }

    let cleanup = () => {};
    let cancelled = false;            // React may run this twice in development: only one copy animates
    void (async () => {
      const { gsap } = await import("gsap");
      const { ScrollTrigger } = await import("gsap/ScrollTrigger");
      if (cancelled) return;
      gsap.registerPlugin(ScrollTrigger);
      // keep to real time: on a slow device GSAP would otherwise stretch animations (it treats a
      // long frame as 33 ms), and the headline could take a minute to appear. Skip frames instead.
      gsap.ticker.lagSmoothing(0);
      document.querySelectorAll<HTMLElement>("[data-split]").forEach(splitWords);

      const mm = gsap.matchMedia();
      // 1b. loose chits become one page. The markup is the finished page; here each chit is thrown back to
      //     where it lay on the board, and brought in. Wide screens: the scroll drives it while the page
      //     holds still. Phones: it plays by itself, so nobody has to scroll through it.
      mm.add({ wide: "(min-width: 900px) and (min-height: 600px)", narrow: "(max-width: 899.98px), (max-height: 599.98px)" }, (m) => {
        const chits = document.querySelector<HTMLElement>(".chits");
        if (!chits) return;
        const pin = chits.querySelector<HTMLElement>(".chits-pin")!;
        const wide = Boolean(m.conditions?.wide);
        chits.classList.add("is-live");
        chits.classList.toggle("is-pinned", wide);
        // where each lies, as a share of the board, and how it's turned
        const LIE = [[0.22, 0.56, -7], [0.51, 0.47, 5], [0.81, 0.46, -6], [0.4, 0.74, 7], [0.64, 0.64, -10], [0.16, 0.86, 5], [0.83, 0.8, 8]];
        const notes = gsap.utils.toArray<HTMLElement>(".chit");
        const away = (k: number, axis: 0 | 1) => () => {
          const w = pin.clientWidth, h = pin.clientHeight;
          let x = 0, y = 0;                                         // its resting place, without transforms
          for (let n: HTMLElement | null = notes[k]; n && n !== pin; n = n.offsetParent as HTMLElement | null) { x += n.offsetLeft; y += n.offsetTop; }
          const fx = wide ? LIE[k][0] : 0.5 + (LIE[k][0] - 0.5) * 0.6;
          return axis === 0 ? fx * w - (x + notes[k].offsetWidth / 2) : LIE[k][1] * h - (y + notes[k].offsetHeight / 2);
        };
        const c = gsap.timeline({ defaults: { ease: "power2.inOut" }, scrollTrigger: wide
          ? { trigger: chits, start: "top top", end: "bottom bottom", scrub: 0.5, invalidateOnRefresh: true }
          : { trigger: chits, start: "top 45%", once: true } });
        notes.forEach((n, k) => {
          const at = 0.5 + k * 0.16;
          c.fromTo(n, { x: away(k, 0), y: away(k, 1), rotation: LIE[k][2], scale: wide ? 1.12 : 1 }, { x: 0, y: 0, rotation: 0, scale: 1, duration: 1 }, at)
            .fromTo(n.querySelector(".chit-note"), { opacity: 1, rotationX: 0 }, { opacity: 0, rotationX: -80, duration: 0.35, ease: "power1.in" }, at + 0.62)
            .fromTo(n.querySelector(".chit-row"), { opacity: 0 }, { opacity: 1, duration: 0.35 }, at + 0.85);
        });
        c.fromTo(".chits-before", { opacity: 1, y: 0 }, { opacity: 0, y: -24, duration: 0.45 }, 0.75)
          .fromTo(".chits-after", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 1.15)
          .fromTo(".chits-col", { "--line-in": 0 }, { "--line-in": 1, duration: 0.5 }, 0.9)
          .fromTo(".chits-head, .chits-total", { opacity: 0 }, { opacity: 1, duration: 0.4 }, 1.2);
        gsap.utils.toArray<HTMLElement>(".chits-total").forEach((el, k) => {
          const to = Number(el.dataset.to), v = { n: 0 };
          if (to < 10) return;                                     // a count of items just appears ("1 items" would flash by)
          c.fromTo(v, { n: 0 }, { n: to, duration: 0.9, ease: "power1.out", onUpdate: () => {
            el.textContent = `${el.dataset.pre}${Math.round(v.n).toLocaleString("en-IN")}${el.dataset.post}`;
          } }, 1.5 + k * 0.1);
        });
        c.fromTo(".chits-end", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.5 }, 2.35).to({}, { duration: 0.45 });
        return () => {
          chits.classList.remove("is-live", "is-pinned");
          chits.querySelectorAll<HTMLElement>(".chits-total").forEach((el) => {
            el.textContent = `${el.dataset.pre}${Number(el.dataset.to).toLocaleString("en-IN")}${el.dataset.post}`;
          });
        };
      });

      const ctx = gsap.context(() => {
        // chalk strokes: every path has pathLength=1, so dash 1 / offset 1 hides it, 0 draws it
        gsap.set(".chalk-svg path", { strokeDasharray: 1, strokeDashoffset: 1 });

        // 1. the board on load
        const tl = gsap.timeline({ defaults: { ease: "power4.out" } });
        tl.from(".hero .brace", { opacity: 0, y: 10, duration: 0.5 })
          .from(".display .line-in", { yPercent: 115, duration: 1.05, stagger: 0.12 }, 0.05)
          .to(".circle-mark path", { strokeDashoffset: 0, duration: 0.9, ease: "power2.inOut" }, 0.85)
          .from("[data-rise]", { opacity: 0, y: 18, duration: 0.7, stagger: 0.08, ease: "power3.out" }, 0.7)
          .to(".tick path", { strokeDashoffset: 0, duration: 0.45, ease: "power2.out" }, 1.25)
          .from(".p3d-stage", { y: 24, opacity: 0, duration: 1.1, ease: "expo.out" }, 0.4)
          .fromTo(".p3d-stage", { "--ry": "-28deg", "--rx": "10deg" }, { "--ry": "-18deg", "--rx": "8deg", duration: 1.4, ease: "expo.out" }, 0.4)
          .from(".blob", { scale: 0.6, opacity: 0, duration: 1.6, stagger: 0.15, ease: "expo.out" }, 0.4)
          .from(".phone-arrow", { opacity: 0, x: -10, duration: 0.5 }, 1.5)
          .to(".phone-arrow path", { strokeDashoffset: 0, duration: 0.6, stagger: 0.25, ease: "power2.inOut" }, 1.55)
          // the khata: title, rule, each line written left to right
          .from(".khata-title", { clipPath: "inset(0 100% 0 0)", duration: 0.6, ease: "power1.inOut" }, 1.4)
          .to(".khata-rule path", { strokeDashoffset: 0, duration: 0.5, ease: "power1.inOut" }, 1.8)
          .from(".khata-row", { clipPath: "inset(0 100% 0 0)", duration: 0.6, stagger: 0.25, ease: "power1.inOut" }, 1.95)
          .set(".khata-new", { opacity: 0 }, 0)
          // ...then Gupta pays by UPI: strike, and the new amount is written in
          .to(".strike path", { strokeDashoffset: 0, duration: 0.45, ease: "power2.in" }, 3.4)
          .fromTo(".khata-new", { opacity: 1, clipPath: "inset(0 100% 0 0)" },
                  { clipPath: "inset(0 0% 0 0)", duration: 0.7, ease: "power1.inOut" }, 3.85);
        // failsafe: whatever the device, the board is complete 6 seconds after load
        gsap.delayedCall(6, () => { if (tl.progress() < 1) tl.progress(1); });

        // 2. section labels open their braces; headings rise word by word
        gsap.utils.toArray<HTMLElement>(".band .brace").forEach((el) => {
          const [a, b] = el.querySelectorAll(".brace-b");
          gsap.timeline({ scrollTrigger: { trigger: el, start: "top 88%", once: true } })
            .from(a, { x: 18, duration: 0.6, ease: "power3.out" }, 0)
            .from(b, { x: -18, duration: 0.6, ease: "power3.out" }, 0)
            .from(el.querySelector(".brace-t"), { opacity: 0, duration: 0.5 }, 0.1);
        });
        gsap.utils.toArray<HTMLElement>("[data-split]").forEach((el) => {
          gsap.from(el.querySelectorAll(".w"), {
            yPercent: 60, opacity: 0, duration: 0.8, stagger: 0.045, ease: "power3.out",
            scrollTrigger: { trigger: el, start: "top 86%", once: true },
          });
        });

        // 3. the lit shapes drift as the board scrolls away
        gsap.to(".blob-a", { yPercent: -18, ease: "none", scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: true } });
        gsap.to(".blob-b", { yPercent: 24, ease: "none", scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: true } });

        // 3b. the phone turns to face you as the board scrolls away
        //     explicit start values, so scrolling back up always returns it to the same resting angle
        gsap.fromTo(".p3d-stage", { "--ry": "-18deg", "--rx": "8deg", "--rz": "2deg" },
                    { "--ry": "-8deg", "--rx": "4deg", "--rz": "0deg", ease: "none", immediateRender: false,
                      scrollTrigger: { trigger: ".hero", start: "top top", end: "bottom top", scrub: 0.8 } });

        // 3c. Hinglish and voice: the mic listens, the question is written, both answers arrive,
        //     then the figures light up in pairs (English ↔ Hinglish) to show they are the same
        const sp = gsap.timeline({ scrollTrigger: { trigger: ".sp-stage", start: "top 72%", once: true } });
        sp.from(".sp-wave i", { scaleY: 0.12, duration: 0.35, stagger: { each: 0.03, repeat: 4, yoyo: true }, ease: "sine.inOut" }, 0)
          .from(".sp-listening", { opacity: 0, duration: 0.3 }, 0)
          .from(".sp-ask", { clipPath: "inset(0 100% 0 0)", duration: 0.9, ease: "power2.inOut" }, 0.6)
          .to(".sp-listening", { opacity: 0, duration: 0.3 }, 1.2)
          .from(".sp-en", { y: 26, opacity: 0, duration: 0.7, ease: "power3.out", clearProps: CLEAR }, 1.1)
          .from(".sp-hi", { y: 26, opacity: 0, duration: 0.7, ease: "power3.out", clearProps: CLEAR }, 1.25);
        const figs = Array.from(new Set(Array.from(document.querySelectorAll<HTMLElement>(".sp-stage .fig")).map((f) => f.dataset.fig)));
        figs.forEach((n, k) => {
          sp.call(() => document.querySelectorAll(`.sp-stage .fig[data-fig="${n}"]`).forEach((el) => el.classList.add("is-lit")), [], 1.9 + k * 0.35);
        });
        sp.from(".sp-same", { opacity: 0, y: 10, duration: 0.6 }, 1.9 + figs.length * 0.35);

        // 3d. morning summary: the card fills in line by line, Send is pressed, the message travels to WhatsApp
        const sm = gsap.timeline({ scrollTrigger: { trigger: ".sum-stage", start: "top 72%", once: true } });
        sm.from(".sum-card", { y: 30, opacity: 0, duration: 0.7, ease: "power3.out", clearProps: CLEAR }, 0)
          .from(".sum-part", { x: -18, opacity: 0, duration: 0.5, stagger: 0.18, ease: "power3.out" }, 0.3)
          .to(".sum-send", { scale: 0.92, duration: 0.14, yoyo: true, repeat: 1, ease: "power1.inOut" }, 1.25)
          .from(".sum-path", { clipPath: "inset(0 100% 0 0)", duration: 0.6, ease: "power1.inOut" }, 1.45)
          .from(".sum-chat", { x: 30, opacity: 0, duration: 0.6, ease: "power3.out" }, 1.8)
          .from(".sum-bubble", { y: 16, scale: 0.96, opacity: 0, duration: 0.5, ease: "back.out(1.6)" }, 2.1);
        // the pay card lands, then its QR prints from the top
        gsap.timeline({ scrollTrigger: { trigger: ".pay-row", start: "top 75%", once: true } })
          .from(".pay-demo", { y: 40, rotate: 7, opacity: 0, duration: 0.9, ease: "expo.out", clearProps: CLEAR }, 0)
          .from(".pay-qr", { clipPath: "inset(0 0 100% 0)", duration: 0.9, ease: "steps(14)" }, 0.5);

        // 3e. try-it cards come in one after another
        gsap.from(".try-card", { y: 22, opacity: 0, duration: 0.55, stagger: 0.07, ease: "power3.out", clearProps: CLEAR,
                                 scrollTrigger: { trigger: ".try-grid", start: "top 85%", once: true } });

        // 4. price-tag pills come in by row
        gsap.utils.toArray<HTMLElement>("[data-tags]").forEach((el) => {
          gsap.from(el.querySelectorAll(".tag"), {
            y: 14, opacity: 0, duration: 0.5, stagger: 0.035, ease: "power2.out", clearProps: CLEAR,
            scrollTrigger: { trigger: el, start: "top 88%", once: true },
          });
        });

        // 5. the khata page: each rule is ticked in pen as you reach it
        gsap.set(".rule-tick path", { strokeDasharray: 1, strokeDashoffset: 1 });
        gsap.utils.toArray<HTMLElement>(".rule").forEach((el) => {
          gsap.to(el.querySelector(".rule-tick path"), { strokeDashoffset: 0, duration: 0.5, ease: "power2.out",
            scrollTrigger: { trigger: el, start: "top 72%", once: true } });
        });

        // 5b. the khata opens: the page lifts up towards you as you reach it
        gsap.fromTo(".khata-page", { rotationX: -16, y: 70, scale: 0.95, transformPerspective: 1100, transformOrigin: "50% 0%" },
                    { rotationX: 0, y: 0, scale: 1, ease: "none", clearProps: "transform",
                      scrollTrigger: { trigger: ".khata-page", start: "top 100%", end: "top 45%", scrub: 0.4 } });

        // 5c. the chalk tally is counted out the first time you see it
        gsap.from(".tally path", { strokeDashoffset: 1, duration: 0.22, stagger: 0.07, ease: "power1.out",
                                   scrollTrigger: { trigger: ".tally", start: "top 85%", once: true }, clearProps: "strokeDashoffset" });

        // 5d. the shop opens: the shutter over "Join the pilot" rolls up once, on its own, when you arrive.
        //     Reaching into the form (keyboard, a link) opens it at once, so it can never be in the way.
        const shutter = document.querySelector<HTMLElement>(".shutter");
        if (shutter) {
          const band = shutter.parentElement!;
          gsap.set(shutter, { display: "flex" });
          const up = gsap.timeline({ paused: true })
            .to(shutter, { y: 7, duration: 0.14, ease: "power1.out" })
            .to(shutter, { yPercent: -101, duration: 1.35, ease: "power3.inOut" })
            .set(shutter, { display: "none" });
          ScrollTrigger.create({ trigger: band, start: "top 62%", once: true, onEnter: () => up.play() });
          band.addEventListener("focusin", () => up.progress(1), { once: true });
        }

        // 6. join card
        gsap.from(".join-card", { y: 40, opacity: 0, duration: 0.9, ease: "expo.out", clearProps: CLEAR,
                                  scrollTrigger: { trigger: ".join-card", start: "top 88%", once: true } });
      });

      // 7. "Dukaan ka ek din": a timeline down the page. On wide screens the clock on the left stays
      //    put and changes to the moment you are reading; the rail fills as the day goes on.
      mm.add("(min-width: 1024px), (min-width: 720px) and (min-height: 600px)", () => {
        const flow = document.querySelector<HTMLElement>(".day-flow");
        const time = document.querySelector<HTMLElement>(".day-clock-time");
        const when = document.querySelector<HTMLElement>(".day-clock-when");
        if (!flow || !time || !when) return;
        flow.classList.add("is-live");
        // the shutter: up as you arrive, half down while the galla is counted, shut once the day is over
        const shop = flow.querySelector<HTMLElement>(".shop-day");
        const shutter = flow.querySelector<SVGElement>(".shop-day .shop-shutter");
        gsap.set(shutter, { y: 0 });
        let open = false, over = false;
        const roll = () => gsap.to(shutter, { y: over || !open ? 0 : current === cards.length - 1 ? -112 : -192,
                                              duration: over ? 0.9 : 1.2, ease: "power2.inOut", overwrite: true });
        const cards = gsap.utils.toArray<HTMLElement>(".day-card");
        const dots = gsap.utils.toArray<HTMLElement>(".day-dots li");
        let current = -1;
        let flip: ReturnType<typeof gsap.timeline> | undefined;
        const show = (k: number) => {
          if (k === current) return;
          current = k;
          const c = cards[k];
          if (shop) { shop.dataset.now = c.dataset.cat; shop.classList.toggle("is-night", k >= 3); }
          if (open) roll();
          cards.forEach((x, j) => x.classList.toggle("is-active", j === k));
          dots.forEach((x, j) => { x.classList.toggle("is-active", j === k); x.classList.toggle("is-past", j < k); });
          flip?.kill();
          flip = gsap.timeline()
            .to([time, when], { opacity: 0, y: -8, duration: 0.15, ease: "power1.in" })
            .add(() => {
              time.innerHTML = `${c.dataset.time} <span>${c.dataset.ampm}</span>`;
              when.textContent = c.dataset.when ?? "";
            })
            .fromTo([time, when], { opacity: 0, y: 8 }, { opacity: 1, y: 0, duration: 0.3, ease: "power2.out", stagger: 0.05 });
        };
        show(0);
        cards.forEach((card, k) => {
          // on enter / on leaving back (not "while active"), so a fast flick never skips a moment
          ScrollTrigger.create({ trigger: card, start: "top 55%", onEnter: () => show(k),
                                 onLeaveBack: () => show(Math.max(0, k - 1)) });
          gsap.from(card.querySelectorAll(".day-ask, .slip, .day-answer"), {
            y: 20, opacity: 0, duration: 0.6, stagger: 0.1, ease: "power3.out",
            scrollTrigger: { trigger: card, start: "top 80%", once: true },
          });
        });
        ScrollTrigger.create({ trigger: flow, start: "top 62%", onEnter: () => { open = true; roll(); } });
        ScrollTrigger.create({ trigger: cards[cards.length - 1], start: "top 24%",
                               onEnter: () => { over = true; roll(); }, onLeaveBack: () => { over = false; roll(); } });
        gsap.fromTo(".day-rail span", { scaleY: 0 }, { scaleY: 1, ease: "none",
          scrollTrigger: { trigger: ".day-list", start: "top 55%", end: "bottom 55%", scrub: true } });
        return () => { flow.classList.remove("is-live"); cards.forEach((x) => x.classList.remove("is-active")); };
      });
      mm.add("(max-width: 719.98px), (max-width: 1023.98px) and (max-height: 599.98px)", () => {
        gsap.fromTo(".shop-small .shop-shutter", { y: 0 }, { y: -192, duration: 1.3, ease: "power2.inOut",
          scrollTrigger: { trigger: ".shop-small", start: "top 78%", once: true } });
        gsap.utils.toArray<HTMLElement>(".day-card").forEach((card) => {
          gsap.from(card, { y: 30, opacity: 0, duration: 0.7, ease: "power3.out", clearProps: CLEAR,
                            scrollTrigger: { trigger: card, start: "top 88%", once: true } });
        });
      });

      // fonts change line widths: measure again once they're in
      void document.fonts?.ready.then(() => { if (!cancelled) ScrollTrigger.refresh(); });
      cleanup = () => { mm.revert(); ctx.revert(); };
    })();
    return () => { cancelled = true; cleanup(); window.removeEventListener("scroll", onScroll); };
  }, []);
  return null;
}
