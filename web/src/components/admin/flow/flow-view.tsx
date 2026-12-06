"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { STATIONS, STATION_LABEL, countStations, demoFlow, fmtIdle, lightOf, type FlowCase, type FlowData, type StationId, type WorkerNow } from "@/lib/admin/flow-place";
import type { Anchor, FlowScene } from "./scene";
import { AppleMark, CaseRow, DOT, GLOW, StationDetail, StepStrip, TEXT, WhoIcon } from "./explain";
import { STATION_INFO, WHO_SHORT } from "@/lib/admin/flow-place";

const POLL_MS = 5000;
/** the steps the Mac mini does (in Merimen) */
const WORKER_RUNS: StationId[] = ["create", "parts", "check"];
const DEMO_MS = 2600;
function Pill({ tone, n, label }: { tone: keyof typeof DOT; n: number; label: string }) {
  return (
    <span className="flex items-center gap-2 rounded-full border border-hair bg-panel px-3 py-1.5 text-[13px] font-medium text-fg">
      <span className={`h-2.5 w-2.5 rounded-full ${DOT[tone]}`} aria-hidden="true" />
      <span className="num text-[15px] font-semibold">{n}</span>{label}
    </span>
  );
}

/** One dial of the Mac mini card: a name, the number, and a bar. A number the worker has not sent is a dash, never a zero. */
function Meter({ name, value, pct }: { name: string; value: string | null; pct: number | null }) {
  const tone = pct === null ? "bg-hair2" : pct > 85 ? "bg-[#e5352b]" : pct > 65 ? "bg-[#f59e0b]" : "bg-ice";
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[13px] font-medium text-mute">{name}</span>
        <span className="num whitespace-nowrap text-[15px] font-semibold text-fg sm:text-[17px]">{value ?? "–"}</span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-hair" role="img" aria-label={`${name}: ${value ?? "not reported"}`}>
        <div className={`h-full rounded-full transition-[width] duration-700 ${tone}`} style={{ width: `${Math.max(0, Math.min(100, pct ?? 0))}%` }} />
      </div>
    </div>
  );
}

function MacMini({ w, picked, onPick }: { w: WorkerNow; picked: boolean; onPick: () => void }) {
  const mem = w.memUsedGb !== null && w.memTotalGb ? (w.memUsedGb / w.memTotalGb) * 100 : null;
  const disk = w.diskUsedGb !== null && w.diskTotalGb ? (w.diskUsedGb / w.diskTotalGb) * 100 : null;
  const slots = w.slots ?? 0, shownSlots = Math.min(Math.max(slots, w.busy), 24);
  const unknown = w.online && w.cpu === null && w.gpu === null && mem === null;
  return (
    <section className="rounded-2xl border border-hair bg-panel p-4" aria-label="Mac mini">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button type="button" onClick={onPick} aria-pressed={picked} className="flex items-center gap-2 text-[15px] font-semibold text-fg hover:underline">
          <AppleMark size={17} className="-mt-0.5" />Mac mini
        </button>
        <span className="text-[13px] font-medium text-mute" title={w.id ? `Worker: ${w.id}` : undefined}>{[w.chip, w.cores ? `${w.cores} cores` : null, w.memTotalGb ? `${Math.round(w.memTotalGb)} GB` : null].filter(Boolean).join(" · ") || "the worker"}</span>
        <span className={`ml-auto text-[13px] font-semibold ${w.online ? TEXT.run : TEXT.stop}`}>{w.online ? "Online" : w.seenAgoSec === null ? "Never reported" : `Offline for ${fmtIdle(w.seenAgoSec / 60)}`}</span>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-x-6 gap-y-4 lg:grid-cols-5">
        <Meter name="CPU" value={w.cpu === null ? null : `${Math.round(w.cpu)}%`} pct={w.cpu} />
        <Meter name="GPU" value={w.gpu === null ? null : `${Math.round(w.gpu)}%`} pct={w.gpu} />
        <Meter name="Memory" value={w.memUsedGb === null ? null : `${w.memUsedGb.toFixed(1)}${w.memTotalGb ? ` / ${Math.round(w.memTotalGb)}` : ""} GB`} pct={mem} />
        <Meter name="Storage" value={w.diskUsedGb === null ? null : `${Math.round(w.diskUsedGb)}${w.diskTotalGb ? ` / ${Math.round(w.diskTotalGb)}` : ""} GB`} pct={disk} />
        <div className="min-w-0">
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-[13px] font-medium text-mute">Cases at once</span>
            <span className="num text-[17px] font-semibold text-fg">{w.busy}{w.slots === null ? "" : ` of ${w.slots}`}<span className="ml-1.5 hidden text-[13px] font-medium text-mute sm:inline">{w.slots === null ? "running" : "in use"}</span></span>
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1" role="img" aria-label={w.slots === null ? `${w.busy} working` : `${w.busy} of ${w.slots} working`}>
            {shownSlots ? Array.from({ length: shownSlots }, (_, k) => <span key={k} className={`h-2 w-5 rounded-full ${k < w.busy ? "bg-[#12a150]" : "bg-hair"}`} />) : <span className="h-2 w-full rounded-full bg-hair" />}
          </div>
        </div>
      </div>
      {w.online ? null : <p className="mt-3 text-[13px] font-medium leading-snug text-[#c22a21]">Offline: cars at steps 3, 5 and 6 cannot move.</p>}
      {unknown ? <p className="mt-3 text-[13px] font-medium text-mute">CPU, GPU and memory show once the worker on the Mac mini is updated.</p> : null}
    </section>
  );
}

