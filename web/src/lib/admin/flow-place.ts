// The factory line on /admin/flow: which station a case stands at, and whether it is moving, waiting for the user, or stuck.
// Pure (the page, the API route and the tests share it). Station order is the order a case really travels:
// upload -> documents read -> case made in Merimen (Phase A) -> photos named by the user -> parts & labour (Phase B) -> final check -> ready.
import type { StopKind } from "@/lib/case-stop";

export const STATIONS = ["upload", "read", "create", "photos", "parts", "check", "ready"] as const;
export type StationId = (typeof STATIONS)[number];
/** run: the system is working on it. wait: the user has something to do. stop: nothing will move until somebody acts. done: at the end of the line. */
export type FlowState = "run" | "wait" | "stop" | "done";

export const STATION_LABEL: Record<StationId, { name: string; who: string }> = {
  upload: { name: "Upload", who: "User" },
  read: { name: "Read documents", who: "AI" },
  create: { name: "Create case", who: "Merimen" },
  photos: { name: "Name photos", who: "User" },
  parts: { name: "Parts & labour", who: "Merimen" },
  check: { name: "Final check", who: "Merimen" },
  ready: { name: "Ready to submit", who: "Done" },
};

export type FlowCaseIn = {
  status: string;
  photosDone: boolean;
  pendingDoc: string | null;
  error: string | null;
  /** newest job of the case that is queued or running (null: nothing in the queue) */
  activeJob: "intake" | "read_docs" | "photo_model" | "phase_a" | "phase_b" | "checks" | "report" | string | null;
  /** the worker stopped on it (case-stop-server.ts stopsOf) */
  stop: { kind: StopKind; step: "phase_a" | "phase_b" | "checks"; note?: string } | null;
  /** minutes since anything last happened on the case */
  idleMin: number;
  workerOnline: boolean;
};
export type Placed = { station: StationId; state: FlowState; why: string | null };

/** No movement for this long while "working" counts as stuck. A Merimen phase of one case takes a few minutes. */
export const SLOW_MIN = 30;

const STOP_WHY: Record<StopKind, string> = {
  names: "Manager or Adjuster name is not in Merimen's list",
  workshop: "Workshop not found in Merimen",
  login: "Merimen kept logging out",
  merimen: "A step in Merimen did not go through",
  hand: "Needs a fix in Merimen by hand",
  check: "Needs our check before it can go on",
  ours: "Our side broke (worker error)",
};
const STEP_STATION = { phase_a: "create", phase_b: "parts", checks: "check" } as const;
const WORKER_STATIONS: StationId[] = ["create", "parts", "check"];

export function placeCase(c: FlowCaseIn): Placed {
  if (c.status === "done") return { station: "ready", state: "done", why: null };
  if (c.stop) return { station: STEP_STATION[c.stop.step], state: "stop", why: c.stop.kind === "hand" && c.stop.note ? c.stop.note : STOP_WHY[c.stop.kind] };
  if (c.status === "failed") return { station: "read", state: "stop", why: c.error || "The documents could not be read" };
  if (c.status === "pending_doc") return { station: "read", state: "wait", why: `Missing document${c.pendingDoc ? `: ${c.pendingDoc}` : ""}` };

  let station: StationId;
  if (c.status === "uploaded") station = "upload";
  else if (c.status === "reading") station = "read";
  else if (c.activeJob === "phase_a") station = "create";
  else if (c.status === "checking" || c.activeJob === "checks") station = "check";
  else if (c.status === "phase_b" || c.activeJob === "phase_b") station = "parts";
  else if (c.status === "naming") station = "photos";
  else if (!c.photosDone) return { station: "photos", state: "wait", why: "Waiting for the user to press Done" };
  else station = "parts"; // Done was pressed: Phase B is next in the queue

  if (WORKER_STATIONS.includes(station) && !c.workerOnline) return { station, state: "stop", why: "The worker is offline" };
  if (c.idleMin >= SLOW_MIN) return { station, state: "stop", why: `No movement for ${fmtIdle(c.idleMin)}` };
  return { station, state: "run", why: null };
}

