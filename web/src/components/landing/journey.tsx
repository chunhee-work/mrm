"use client";
import { Fragment, useEffect, useLayoutEffect, useRef, useState } from "react";
import type React from "react";
import Link from "next/link";
import { gap, type JourneyCopy } from "@/lib/landing-copy";
import { Wordmark } from "@/components/brand-mark";
import { canDrawLive3D } from "@/lib/gpu";
import { pace } from "./bay/pace";

/**
 * The landing page's scroll journey: one pinned 3D stage, five stops.
 *   0 hero · 1 Upload · 2 Scan · 3 Autopilot · 4 Done (the ending: logo and sign-up, the car behind them)
 * The whole picture is a pure function of one number `t` in [0, 1]; scrolling only moves `t`.
 * Each stretch between two stops takes the same scroll distance and eases in and out, so the
 * camera arrives, rests and leaves: point to point.
 * After the last stop the stage stays pinned while the light part of the page slides up over it.
 *
 * With reduced motion, or when there is no graphics card to draw on (no WebGL, or WebGL drawn on the
 * processor), the same five frames are shown as still pictures in an ordinary page (mode "still").
 * The same pictures stand in for the room while it is still being loaded (mode "boot"), and take over if the
 * graphics card is taken away and not given back.
 * The live scene draws only while someone is there to see it: not off screen, not in a hidden tab,
 * and not after a minute without a scroll, a pointer or a key.
 */

// The stage has two settings, for the words and for the 3D room alike: the wide one (words beside the picture) and the upright one
// (words above it). A phone held sideways gets the wide one. The same rule as `wide:` in tailwind.config.ts and `.poster` in globals.css.
const WIDE = "(min-width: 768px), (min-aspect-ratio: 3/2)";
const STOPS = [0, 0.2, 0.45, 0.7, 1] as const;
// For each block of words: come in from a to b, hold, leave from c to d (in t). No two are ever on the screen together,
// and each is gone before the picture moves into its place.
const WINDOWS: [number, number, number, number][] = [
  [-1, -1, 0.045, 0.105],
  [0.13, 0.185, 0.22, 0.245],
  [0.37, 0.43, 0.49, 0.53],
  [0.62, 0.68, 0.781, 0.822], // until the last row is ticked
  [0.865, 0.925, 2, 2],
];
// Upright, the Upload words stand above the picture and nothing passes behind them: they stay until the last sheets are in.
const UPLOAD_UPRIGHT: [number, number, number, number] = [0.125, 0.18, 0.25, 0.29];
// And at the ending the car comes down from above the form, to stand under the last words: they take their time, so that the button is not on its roof.
const DONE_UPRIGHT: [number, number, number, number] = [0.868, 0.95, 2, 2];
// Between two blocks of words, where neither shows: there one stop's still picture gives way to the next while the room is being built.
const BORDERS = [0, 1, 2, 3].map((i) => (WINDOWS[i][3] + WINDOWS[i + 1][0]) / 2);
const stopAt = (t: number) => BORDERS.filter((b) => t >= b).length;
// where each of the four progress dots becomes the current one (the last value only closes the list)
const MARKS = [0.1, 0.33, 0.56, 0.815, 1.1];

// how long the scene keeps breathing with nobody touching the page
const IDLE_MS = 60_000;
// how long the page waits for a graphics card that was taken away before it does without
const LOST_MS = 3_000;

const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x);
const smooth = (x: number) => x * x * (3 - 2 * x);
function alphaAt(t: number, [a, b, c, d]: [number, number, number, number]) {
  const up = b <= a ? 1 : smooth(clamp01((t - a) / (b - a)));
  const down = d <= c ? 0 : smooth(clamp01((t - c) / (d - c)));
  return up * (1 - down);
}
/** Scroll fraction (0..1 over the section) to `t`: four equal stretches, eased. */
function tOfScroll(p: number) {
  const x = clamp01(p) * 4;
  const i = Math.min(3, Math.floor(x));
  return STOPS[i] + (STOPS[i + 1] - STOPS[i]) * smooth(x - i);
}

