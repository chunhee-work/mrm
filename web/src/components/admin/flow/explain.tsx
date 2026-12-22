// The words around the 3D line: what each station does, who does it, and what every case there is doing right now.
// Written for somebody who has never seen the page (owner 2026-12-05: "a first time user saw it can be understand it").
import type { ReactNode } from "react";
import { STATIONS, STATION_INFO, STATION_LABEL, WHO_LABEL, WHO_SHORT, fmtIdle, jobsOf, lightOf, type FlowCase, type StationCount, type StationId, type Who } from "@/lib/admin/flow-place";

export const DOT = { run: "bg-[#12a150]", wait: "bg-[#f59e0b]", stop: "bg-[#e5352b]", idle: "bg-hair2", done: "bg-[#12a150]" } as const;
export const TEXT = { run: "text-[#0b7a3b]", wait: "text-[#a15c00]", stop: "text-[#c22a21]", idle: "text-mute", done: "text-[#0b7a3b]" } as const;
/** the state in one word beside the colour, so it does not rest on colour alone */
export const STATE_WORD = { run: "Working", wait: "Waiting for the user", stop: "Stuck", idle: "", done: "" } as const;
/** the state of a box as its outline: a coloured edge with a soft glow of the same colour (owner 2026-12-05: the outline, not a dot) */
export const GLOW = {
  run: "border-[#12a150] shadow-[0_0_0_1px_#12a150,0_0_18px_-2px_rgb(18_161_80/0.55)]",
  done: "border-[#12a150] shadow-[0_0_0_1px_#12a150,0_0_18px_-2px_rgb(18_161_80/0.55)]",
  wait: "border-[#f59e0b] shadow-[0_0_0_1px_#f59e0b,0_0_18px_-2px_rgb(245_158_11/0.6)]",
  stop: "border-[#e5352b] shadow-[0_0_0_1px_#e5352b,0_0_20px_-1px_rgb(229_53_43/0.6)]",
  idle: "border-hair shadow-[0_6px_16px_-8px_rgb(0_0_0/0.25)]",
} as const;
const TINT = { run: "bg-gotint", wait: "bg-ambertint", stop: "bg-[#fde8e6]", idle: "bg-panel2", done: "bg-gotint" } as const;

