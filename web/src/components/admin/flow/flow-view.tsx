"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { STATIONS, STATION_LABEL, countStations, demoFlow, fmtIdle, lightOf, type FlowCase, type FlowData, type StationId } from "@/lib/admin/flow-place";
import type { Anchor, FlowScene, Layout } from "./scene";

const POLL_MS = 5000;
const DEMO_MS = 2600;
const DOT = { run: "bg-[#12a150]", wait: "bg-[#f59e0b]", stop: "bg-[#e5352b]", idle: "bg-hair2", done: "bg-[#12a150]" } as const;
const TEXT = { run: "text-[#0b7a3b]", wait: "text-[#a15c00]", stop: "text-[#c22a21]", idle: "text-mute", done: "text-[#0b7a3b]" } as const;

function Pill({ tone, n, label }: { tone: keyof typeof DOT; n: number; label: string }) {
  return (
    <span className="flex items-center gap-2 rounded-full border border-hair bg-panel px-3 py-1.5 text-[13px] font-medium text-fg">
      <span className={`h-2.5 w-2.5 rounded-full ${DOT[tone]}`} aria-hidden="true" />
      <span className="num text-[15px] font-semibold">{n}</span>{label}
    </span>
  );
}

export function FlowView({ initial, layout, internal, demoFirst, still }: { initial: FlowData; layout: Layout; internal: boolean; demoFirst?: boolean; still?: boolean }) {
  const [live, setLive] = useState(initial);
  const [demo, setDemo] = useState(!!demoFirst);
  const [tick, setTick] = useState(demoFirst ? 9 : 0);
  const [lost, setLost] = useState(false); // the last refresh did not come back
  const [picked, setPicked] = useState<StationId | null>(null);
  const [no3d, setNo3d] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<FlowScene | null>(null);
  const tags = useRef<Partial<Record<StationId, HTMLButtonElement | null>>>({});

  const data = useMemo(() => (demo ? demoFlow(tick) : live), [demo, tick, live]);
  const counts = useMemo(() => countStations(data.cases, data.doneToday), [data]);
  const open = data.cases.filter((c) => c.state !== "done");
  const sum = { run: open.filter((c) => c.state === "run").length, wait: open.filter((c) => c.state === "wait").length, stop: open.filter((c) => c.state === "stop").length };

  // the 3D floor: loaded once, in the browser only
  useEffect(() => {
    let dead = false, obs: ResizeObserver | null = null, io: IntersectionObserver | null = null;
    const onVis = () => { if (document.hidden) scene.current?.stop(); else scene.current?.start(); };
    (async () => {
      try {
        const { FlowScene } = await import("./scene");
        if (dead || !canvas.current) return;
        const s = new FlowScene(canvas.current, layout, { still: still || window.matchMedia("(prefers-reduced-motion: reduce)").matches });
        scene.current = s;
        // every frame: each name tag follows its machine, and never leaves the picture
        s.onFrame = (anchors: Anchor[]) => {
          const W = canvas.current?.clientWidth ?? 0;
          for (const a of anchors) {
            const el = tags.current[a.id]; if (!el) continue;
            const w = el.offsetWidth, h = el.offsetHeight;
            const x = Math.max(4, Math.min(W - w - 4, a.side ? a.x : a.x - w / 2)), y = Math.max(4, a.side ? a.y - h / 2 : a.y - h);
            el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
          }
        };
        await s.load();
        if (dead) { s.dispose(); return; }
        obs = new ResizeObserver(() => s.resize()); obs.observe(canvas.current);
        io = new IntersectionObserver(([e]) => (e.isIntersecting && !document.hidden ? s.start() : s.stop())); io.observe(canvas.current);
        document.addEventListener("visibilitychange", onVis);
        s.update(dataRef.current.cases, dataRef.current.doneToday); s.start();
        (window as unknown as { __flowReady?: boolean }).__flowReady = true;
      } catch { if (!dead) setNo3d(true); }
    })();
    return () => { dead = true; obs?.disconnect(); io?.disconnect(); document.removeEventListener("visibilitychange", onVis); scene.current?.dispose(); scene.current = null; };
  }, [layout, still]);

  const dataRef = useRef(data);
  useEffect(() => { dataRef.current = data; scene.current?.update(data.cases, data.doneToday); }, [data]);

  // live: ask the server every few seconds; demo: the pretend shift moves on by itself
  useEffect(() => {
    if (demo) { const t = setInterval(() => setTick((n) => (n >= 46 ? 0 : n + 1)), DEMO_MS); return () => clearInterval(t); }
    let stop = false;
    const pull = async () => {
      if (document.hidden) return;
      try {
        const r = await fetch(`/api/admin/flow${internal ? "?internal=1" : ""}`, { cache: "no-store" });
        if (!r.ok) throw new Error(String(r.status));
        const d = (await r.json()) as FlowData;
        if (!stop) { setLive(d); setLost(false); }
      } catch { if (!stop) setLost(true); }
    };
    const t = setInterval(pull, POLL_MS);
    return () => { stop = true; clearInterval(t); };
  }, [demo, internal]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);

  // drag sideways to look around
  const drag = useRef<number | null>(null);
  const ago = Math.max(0, Math.round((now - new Date(data.at).getTime()) / 1000));
  const head = demo ? { tone: "wait" as const, text: "Demo: pretend cases, not real ones" }
    : lost ? { tone: "stop" as const, text: `Not updating (last ${ago} s ago)` }
    : !data.worker.online ? { tone: "stop" as const, text: data.worker.seenAgoSec === null ? "Worker has never reported" : `Worker offline for ${fmtIdle(data.worker.seenAgoSec / 60)}` }
    : { tone: "run" as const, text: "Live" };

  const order = { stop: 0, wait: 1, run: 2, done: 3 } as const;
  const shown: FlowCase[] = (picked ? data.cases.filter((c) => c.station === picked) : open.filter((c) => c.state !== "run")).slice().sort((a, b) => order[a.state] - order[b.state] || b.idleMin - a.idleMin);
  const tall = layout === "loop" ? "h-[440px] sm:h-[520px]" : "h-[560px] sm:h-[460px] lg:h-[500px]";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-[13px] font-semibold ${head.tone === "run" ? "bg-gotint" : head.tone === "wait" ? "bg-ambertint" : "bg-[#fde8e6]"} ${TEXT[head.tone]}`} role="status">
          <span className={`h-2.5 w-2.5 rounded-full ${DOT[head.tone]} ${head.tone === "run" ? "animate-pulse" : ""}`} aria-hidden="true" />{head.text}
        </span>
        <Pill tone="run" n={sum.run} label="working" />
        <Pill tone="wait" n={sum.wait} label="waiting for user" />
        <Pill tone="stop" n={sum.stop} label="stuck" />
        <Pill tone="done" n={counts[6].total} label="ready today" />
        <button type="button" onClick={() => { setDemo((d) => !d); setTick(0); setPicked(null); }} aria-pressed={demo}
          className={`ml-auto h-9 rounded-full border px-4 text-[13px] font-medium ${demo ? "border-ice bg-ice text-onice" : "border-hair bg-panel text-fg hover:bg-panel2"}`}>
          {demo ? "Back to live" : "Play demo"}
        </button>
      </div>

      <div className={`relative overflow-hidden rounded-2xl border border-hair bg-gradient-to-b from-white to-[#eef1f5] ${no3d ? "" : tall}`}>
        {no3d ? null : (
          <canvas ref={canvas} className="absolute inset-0 h-full w-full touch-pan-y cursor-grab active:cursor-grabbing" aria-hidden="true"
            onPointerDown={(e) => { drag.current = e.clientX; }} onPointerUp={() => { drag.current = null; }} onPointerLeave={() => { drag.current = null; }}
            onPointerMove={(e) => { if (drag.current !== null && e.buttons) { scene.current?.turn((drag.current - e.clientX) * 0.005); drag.current = e.clientX; } }} />
        )}
        <ol className={no3d ? "grid grid-cols-2 gap-2 p-3 sm:grid-cols-4 lg:grid-cols-7" : "contents"} aria-label="Stations of the line">
          {STATIONS.map((id, i) => {
            const c = counts[i], light = id === "ready" ? (c.total ? "done" : "idle") : lightOf(c);
            const line = id === "ready" ? `${c.total} today` : c.stop ? `${c.stop} stuck` : c.total ? `${c.total} here` : "empty";
            return (
              <li key={id} className={no3d ? "" : "contents"}>
                <button type="button" ref={(el) => { tags.current[id] = el; }} onClick={() => setPicked((p) => (p === id ? null : id))} aria-pressed={picked === id}
                  className={`${no3d ? "w-full" : "absolute left-0 top-0 will-change-transform"} whitespace-nowrap rounded-xl border bg-panel/95 px-2.5 py-1.5 text-left shadow-[0_6px_16px_-8px_rgb(0_0_0/0.25)] transition-colors hover:bg-panel ${picked === id ? "border-ice ring-2 ring-ice" : "border-hair"}`}>
                  <span className="flex items-center gap-1.5 text-[12px] font-semibold leading-tight text-fg sm:text-[13px]">
                    <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[light]} ${light === "stop" ? "animate-pulse" : ""}`} aria-hidden="true" />{i + 1}. {STATION_LABEL[id].name}
                  </span>
                  <span className={`block pl-3.5 text-[11px] font-medium leading-tight sm:text-[12px] ${TEXT[light]}`}>{line}</span>
                </button>
              </li>
            );
          })}
        </ol>
        {no3d ? null : (
          <p className="pointer-events-none absolute bottom-2.5 left-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] font-medium text-mute">
            <span className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${DOT.run}`} />Working</span>
            <span className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${DOT.wait}`} />Waiting for user</span>
            <span className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${DOT.stop}`} />Stuck</span>
            <span>1 box = 1 case</span>
          </p>
        )}
      </div>

      <section className="rounded-2xl border border-hair bg-panel">
        <h2 className="flex items-center justify-between gap-3 border-b border-hair px-4 py-3 text-[15px] font-semibold text-fg">
          <span>{picked ? `${STATIONS.indexOf(picked) + 1}. ${STATION_LABEL[picked].name}` : "Needs attention"} <span className="num ml-1 font-medium text-mute">{shown.length}</span></span>
          {picked ? <button type="button" onClick={() => setPicked(null)} className="text-[13px] font-medium text-link hover:underline">Show all stations</button> : null}
        </h2>
        <ul className="max-h-[300px] divide-y divide-hair overflow-y-auto">
          {shown.length ? shown.map((c) => (
            <li key={c.id} className="grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-0.5 px-4 py-2.5 text-[14px]">
              <span className={`h-2.5 w-2.5 rounded-full ${DOT[c.state]}`} aria-hidden="true" />
              <span className="min-w-0">
                <span className="num font-semibold text-fg">{c.plate}</span>
                {c.carModel ? <span className="ml-2 text-mute">{c.carModel}</span> : null}
                <span className={`block truncate text-[13px] ${TEXT[c.state]}`}>
                  {c.state === "stop" ? "Stuck" : c.state === "wait" ? "Waiting" : c.state === "done" ? "Ready" : "Working"} at {STATION_LABEL[c.station].name}{c.why ? `: ${c.why}` : ""}
                </span>
              </span>
              <span className="num text-right text-[13px] text-mute">{c.state === "done" ? "" : fmtIdle(c.idleMin)}</span>
            </li>
          )) : <li className="px-4 py-6 text-center text-[14px] font-medium text-[#0b7a3b]">{picked ? "No case at this station" : "Nothing is stuck or waiting"}</li>}
        </ul>
      </section>
    </div>
  );
}