type Bay = { setProgress(t: number): void; setDock(d: { cx: number; cy: number; w: number; by: number; bh: number } | null): void; setPointer(x: number, y: number): void; boxes(): Record<string, number[]>; render(timeMs: number): void; resize(): void; follow?(shape: number): void; sharpen(step: number): boolean; degrade(): boolean; dispose(): void };
type Mode = "boot" | "live" | "still";

export default function Journey({ c, cta, href }: { c: JourneyCopy; cta: string; href: string }) {
  const sectionRef = useRef<HTMLElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const blockRefs = useRef<(HTMLDivElement | null)[]>([]);
  const seenRef = useRef<HTMLDivElement>(null);
  const dotRefs = useRef<(HTMLSpanElement | null)[]>([]);
  const dotsRef = useRef<HTMLDivElement>(null);
  const hintRef = useRef<HTMLDivElement>(null);
  const oRef = useRef<SVGGElement>(null);
  const repaint = useRef<(() => void) | null>(null);
  const [mode, setMode] = useState<Mode>("boot");
  // how often the phone was turned round: each time the room is built again in its other setting
  const [turns, setTurns] = useState(0);
  // the stop whose still picture stands in for the room while it is being built
  const [stop, setStop] = useState(0);
  // where the page was when it had to do without the room after all
  const left = useRef<{ at: number; into: number } | null>(null);

  useEffect(() => {
    const section = sectionRef.current;
    const canvas = canvasRef.current;
    const stage = canvas?.parentElement;
    if (!section || !canvas || !stage) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setMode("still"); return; }
    // ?still=1: no loop and no idle motion; a script sets t and reads the frame (used to render the posters)
    const capture = new URLSearchParams(window.location.search).has("still");
    // No WebGL 2, or only a software renderer: show the stills. Asked here, quietly, so the 3D library is never loaded for nothing.
    if (!canDrawLive3D(capture)) { setMode("still"); return; }

    let bay: Bay | null = null;
    let raf = 0;
    let alive = true;
    let visible = true;
    let awakeUntil = 0;
    let t = 0;
    let target = 0;
    let last = 0;
    let lost = 0; // the graphics card was taken away: a timer, until it is back
    let beat: ReturnType<typeof pace> | null = null;
    const light = section.nextElementSibling;
    let at = 0; // the place in the scroll: 0 to 1 over the four moves, more once they are over
    let into = 0; // how far into the light part below, as a share of its height
    let tall = 0; // the stage's height when those two were measured
    const wide = window.matchMedia(WIDE);
    const built = wide.matches; // the setting this room is made in

    const paint = (tt: number) => {
      for (let i = 0; i < 5; i++) {
        const el = blockRefs.current[i];
        if (!el) continue;
        const when = wide.matches ? WINDOWS[i] : i === 1 ? UPLOAD_UPRIGHT : i === 4 ? DONE_UPRIGHT : WINDOWS[i];
        const [wa, wb, wc, wd] = when;
        const on = alphaAt(tt, when) >= 0.01;
        // a block nobody sees keeps its words for a screen reader, but not its link (see the class on the block)
        el.toggleAttribute("data-on", on);
        el.style.opacity = on ? "1" : "0";
        if (!on) continue;
        // its pieces rise into place one after another and leave together, upward: the way the page is moving.
        // All of it is tied to the scroll, so it plays backwards too. Looked up each time: another language has other pieces.
        const bits = el.querySelectorAll<HTMLElement>("[data-bit]");
        const inP = wb <= wa ? 1 : (tt - wa) / (wb - wa);
        const out = wd <= wc ? 0 : smooth(clamp01((tt - wc) / (wd - wc)));
        bits.forEach((bit, j) => {
          const up = smooth(clamp01(inP * (1 + 0.4 * (bits.length - 1)) - 0.4 * j));
          bit.style.opacity = (up * (1 - out)).toFixed(3);
          bit.style.transform = `translate3d(0, ${((1 - up - out) * 20).toFixed(1)}px, 0)`;
        });
      }
      const end = alphaAt(tt, WINDOWS[4]);
      // the ending's logo is an object in the 3D room; the page only keeps its place, and tells the room where that is
      const mark = oRef.current?.ownerSVGElement;
      if (mark && bay && tt > 0.78) {
        const r = mark.getBoundingClientRect();
        const b = (mark.parentElement ?? mark).getBoundingClientRect();
        const c = canvas.getBoundingClientRect();
        bay.setDock(r.width > 0 ? { cx: r.left + r.width / 2 - c.left, cy: r.top + r.height / 2 - c.top, w: r.width, by: b.top + b.height / 2 - c.top, bh: b.height } : null);
      }
      const dots = dotsRef.current;
      if (dots) {
        dots.style.opacity = ((1 - alphaAt(tt, WINDOWS[0])) * (1 - end)).toFixed(3);
        // the current dot opens into a pill and fills from the left while you are on its step
        const passed = (k: number) => smooth(clamp01((tt - MARKS[k]) / 0.03 + 0.5));
        let x = 0;
        for (let k = 0; k < 4; k++) {
          const dot = dotRefs.current[k];
          const open = (k ? passed(k) : 1) - passed(k + 1); // the first one comes in open: four small dots do not fill the pill
          const w = 8 + 36 * open;
          if (dot) {
            dot.style.transform = `translate3d(${x.toFixed(1)}px, 0, 0)`;
            dot.style.clipPath = `inset(0 ${(44 - w).toFixed(1)}px 0 0 round 4px)`;
            const fill = dot.firstElementChild as HTMLElement;
            fill.style.opacity = open.toFixed(3);
            fill.style.transform = `translate3d(${((clamp01((tt - MARKS[k]) / (MARKS[k + 1] - MARKS[k])) - 1) * 44).toFixed(1)}px, 0, 0)`;
          }
          x += w + 8;
        }
      }
      if (hintRef.current) hintRef.current.style.opacity = (1 - clamp01(tt / 0.04)).toFixed(3);
    };
    repaint.current = () => paint(t);

    // at the end the picture stands still: a quarter of a screen to look at it, then one screen in which the light part slides over it
    const travel = () => section.offsetHeight - 2.25 * stage.offsetHeight;
    const measure = () => {
      // a phone was just turned round: this room is on its way out, and `at` still tells where it was
      if (wide.matches !== built) return;
      tall = stage.offsetHeight;
      at = travel() > 0 ? -section.getBoundingClientRect().top / travel() : 0;
      into = light ? -light.getBoundingClientRect().top / light.clientHeight : 0;
      target = tOfScroll(at);
    };

    // the loop runs only while the stage is on screen, the tab is showing and someone has touched the page lately
    const watched = () => alive && !!bay && visible && !document.hidden && performance.now() < awakeUntil;
    const run = () => { if (!raf && watched()) { last = 0; raf = requestAnimationFrame(frame); } };
    const wake = () => { awakeUntil = performance.now() + IDLE_MS; run(); };
    const frame = (now: number) => {
      raf = 0;
      if (!watched() || !bay) return;
      raf = requestAnimationFrame(frame);
      const raw = now - (last || now);
      const dt = Math.min(64, raw);
      last = now;
      // a device that draws with ease gets a sharper picture, one that cannot keep up a lighter one instead of a stuttering one
      beat?.(raw, target === t);
      // critically damped follow: quick, never overshoots
      const k = 1 - Math.exp(-dt / 110);
      const next = Math.abs(target - t) < 0.0004 ? target : t + (target - t) * k;
      if (next !== t) { t = next; paint(t); bay.setProgress(t); }
      bay.render(now);
    };

    // the head lamps at the ending lean after the mouse; a finger on a touch screen is scrolling, not pointing
    const onPointer = (e: PointerEvent) => {
      wake();
      if (e.pointerType === "touch" || !bay) return;
      bay.setPointer((e.clientX / window.innerWidth) * 2 - 1, 1 - (e.clientY / window.innerHeight) * 2);
    };
    const onPointerGone = () => bay?.setPointer(0, 0);
    // until the room stands the page answers to the scroll all the same: the words move, and every stop has its still picture
    const standIn = () => {
      if (wide.matches !== built) return;
      t = target;
      paint(t);
      setStop(stopAt(t));
    };
    const onScroll = () => { measure(); if (!bay) standIn(); wake(); };
    // The section is as tall as the window makes it, so in a window of another height (a tablet or a phone turned round, a window dragged)
    // the same scroll position is another place: a phone turned at Scan landed at the ending. Go to the place p instead, or, once the
    // light part has begun to come up, as far into that as before.
    const stay = (p: number) => {
      if (p < 1.05) window.scrollBy(0, section.getBoundingClientRect().top + p * travel());
      else if (light) window.scrollBy(0, light.getBoundingClientRect().top + into * light.clientHeight);
    };
    const onResize = () => {
      bay?.resize();
      if (stage.offsetHeight !== tall && wide.matches === built) stay(at);
      measure();
      if (bay) paint(t); else standIn();
      wake();
    };
    const onShown = () => { if (!document.hidden) wake(); };
    const onTurn = () => {
      const near = Math.round(clamp01(at) * 4);
      stay(at < 1.05 ? near / 4 : at);
      paint(STOPS[near]);
      left.current = { at: at < 1.05 ? near / 4 : at, into }; // if there is no room to be had after the turn, the stills begin here
      setMode("boot");
      setStop(near);
      setTurns((n) => n + 1);
    };
    // the ending's button can get the keyboard while the light part lies over it: scroll back until it is clear
    const onFocus = () => { const over = 2 * stage.offsetHeight - section.getBoundingClientRect().bottom; if (over > 0) window.scrollBy(0, -over); };
    const io = new IntersectionObserver((es) => {
      const was = visible;
      visible = es[es.length - 1].isIntersecting;
      // nobody saw the picture meanwhile: it goes on from where the page is now, instead of hurrying there
      if (visible && !was) { measure(); t = target; paint(t); bay?.setProgress(t); }
      run();
    });

    // the end of this room: the page goes, the phone was turned, or it could not be built
    const quit = () => {
      alive = false;
      cancelAnimationFrame(raf);
      window.clearTimeout(lost);
      io.disconnect();
      canvas.removeEventListener("webglcontextlost", onLost);
      canvas.removeEventListener("webglcontextrestored", onBack);
      wide.removeEventListener("change", onTurn);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointer);
      window.removeEventListener("pointerdown", wake);
      window.removeEventListener("keydown", wake);
      document.removeEventListener("visibilitychange", onShown);
      document.documentElement.removeEventListener("pointerleave", onPointerGone);
      stage.removeEventListener("focusin", onFocus);
      repaint.current = null;
      bay?.dispose();
      bay = null;
    };
    // without the room: the still pictures. They are an ordinary page, and nothing here may move it any more
    const giveUp = () => {
      if (!alive) return;
      left.current = { at, into };
      quit();
      setMode("still");
    };
    // A computer that wakes up, or has too much open, may take the graphics card away. It mostly comes back at once, and the picture with it
    const onLost = () => { window.clearTimeout(lost); lost = window.setTimeout(giveUp, LOST_MS); };
    const onBack = () => { window.clearTimeout(lost); lost = 0; if (bay) setMode("live"); };

    wide.addEventListener("change", onTurn);
    canvas.addEventListener("webglcontextlost", onLost);
    canvas.addEventListener("webglcontextrestored", onBack);
    if (!capture) {
      // from the start, not only once the room stands: a phone turned while it is still being built keeps its place as well, and
      // someone who comes back to the middle of the page finds the picture and the words of that place
      measure();
      standIn();
      window.addEventListener("scroll", onScroll, { passive: true });
      window.addEventListener("resize", onResize);
    }
    (async () => {
      try {
        const { createBay } = await import("./bay");
        if (!alive) return;
        // ?still=1&bot=face (or lens): a script may ask for the other ball, to picture the two side by side
        const asked = capture ? new URLSearchParams(window.location.search).get("bot") : null;
        const made = await createBay(canvas, { mobile: !wide.matches, bot: asked === "face" || asked === "lens" ? asked : undefined });
        if (!alive) { made.dispose(); return; }
        bay = made;
        beat = pace(made);
        if (capture && !made.sharpen(2)) made.sharpen(1); // a still picture has all the time it needs
        measure();
        t = target;
        bay.setProgress(t);
        // the picture that stood in for the room, if it had come: the ball starts where it is there. (Its sides are drawn out by --wing, see `.poster`)
        const img = stage.querySelector<HTMLImageElement>("[data-now] img");
        if (img?.naturalWidth && !capture) bay.follow?.(img.naturalWidth / img.naturalHeight - 2 * Number(getComputedStyle(img).getPropertyValue("--wing")));
        bay.render(performance.now());
        paint(t);
        if (!lost) setMode("live");
        if (capture) {
          // `time` (ms) is for filming: it runs the idle motion on a clock of the script's own
          const w = window as unknown as { __setT?: (v: number, time?: number) => void; __setPointer?: (x: number, y: number) => void; __bayBoxes?: () => Record<string, number[]>; __bayReady?: boolean };
          w.__setT = (v: number, time = 0) => { t = target = v; paint(v); bay!.setProgress(v); bay!.render(time); };
          w.__setPointer = (x: number, y: number) => bay!.setPointer(x, y);
          w.__bayBoxes = () => bay!.boxes();
          w.__bayReady = true;
          return;
        }
        window.addEventListener("pointermove", onPointer, { passive: true });
        window.addEventListener("pointerdown", wake, { passive: true });
        window.addEventListener("keydown", wake);
        document.addEventListener("visibilitychange", onShown);
        document.documentElement.addEventListener("pointerleave", onPointerGone);
        stage.addEventListener("focusin", onFocus);
        io.observe(seenRef.current ?? section);
        wake();
      } catch {
        giveUp();
      }
    })();
    return quit;
  }, [turns]);

  // the still pictures took over from the room: they begin at the stop where the page was, or as far into the light part
  useLayoutEffect(() => {
    const was = left.current, section = sectionRef.current;
    if (mode !== "still" || !was || !section) return;
    left.current = null;
    const to = was.at < 1.05 ? section.children[Math.round(clamp01(was.at) * 4)] : section.nextElementSibling;
    if (to) window.scrollBy(0, to.getBoundingClientRect().top + (was.at < 1.05 ? 0 : was.into * to.clientHeight));
  }, [mode]);

  // another language brings new pieces of text: put them where the scroll has them
  useEffect(() => { repaint.current?.(); }, [c]);

  const words = [null, ...c.steps];

  if (mode === "still") {
    // Five ordinary screens, one still frame each, the words in the same places. On an upright tablet a frame is only as tall as it is wide.
    return (
      <section ref={sectionRef} aria-label={c.h1.join(" ")}>
        {words.map((s, i) => (
          <div key={i} className="relative h-[100svh] min-h-[520px] overflow-hidden [--seam:0.1] [--stage:max(100svh,520px)] wide:max-h-[100vw]">
            <Still i={i} />
            <div className={`absolute ${PLACE[i]}`}>
              {!s ? <HeroText c={c} cta={cta} href={href} /> : i === 4 ? <EndText word={s.word} line={s.line} cta={cta} href={href} /> : <StepText n={i} word={s.word} line={s.line} />}
            </div>
          </div>
        ))}
      </section>
    );
  }

  return (
    <section ref={sectionRef} aria-label={c.h1.join(" ")} data-pinned="" className="relative h-[725svh]">
      {/* without scripts nothing moves here: the hero, and then the light part */}
      <noscript><style>{"[data-pinned] { height: 200svh; }"}</style></noscript>
      <a href="#after-journey" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-16 focus:z-50 focus:rounded-full focus:bg-ice focus:px-4 focus:py-3 focus:text-[15px] focus:font-semibold focus:text-onice">
        {c.skip}
      </a>
      {/* as long as this part of the page is on the screen, some of the stage can be seen; past it the light part covers it all */}
      <div ref={seenRef} aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-[calc(100svh+2px)] top-0" />
      <div className="sticky top-0 h-[100svh] overflow-hidden">
        {/* the first frame as a picture, so the hero is there before the 3D has loaded; the live one fades in on top of it, and then it goes */}
        <StandIn stop={stop} gone={mode === "live"} />
        <canvas key={turns} ref={canvasRef} aria-hidden="true" className={`absolute inset-0 h-full w-full transition-opacity duration-700 ${mode === "live" ? "opacity-100" : "opacity-0"}`} />
        {/* a phone's window grows when its address bar goes away, the stage does not: the black page shows below it, so the picture's last strip fades into that */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 h-[calc(100lvh-100svh)] bg-[linear-gradient(#0000,#000)]" />

        {/* the words: they stand on the dark of the picture, nothing is laid behind them */}
        <div data-words="" className="pointer-events-none absolute inset-0">
          {words.map((s, i) => (
            <div
              key={i}
              ref={(el) => { blockRefs.current[i] = el; }}
              data-on={i === 0 ? "" : undefined}
              className={`absolute [&:not([data-on])_a]:invisible ${PLACE[i]}`}
              style={i === 0 ? undefined : { opacity: 0 }}
            >
              {!s ? <HeroText c={c} cta={cta} href={href} /> : i === 4 ? <EndText word={s.word} line={s.line} cta={cta} href={href} oRef={oRef} live={mode === "live"} /> : <StepText n={i} word={s.word} line={s.line} />}
            </div>
          ))}

          {/* how far along you are: four dots, one for each step, on a small see-through pill, so they read on whatever the picture has there.
              Not on a phone held sideways: the car stands down to the edge there, and nothing lies on the car */}
          <div ref={dotsRef} aria-hidden="true" className="absolute bottom-[max(26px,env(safe-area-inset-bottom))] left-1/2 -translate-x-1/2 rounded-full bg-[rgb(66_66_69/0.6)] px-4 py-3.5 opacity-0 backdrop-blur-[20px] wide:bottom-4 [@media(max-height:480px)]:hidden [@media(max-height:600px)]:bottom-3">
            <div className="relative h-2 w-[92px]">
              {[0, 1, 2, 3].map((k) => (
                <span key={k} ref={(el) => { dotRefs.current[k] = el; }} className="absolute left-0 top-0 h-2 w-11 bg-white/30">
                  <span className="block h-full w-full rounded-full bg-white" />
                </span>
              ))}
            </div>
          </div>

          <div ref={hintRef} aria-hidden="true" className="absolute bottom-[max(32px,env(safe-area-inset-bottom))] left-1/2 -translate-x-1/2 text-mute wide:bottom-[22px] [@media(max-height:480px)]:hidden">
            <svg className="float" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 9l7 7 7-7" /></svg>
          </div>
        </div>
      </div>
    </section>
  );
}

// Where each block of words stands, measured on the stage itself, so it keeps its place beside the picture. In the wide setting: the hero
// and the ending in the middle, Upload on the right, Scan and Autopilot in the very same corner. Upright: at the top, under the bar.
// A window wider than 16:9 shows more room at both sides of the same picture: there Upload stays beside the machine, off the car.
// On a phone held sideways the words take more of the height: Upload ends higher there, and the hero starts nearer to the bar.
// An upright tablet has the wide picture in the lower half of a tall stage: the words in the middle stand halfway between it and the bar.
// The corner starts on the same line as the logo and the cards: 4.5% in, and in a window over 2400px as far in as `.stage-wrap`.
const CORNER = "inset-x-5 top-[max(8%,60px)] wide:inset-x-[max(4.5%,calc(50%-1200px+4.5vw))] wide:top-[max(12%,60px)]";
const PLACE = [
  "inset-x-5 top-[max(8%,60px)] text-center wide:top-[max(11%,min(60px,18.5%))] tablet:top-[20%]",
  "inset-x-5 top-[max(8%,60px)] wide:left-[min(62%,calc(50%+var(--stage,100svh)*0.213))] wide:right-[4.5%] wide:top-[35%] wide:-translate-y-1/2 wide:[@media(max-height:480px)]:top-[calc(48%-33px)] wide:[@media(max-height:480px)]:-translate-y-full",
  CORNER,
  CORNER,
  // the logo's middle is at one fifth of the height
  "inset-x-5 top-[calc(20%-var(--logo)/2)] text-center [--logo:min(max(46px,8vw),11.7vw)] wide:[--logo:min(6.6vw,11.7svh,104px)] tablet:top-[calc(25%-var(--logo)/2)]",
];

// The ball, the sheets and the claim form keep their distance from the window's edge, so one picture cannot fit all: the stills are made in
// seven shapes of window (scripts/landing-posters.mjs). The first that fits is shown: a phone held sideways, two wide ones, 16:9 (the plain
// file), a full-screen phone, a small phone or tablet, and else a phone with its browser's bars. Each gives way to the next one halfway
// between their two shapes, but a phone whose bar goes away has to stay with its picture.
const SHAPES = [
  ["-l", "(min-aspect-ratio: 19/10) and (max-height: 470px)"],
  ["-w", "(min-aspect-ratio: 101/50)"],
  ["-x", "(min-aspect-ratio: 93/50)"],
  ["", WIDE],
  ["-m", "(max-aspect-ratio: 1/2)"],
  ["-q", "(min-aspect-ratio: 13/20)"],
];
// Where the middle of each picture stands in the window, from the left and from the top: in the wide setting, then upright.
// These are the cameras' own numbers (0.5 + `shift` in bay/stage.ts).
const MIDDLE = [
  [0.542, 0.624, 0.546, 0.625],
  [0.47, 0.655, 0.48, 0.71],
  [0.674, 0.598, 0.542, 0.63],
  [0.39, 0.658, 0.524, 0.455],
  [0.5, 0.704, 0.5, 0.715],
];

/** Both files of a still: the plain one, and one for a screen with finer dots. A phone's are fine to begin with, so there it is 2 and 3 instead of 1 and 2. */
const files = (i: number, tail: string) => {
  const dots = /-[lmsq]/.test(tail) ? 2 : 1;
  return `/landing/bay-${i}${tail}.jpg ${dots}x, /landing/bay-${i}${tail}-hd.webp ${dots + 1}x`;
};

/** What stands in for the room while it is being built: the still picture of the stop the page is at. Another stop's fades in once it has come, and the one before it out. */
function StandIn({ stop, gone }: { stop: number; gone: boolean }) {
  const [asked, setAsked] = useState([stop]);
  const [come, setCome] = useState([0]); // the first one is part of the page: it shows while it loads
  if (!asked.includes(stop)) setAsked([...asked, stop]);
  return asked.map((i) => (
    <Still key={i} i={i} now={i === stop} onLoad={() => setCome((was) => (was.includes(i) ? was : [...was, i]))}
      className={`transition-[opacity,visibility] duration-700 ${gone ? "invisible" : ""} ${i === stop && come.includes(i) ? "" : "opacity-0"}`} />
  ));
}

/** A stop as a still picture, lying exactly where the live scene draws the same thing. `now`: it is wanted at once. */
function Still({ i, className = "", now = !i, onLoad }: { i: number; className?: string; now?: boolean; onLoad?: () => void }) {
  const [x, y, phoneX, phoneY] = MIDDLE[i];
  return (
    <picture className={`poster ${className}`} data-now={now ? "" : undefined} style={{ "--wide-x": x, "--wide-y": y, "--phone-x": phoneX, "--phone-y": phoneY } as React.CSSProperties}>
      {SHAPES.map(([tail, media]) => <source key={tail} media={media} srcSet={files(i, tail)} />)}
      <img src={`/landing/bay-${i}-s.jpg`} srcSet={files(i, "-s")} alt="" fetchPriority={now ? "high" : "auto"} loading={now ? "eager" : "lazy"} onLoad={onLoad} />
    </picture>
  );
}

/** A line in its pieces: it breaks between them, not inside one. They rise into place one after another, or `together` with the block they are in. */
function Pieces({ line, className, together = false }: { line: string[]; className: string; together?: boolean }) {
  return line.map((x, i) => (
    <Fragment key={i}>
      {i ? gap(line[i - 1]) : ""}
      <span data-bit={together ? undefined : ""} className={className}>{x}</span>
    </Fragment>
  ));
}

// lower where the window is lowest (a small phone held sideways, with its browser's bars), so that it stays off the car's roof
const STAGE_BUTTON = "btn-pill pointer-events-auto [@media(max-height:320px)]:h-9";

function HeroText({ c, cta, href }: { c: JourneyCopy; cta: string; href: string }) {
  // two lines on an upright phone, one line where there is the width for it
  const half = "block wide:inline";
  return (
    <>
      <h1 data-bit="" className="hero-line">
        <span className={half}>{c.h1[0]}</span>
        {gap(c.h1[0])}
        <span className={half}>{c.h1[1]}</span>
      </h1>
      <p data-bit="" className="hero-sub mt-2.5 text-balance text-mute wide:mt-[min(14px,1.8svh)]">{c.sub}</p>
      <div data-bit="" className="mt-4 wide:mt-[min(28px,3.4svh)]">
        <Link href={href} className={STAGE_BUTTON}>{cta}</Link>
      </div>
    </>
  );
}

function StepText({ n, word, line }: { n: number; word: string; line: string[] }) {
  return (
    <h2>
      <span data-bit="" className="kicker block">
        <span className="mr-[0.33em] text-mute">{n}</span>{" "}
        {word}
      </span>
      <span className="statement mt-1.5 block max-w-[12em] wide:mt-2.5"><Pieces line={line} className="inline-block" /></span>
    </h2>
  );
}

/** The ending: the logo, the last word, and the way in. Centred, with the finished car facing you under it. */
function EndText({ word, line, cta, href, oRef, live = false }: { word: string; line: string[]; cta: string; href: string; oRef?: React.Ref<SVGGElement>; /** the 3D room is drawing the logo: keep its place and its name, not its picture. It goes only once the room has faded in, or the word would be gone for a moment */ live?: boolean }) {
  return (
    <>
      <Wordmark className={`mx-auto block h-[var(--logo)] w-auto text-fg ${live ? "opacity-0 transition-opacity delay-700 duration-0" : ""}`} oRef={oRef} />
      <h2 data-bit="" className="kicker mt-5 flex items-center justify-center gap-2 wide:mt-[min(28px,3.4svh)]">
        <svg className="text-go" width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3.5 10.8l4.2 4.2 8.8-10" /></svg>
        {word}
      </h2>
      <p data-bit="" className="mt-2 text-balance font-display text-[21px] font-semibold leading-[1.3] wide:mt-[min(10px,1.2svh)] wide:text-[clamp(19px,4.3svh,28px)]"><Pieces line={line} className="block wide:inline-block" together /></p>
      <div data-bit="" className="mt-5 wide:mt-[min(24px,3svh)]">
        <Link href={href} className={STAGE_BUTTON}>{cta}</Link>
      </div>
    </>
  );
}