function Svg({ children, size = 16 }: { children: ReactNode; size?: number }) {
  return <svg className="shrink-0" width={size} height={size} viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">{children}</svg>;
}
/** The Mac mini is an Apple machine: its mark says so at a glance (owner 2026-12-05). */
export function AppleMark({ size = 16, className = "" }: { size?: number; className?: string }) {
  return (
    <svg className={`shrink-0 ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701" />
    </svg>
  );
}
/** The mark of the agent that works on the Mac mini (owner's picture, 2026-12-06): shown next to the Apple mark in place of the words "Mac mini". */
export function ClaudeMark({ size = 14, className = "" }: { size?: number; className?: string }) {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src="/factory/claude-mark.png" alt="" aria-hidden="true" width={size} height={size} className={`shrink-0 ${className}`} />;
}
/** who does the work of a station: a person at the website, the AI, the Mac mini, or a person in Merimen */
export function WhoIcon({ who, size = 16 }: { who: Who; size?: number }) {
  if (who === "user") return <Svg size={size}><circle cx="9" cy="5.75" r="3" /><path d="M3 15.75c0-3.2 2.5-5.25 6-5.25s6 2.05 6 5.25" /></Svg>;
  // the documents are read by a model called over its API: a small "API" plate says so (owner 2026-12-06), no word beside it
  if (who === "ai") return <svg className="shrink-0" height={size + 3} width={(size + 3) * 1.9} viewBox="0 0 30.4 16" role="img" aria-label="API"><rect x="0.9" y="0.9" width="28.6" height="14.2" rx="4.2" fill="none" stroke="currentColor" strokeWidth="1.6" /><text x="15.2" y="11.7" textAnchor="middle" fontSize="9.6" fontWeight="800" letterSpacing="0.6" fill="currentColor" fontFamily="inherit">API</text></svg>;
  if (who === "worker") return <span className="inline-flex items-center gap-1"><AppleMark size={size} /><ClaudeMark size={size} /><span className="sr-only">Mac mini</span></span>;
  return <Svg size={size}><circle cx="9" cy="5.75" r="3" /><path d="M3 15.75c0-3.2 2.5-5.25 6-5.25" /><path d="M10.75 13.25l2 2 3.5-4" /></Svg>;
}
const WHO_CHIP: Record<Who, string> = { user: "bg-[#e8f1ff] text-[#0b4fb3]", ai: "bg-[#f1eaff] text-[#5b2bb5]", worker: "bg-fg text-white", person: "bg-gotint text-[#0b7a3b]" };
export function WhoChip({ who, long }: { who: Who; long?: boolean }) {
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-[12px] font-semibold ${WHO_CHIP[who]}`}><WhoIcon who={who} size={13} />{who === "worker" ? (long ? "inside Merimen" : null) : who === "ai" ? null : long ? WHO_LABEL[who] : WHO_SHORT[who]}</span>;
}

const Plate = ({ c }: { c: Pick<FlowCase, "plate" | "state"> }) => (
  <span className="num inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border border-hair bg-panel px-1.5 py-0.5 text-[12px] font-semibold text-fg">
    <span className={`h-2 w-2 rounded-full ${DOT[c.state]}`} aria-hidden="true" />{c.plate}
  </span>
);

/** The seven steps as a strip under the line: number, name, who does it, one sentence, and the cars standing there now. */
export function StepStrip({ counts, cases, picked, onPick }: { counts: StationCount[]; cases: FlowCase[]; picked: StationId | "worker" | null; onPick: (id: StationId) => void }) {
  return (
    <ol className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7" aria-label="The seven steps of a case">
      {STATIONS.map((id, i) => {
        const info = STATION_INFO[id], c = counts[i], light = id === "ready" ? (c.total ? "done" : "idle") : lightOf(c);
        const here = cases.filter((k) => k.station === id && k.state !== "done").sort((a, b) => Number(b.state === "stop") - Number(a.state === "stop"));
        const on = picked === id;
        return (
          <li key={id} className="min-w-0">
            <button type="button" onClick={() => onPick(id)} aria-pressed={on}
              className={`flex h-full w-full flex-col gap-2 rounded-2xl border bg-panel p-3 text-left transition-colors hover:bg-panel2 ${GLOW[light]} ${on ? "outline outline-2 outline-offset-2 outline-ice" : ""}`}>
              <span className="flex flex-wrap items-center gap-2">
                <span className="num grid h-6 w-6 shrink-0 place-items-center rounded-full bg-panel2 text-[13px] font-bold text-fg">{i + 1}</span>
                <span className="min-w-0 flex-1 text-[14px] font-semibold leading-tight text-fg">{STATION_LABEL[id].name}</span>
                <span className="xl:basis-full"><WhoChip who={info.who} /></span>
              </span>
              <span className="text-[13px] leading-snug text-mute">{info.what}</span>
              <span className="mt-auto flex flex-wrap items-center gap-1 pt-1">
                {id === "ready" ? <span className={`text-[12px] font-semibold ${TEXT[light]}`}>{c.total} finished in 24 h</span>
                  : here.length ? <><span className={`w-full text-[12px] font-semibold ${TEXT[light]}`}>{STATE_WORD[light]}</span>{here.slice(0, 3).map((k) => <Plate key={k.id} c={k} />)}{here.length > 3 ? <span className="text-[12px] font-semibold text-mute">+{here.length - 3}</span> : null}</>
                  : <span className="text-[12px] font-medium text-mute">No car here now</span>}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

const MARK = {
  done: <span className="grid h-4 w-4 place-items-center rounded-full bg-[#12a150] text-white"><svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M2 5.2l2 2 4-4.4" /></svg></span>,
  now: <span className="h-4 w-4 animate-pulse rounded-full border-[3px] border-[#12a150] bg-white" />,
  stop: <span className="grid h-4 w-4 place-items-center rounded-full bg-[#e5352b] text-[11px] font-bold leading-none text-white">!</span>,
  todo: <span className="h-4 w-4 rounded-full border-2 border-hair2/60" />,
  plain: <span className="mx-[5px] h-1.5 w-1.5 rounded-full bg-hair2" />,
} as const;
const MARK_WORD = { done: "done", now: "doing this now", stop: "stopped here", todo: "not yet", plain: "" } as const;

/** who has to act, in words a first-time reader understands */
export function actLine(c: Pick<FlowCase, "state" | "act" | "station">): string {
  if (c.state === "done") return "Finished: a person submits it in Merimen";
  if (c.act === "user") return c.state === "stop" ? "Who acts: the user. Their case list shows this reason with a button to fix it." : "Who acts: the user. Nothing for us to do.";
  if (c.act === "us") return "Who acts: us (admin). The user cannot fix this.";
  return `Who acts: nobody. ${WHO_SHORT[STATION_INFO[c.station].who] === "Mac mini" ? "The Mac mini" : WHO_SHORT[STATION_INFO[c.station].who]} is working on it.`;
}

/** Seven small dots: where the case is on its way from 1 to 7. */
export function Journey({ c }: { c: Pick<FlowCase, "station" | "state"> }) {
  const at = STATIONS.indexOf(c.station);
  return (
    <span className="flex items-center gap-[3px]" role="img" aria-label={`Step ${at + 1} of 7`}>
      {STATIONS.map((id, i) => <span key={id} className={`h-1.5 rounded-full ${i < at || c.state === "done" ? "w-3 bg-[#12a150]/45" : i === at ? `w-5 ${DOT[c.state]}` : "w-3 bg-hair"}`} />)}
    </span>
  );
}

/** One case, told in full: plate, where it is, what is happening, the jobs of its step ticked off, and who has to act. */
export function CaseRow({ c, jobs }: { c: FlowCase; jobs?: boolean }) {
  const i = STATIONS.indexOf(c.station);
  const word = c.state === "stop" ? "Stuck" : c.state === "wait" ? "Waiting" : c.state === "done" ? "Finished" : "Working";
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${DOT[c.state]} ${c.state === "stop" ? "animate-pulse" : ""}`} aria-hidden="true" />
        <span className="num text-[15px] font-semibold text-fg">{c.plate}</span>
        {c.carModel ? <span className="text-[14px] text-mute">{c.carModel}</span> : null}
        {/* the id of the worker's stop mail, as the other admin pages show it (_ui.tsx CaseId) */}
        <span className="font-mono text-[13px] text-mute">{c.id.slice(0, 8)}</span>
        <span className="ml-auto flex items-center gap-2.5"><Journey c={c} />{c.state === "done" ? null : <span className="num whitespace-nowrap text-right text-[13px] text-mute">{c.state === "run" ? "last move " : "still for "}{fmtIdle(c.idleMin)}{c.state === "run" ? " ago" : ""}</span>}</span>
      </div>
      <p className={`mt-1 pl-[22px] text-[14px] font-medium ${TEXT[c.state]}`}>{word} at step {i + 1}, {STATION_LABEL[c.station].name}{c.why ? `: ${c.why}` : ""}</p>
      <p className="pl-[22px] text-[13px] text-mute">{actLine(c)}</p>
      {jobs && c.state !== "done" && STATION_INFO[c.station].jobs.some((j) => j.id) ? (
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 pl-[22px]">
          {jobsOf(c).map((j) => (
            <li key={j.label} className={`flex items-center gap-1.5 text-[13px] ${j.mark === "done" ? "text-fg" : j.mark === "now" ? "font-semibold text-[#0b7a3b]" : j.mark === "stop" ? "font-semibold text-[#c22a21]" : "text-mute"}`}>
              {MARK[j.mark]}<span>{j.label}{j.mark === "now" || j.mark === "stop" ? <span className="font-medium"> ({MARK_WORD[j.mark]})</span> : null}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

/** The chosen step, explained: who does it, the jobs in order, what happens after, and every case that is there. */
export function StationDetail({ id, count, cases, onClose }: { id: StationId; count: StationCount; cases: FlowCase[]; onClose: () => void }) {
  const info = STATION_INFO[id], i = STATIONS.indexOf(id), light = id === "ready" ? (count.total ? "done" : "idle") : lightOf(count);
  const tracked = info.jobs.some((j) => j.id);
  return (
    <section className="overflow-hidden rounded-2xl border border-ice bg-panel" aria-label={`Step ${i + 1}: ${STATION_LABEL[id].name}`}>
      <div className={`flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 ${TINT[light]}`}>
        <span className={`num grid h-7 w-7 place-items-center rounded-full text-[14px] font-bold ${light === "idle" ? "bg-panel text-mute" : `${DOT[light]} text-white`}`}>{i + 1}</span>
        <h2 className="text-[17px] font-semibold text-fg">{STATION_LABEL[id].name}</h2>
        <span className="flex items-center gap-1.5 text-[13px] font-medium text-mute">done by <WhoChip who={info.who} long /></span>
        <button type="button" onClick={onClose} className="ml-auto text-[13px] font-medium text-link hover:underline">Close</button>
      </div>
      <div className="grid gap-x-6 gap-y-4 border-t border-hair p-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div>
          <p className="text-[15px] font-medium leading-snug text-fg">{info.what}</p>
          <h3 className="mt-3 text-[12px] font-semibold uppercase tracking-wide text-mute">What happens here, in order</h3>
          <ol className="mt-1.5 space-y-1.5">
            {info.jobs.map((j, k) => <li key={j.label} className="flex items-start gap-2 text-[14px] text-fg"><span className="num mt-px grid h-5 w-5 shrink-0 place-items-center rounded-full bg-panel2 text-[12px] font-semibold text-mute">{k + 1}</span>{j.label}</li>)}
          </ol>
          <p className="mt-3 rounded-xl bg-panel2 px-3 py-2 text-[13px] leading-snug text-mute">{info.after}</p>
        </div>
        <div className="min-w-0">
          <h3 className="text-[12px] font-semibold uppercase tracking-wide text-mute">{id === "ready" ? `Finished in the last 24 hours (${count.total})` : `Cars at this step now (${cases.length})`}</h3>
          <ul className="mt-1.5 max-h-[320px] divide-y divide-hair overflow-y-auto rounded-xl border border-hair">
            {cases.length ? cases.map((c) => <CaseRow key={c.id} c={c} jobs={tracked} />) : <li className="px-4 py-6 text-center text-[14px] font-medium text-mute">No car at this step right now</li>}
          </ul>
        </div>
      </div>
    </section>
  );
}