export function FlowView({ initial, internal, demoFirst, still }: { initial: FlowData; internal: boolean; demoFirst?: boolean; still?: boolean }) {
  const [live, setLive] = useState(initial);
  const [demo, setDemo] = useState(!!demoFirst);
  const [tick, setTick] = useState(demoFirst ? 9 : 0);
  const [lost, setLost] = useState(false); // the last refresh did not come back
  const [picked, setPicked] = useState<StationId | "worker" | null>(null);
  const [no3d, setNo3d] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<FlowScene | null>(null);
  const tags = useRef<Partial<Record<StationId | "worker", HTMLElement | null>>>({});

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
        const s = new FlowScene(canvas.current, { still: still || window.matchMedia("(prefers-reduced-motion: reduce)").matches });
        scene.current = s;
        // every frame: each name tag follows its machine, and never leaves the picture
        s.onFrame = (anchors: Anchor[]) => {
          const W = canvas.current?.clientWidth ?? 0;
          // tags beside the line (tall screens) must not sit on each other: walk up the line and push each one clear of the one below
          let floor = Infinity;
          for (const a of anchors) {
            const el = tags.current[a.id]; if (!el) continue;
            const w = el.offsetWidth, h = el.offsetHeight;
            const x = Math.max(4, Math.min(W - w - 4, a.below ? (a.side ? a.x - w / 2 : a.x) : a.side ? a.x : a.left ? a.x - w + 22 : a.x - (a.id === "ready" && !a.side ? 22 : w / 2)));
            const H = canvas.current?.clientHeight ?? 0;
            let y = a.below ? Math.max(4, Math.min(H - h - 4, a.y)) : Math.max(4, a.side ? a.y - h / 2 : a.y - h);
            if (a.side && !a.below && !a.off) { y = Math.max(4, Math.min(y, floor - h - 4)); floor = y; }
            el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
            el.style.opacity = a.off ? "0" : "1"; el.style.visibility = a.off ? "hidden" : "visible"; // hidden: a tag out of the picture is not a Tab stop either
          }
        };
        await s.load();
        if (dead) { s.dispose(); return; }
        obs = new ResizeObserver(() => s.resize()); obs.observe(canvas.current);
        io = new IntersectionObserver(([e]) => (e.isIntersecting && !document.hidden ? s.start() : s.stop())); io.observe(canvas.current);
        document.addEventListener("visibilitychange", onVis);
        s.update(dataRef.current.cases, dataRef.current.doneToday); s.setWorker(dataRef.current.worker); s.setFocus(pickedRef.current); s.start();
        Object.assign(window, { __flowReady: true, __flow: s, __flowTick: setTick, __flowPick: setPicked }); // for filming and the e2e check
      } catch { scene.current?.dispose(); scene.current = null; if (!dead) setNo3d(true); }
    })();
    return () => { dead = true; obs?.disconnect(); io?.disconnect(); document.removeEventListener("visibilitychange", onVis); scene.current?.dispose(); scene.current = null;
      for (const k of ["__flowReady", "__flow", "__flowTick", "__flowPick"]) delete (window as unknown as Record<string, unknown>)[k]; };
  }, [still]);

  const pickedRef = useRef<StationId | "worker" | null>(null); // what was picked while the models were still loading
  const first = useRef(true); // the server already gave this page its first data
  const dataRef = useRef(data);
  useEffect(() => { dataRef.current = data; scene.current?.update(data.cases, data.doneToday); scene.current?.setWorker(data.worker); }, [data]);
  useEffect(() => { pickedRef.current = picked; scene.current?.setFocus(picked); if (picked) { setZoomed(false); setAway(false); } }, [picked]);

  // live: ask the server every few seconds; demo: the pretend shift moves on by itself
  useEffect(() => {
    const wasFirst = first.current; first.current = false;
    if (demo && still) return; // a frozen page (screenshots, filming) is moved from outside
    if (demo) { const t = setInterval(() => setTick((n) => (n >= 46 ? 0 : n + 1)), DEMO_MS); return () => clearInterval(t); }
    let stop = false, asking = false;
    const pull = async () => {
      if (document.hidden || asking) return; // one request at a time: a slow answer is waited for, never raced by the next one
      asking = true;
      try {
        const r = await fetch(`/api/admin/flow${internal ? "?internal=1" : ""}`, { cache: "no-store" });
        if (!r.ok) throw new Error(String(r.status));
        const d = (await r.json()) as FlowData;
        if (!stop) { setLive(d); setLost(false); }
      } catch { if (!stop) setLost(true); } finally { asking = false; }
    };
    const t = setInterval(pull, POLL_MS);
    const onShow = () => { if (!document.hidden) void pull(); }; // back on the tab: fresh numbers at once
    document.addEventListener("visibilitychange", onShow);
    if (!wasFirst) void pull(); // back from demo to live
    return () => { stop = true; clearInterval(t); document.removeEventListener("visibilitychange", onShow); };
  }, [demo, internal, still]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);

  // drag moves the picture, the wheel and the buttons zoom it
  const drag = useRef<{ x: number; y: number } | null>(null);
  const [zoomed, setZoomed] = useState(false);
  const [away, setAway] = useState(false); // zoomed OR dragged at full size: Reset is offered either way
  const zoom = (f: number, px?: number, py?: number) => { const s = scene.current; if (!s) return; if (f === 0) s.resetView(); else s.zoomBy(f, px, py); setZoomed(s.zoom > 1.001); setAway(s.changed); };
  // the wheel zooms the picture where the pointer is (a listener that may stop the page from scrolling under it)
  useEffect(() => {
    const el = canvas.current; if (!el || no3d) return;
    const onWheel = (e: WheelEvent) => { e.preventDefault(); const r = el.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX - r.left, e.clientY - r.top); };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [no3d]); // eslint-disable-line react-hooks/exhaustive-deps
  const ago = Math.max(0, Math.round((now - new Date(data.at).getTime()) / 1000));
  const head = demo ? { tone: "wait" as const, text: "Demo: pretend cases, not real ones" }
    : lost ? { tone: "stop" as const, text: `Not updating (last ${ago} s ago)` }
    : !data.worker.online ? { tone: "stop" as const, text: data.worker.seenAgoSec === null ? "The Mac mini has never reported" : `Mac mini offline for ${fmtIdle(data.worker.seenAgoSec / 60)}` }
    : { tone: "run" as const, text: "Live" };

  // the state chip (Live / Demo / Not updating) sits beside the page title, which the page shell draws
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setSlot(document.getElementById("flow-status")), []);
  const order = { stop: 0, wait: 1, run: 2, done: 3 } as const;
  const shown: FlowCase[] = (picked ? data.cases.filter((c) => (picked === "worker" ? WORKER_RUNS.includes(c.station) && c.state !== "done" : c.station === picked)) : open.filter((c) => c.state !== "run")).slice().sort((a, b) => order[a.state] - order[b.state] || b.idleMin - a.idleMin);
  const tall = "h-[820px] sm:h-[520px] lg:h-[640px]";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {slot ? createPortal(
        <span className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-[13px] font-semibold ${head.tone === "run" ? "bg-gotint" : head.tone === "wait" ? "bg-ambertint" : "bg-[#fde8e6]"} ${TEXT[head.tone]}`} role="status">
          <span className={`h-2.5 w-2.5 rounded-full ${DOT[head.tone]} ${head.tone === "run" ? "animate-pulse" : ""}`} aria-hidden="true" />{head.text}
        </span>,
          slot) : null}
        <Pill tone="run" n={sum.run} label="moving" />
        <Pill tone="wait" n={sum.wait} label="waiting for user" />
        <Pill tone="stop" n={sum.stop} label="stuck" />
        <Pill tone="done" n={counts[6].total} label="finished in 24 h" />
        <button type="button" onClick={() => { setDemo((d) => !d); setTick(0); setPicked(null); }} aria-pressed={demo}
          className={`ml-auto h-9 rounded-full border px-4 text-[13px] font-medium ${demo ? "border-ice bg-ice text-onice" : "border-hair bg-panel text-fg hover:bg-panel2"}`}>
          {demo ? "Back to live" : "Play demo"}
        </button>
      </div>

      {data.openTotal > open.length ? <p className="rounded-xl bg-ambertint px-3 py-2 text-[13px] font-medium text-[#a15c00]" role="status">Showing the newest {open.length} of {data.openTotal} open cases. The older ones are not on the line.</p> : null}
      <div className={`relative overflow-hidden rounded-2xl border border-hair bg-gradient-to-b from-white to-[#eef1f5] ${no3d ? "" : tall}`}>
        {no3d ? null : (
          <canvas ref={canvas} className="absolute inset-0 h-full w-full cursor-grab active:cursor-grabbing" aria-hidden="true"
            style={{ touchAction: zoomed ? "none" : "pan-y" }} // a finger scrolls the page until the picture is zoomed in; then it moves the picture
            onPointerDown={(e) => { if (e.pointerType !== "mouse" && !zoomed) return; drag.current = { x: e.clientX, y: e.clientY }; e.currentTarget.setPointerCapture(e.pointerId); }}
            onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}
            onPointerMove={(e) => { const d = drag.current; if (!d) return; scene.current?.panBy(e.clientX - d.x, e.clientY - d.y); drag.current = { x: e.clientX, y: e.clientY }; setAway(scene.current?.changed ?? false); }} />
        )}
        {no3d ? null : (
          <div className="absolute right-3 top-3 sm:bottom-3 sm:top-auto flex items-center gap-1 rounded-full bg-panel/90 p-1 shadow-sm" role="group" aria-label="Zoom">
            {away ? <button type="button" onClick={() => zoom(0)} className="h-8 rounded-full px-3 text-[12px] font-semibold text-fg hover:bg-panel2">Reset</button> : null}
            <button type="button" onClick={() => zoom(1 / 1.5)} disabled={!zoomed} aria-label="Zoom out" className="grid h-8 w-8 place-items-center rounded-full text-[18px] font-semibold leading-none text-fg hover:bg-panel2 disabled:text-hair2">−</button>
            <button type="button" onClick={() => zoom(1.5)} aria-label="Zoom in" className="grid h-8 w-8 place-items-center rounded-full text-[18px] font-semibold leading-none text-fg hover:bg-panel2">+</button>
          </div>
        )}
        <ol className={no3d ? "grid grid-cols-2 gap-2 p-3 sm:grid-cols-4 lg:grid-cols-7" : "contents"} aria-label="Stations of the line">
          {STATIONS.map((id, i) => {
            const c = counts[i], light = id === "ready" ? (c.total ? "done" : "idle") : lightOf(c);
            const line = id === "ready" ? `${c.total} finished` : c.stop ? `${c.stop} stuck` : c.total ? `${c.total} ${c.total === 1 ? "car" : "cars"}` : "no car";
            return (
              <li key={id} className={no3d ? "" : "contents"}>
                <button type="button" ref={(el) => { tags.current[id] = el; }} onClick={() => setPicked((p) => (p === id ? null : id))} aria-pressed={picked === id}
                  className={`${no3d ? "w-full" : "absolute left-0 top-0 will-change-transform transition-opacity"} whitespace-nowrap rounded-xl border bg-panel/95 px-2.5 py-1.5 text-left transition-colors hover:bg-panel ${GLOW[light]} ${picked === id ? "outline outline-2 outline-offset-2 outline-ice" : ""}`}>
                  <span className="flex items-center gap-1.5 text-[12px] font-semibold leading-tight text-fg sm:text-[13px]">
                    {i + 1}. {STATION_LABEL[id].name}
                  </span>
                  <span className={`flex items-center gap-1 text-[11px] font-medium leading-tight sm:text-[12px] ${TEXT[light]}`}><span className="flex items-center gap-1 text-mute"><WhoIcon who={STATION_INFO[id].who} size={11} />{STATION_INFO[id].who === "worker" || STATION_INFO[id].who === "ai" ? null : WHO_SHORT[STATION_INFO[id].who]} ·</span>{line}</span>
                </button>
              </li>
            );
          })}
        </ol>
        {no3d ? null : (
          <button type="button" ref={(el) => { tags.current.worker = el; }} onClick={() => setPicked((p) => (p === "worker" ? null : "worker"))} aria-pressed={picked === "worker"}
            className={`absolute left-0 top-0 whitespace-nowrap rounded-xl border bg-fg px-2.5 py-1.5 text-left will-change-transform ${GLOW[data.worker.online ? "run" : "stop"]} ${picked === "worker" ? "outline outline-2 outline-offset-2 outline-ice" : ""}`}>
            <span className="flex items-center gap-1.5 text-[12px] font-semibold leading-tight text-white sm:text-[13px]">
              <AppleMark size={13} className="-mt-px" />Mac mini
            </span>
            <span className={`block text-[11px] font-medium leading-tight sm:text-[12px] ${data.worker.online ? "text-white/70" : "text-[#ff8f86]"}`}>
              {data.worker.online ? <><span className="hidden sm:inline">does steps 3, 5, 6 · </span>online</> : data.worker.seenAgoSec === null ? "never reported" : `offline for ${fmtIdle(data.worker.seenAgoSec / 60)}`}
            </span>
          </button>
        )}
      </div>

      <MacMini w={data.worker} picked={picked === "worker"} onPick={() => setPicked((p) => (p === "worker" ? null : "worker"))} />
      <StepStrip counts={counts} cases={data.cases} picked={picked} onPick={(id) => setPicked((p) => (p === id ? null : id))} />
      {picked && picked !== "worker" ? <StationDetail id={picked} count={counts[STATIONS.indexOf(picked)]} cases={shown} onClose={() => setPicked(null)} /> : null}
      {picked && picked !== "worker" ? null : (
        <section className="rounded-2xl border border-hair bg-panel">
          <h2 className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-hair px-4 py-3 text-[15px] font-semibold text-fg">
            <span>{picked === "worker" ? "Cases the Mac mini is working on" : "Cars that are not moving"} <span className="num ml-1 font-medium text-mute">{shown.length}</span></span>
            <span className="text-[13px] font-medium text-mute">{picked === "worker" ? <button type="button" onClick={() => setPicked(null)} className="text-link hover:underline">Show all</button> : null}</span>
          </h2>
          <ul className="max-h-[420px] divide-y divide-hair overflow-y-auto">
            {shown.length ? shown.map((c) => <CaseRow key={c.id} c={c} jobs />) : <li className="px-4 py-6 text-center text-[14px] font-medium text-[#0b7a3b]">{picked === "worker" ? "No case with the Mac mini right now" : "Every car is moving. Nothing is stuck or waiting."}</li>}
          </ul>
        </section>
      )}
    </div>
  );
}