export function fmtIdle(min: number): string {
  if (min < 60) return `${Math.max(1, Math.round(min))} min`;
  if (min < 48 * 60) return `${Math.round(min / 60)} h`;
  return `${Math.round(min / 1440)} d`;
}

export type FlowCase = Placed & { id: string; plate: string; carModel: string | null; idleMin: number };
export type FlowData = {
  at: string;
  worker: { online: boolean; seenAgoSec: number | null };
  cases: FlowCase[];
  /** cases that reached the end in the last 24 hours (the dock shows the newest few, this is the real count) */
  doneToday: number;
};

export type StationCount = { id: StationId; run: number; wait: number; stop: number; total: number };
export function countStations(cases: Pick<FlowCase, "station" | "state">[], doneToday = 0): StationCount[] {
  return STATIONS.map((id) => {
    const at = cases.filter((c) => c.station === id);
    const n = (s: FlowState) => at.filter((c) => c.state === s).length;
    return id === "ready" ? { id, run: 0, wait: 0, stop: 0, total: Math.max(doneToday, at.length) } : { id, run: n("run"), wait: n("wait"), stop: n("stop"), total: at.length };
  });
}

/** One light per station: red if anything there is stuck, amber if it only waits for users, green if it is working, off if empty. */
export const lightOf = (s: StationCount): "stop" | "wait" | "run" | "idle" => (s.stop ? "stop" : s.run ? "run" : s.wait ? "wait" : "idle");

// ---- demo: a pretend shift, so the line can be understood when no real case is on it ----
const DEMO: { plate: string; car: string; path: [StationId, FlowState, string | null, number][] }[] = [
  { plate: "WXY 1234", car: "Perodua Myvi", path: [["upload", "run", null, 3], ["read", "run", null, 5], ["create", "run", null, 7], ["photos", "wait", "Waiting for the user to press Done", 8], ["parts", "run", null, 8], ["check", "run", null, 5], ["ready", "done", null, 99]] },
  { plate: "JQB 8821", car: "Honda City", path: [["read", "run", null, 4], ["create", "run", null, 6], ["photos", "wait", "Waiting for the user to press Done", 5], ["parts", "run", null, 9], ["check", "run", null, 5], ["ready", "done", null, 99]] },
  { plate: "BMK 5507", car: "Toyota Vios", path: [["parts", "run", null, 5], ["parts", "stop", "Workshop not found in Merimen", 99]] },
  { plate: "PNU 3090", car: "Proton Saga", path: [["photos", "wait", "Waiting for the user to press Done", 14], ["parts", "run", null, 9], ["check", "run", null, 6], ["ready", "done", null, 99]] },
  { plate: "VDA 7716", car: "Nissan Almera", path: [["read", "wait", "Missing document: police report", 99]] },
  { plate: "KCS 4420", car: "Mazda 3", path: [["create", "run", null, 6], ["photos", "wait", "Waiting for the user to press Done", 4], ["parts", "run", null, 9], ["check", "run", null, 4], ["ready", "done", null, 99]] },
  { plate: "SAB 9153", car: "Perodua Axia", path: [["check", "run", null, 7], ["ready", "done", null, 99]] },
  { plate: "TBR 6038", car: "Honda Civic", path: [["upload", "run", null, 6], ["read", "run", null, 6], ["create", "run", null, 8], ["photos", "wait", "Waiting for the user to press Done", 99]] },
];
/** `tick` counts up while the demo is open; every case walks its own path and stays on its last stop. */
export function demoFlow(tick: number): FlowData {
  const cases: FlowCase[] = DEMO.map((d, i) => {
    let t = tick, k = 0;
    while (k < d.path.length - 1 && t >= d.path[k][3]) { t -= d.path[k][3]; k++; }
    const [station, state, why] = d.path[k];
    return { id: `demo-${i}`, plate: d.plate, carModel: d.car, station, state, why, idleMin: state === "stop" ? 42 : state === "wait" ? 12 : 1 };
  });
  return { at: new Date().toISOString(), worker: { online: true, seenAgoSec: 4 }, cases, doneToday: cases.filter((c) => c.state === "done").length + 6 };
}
