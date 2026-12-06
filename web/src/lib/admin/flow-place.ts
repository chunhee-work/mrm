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
  /** the worker will not start Phase A before the user confirms the workshop (two or more workshops) */
  wsAsk?: boolean;
  status: string;
  photosDone: boolean;
  pendingDoc: string | null;
  error: string | null;
  /** newest job of the case that is queued or running (null: nothing in the queue) */
  activeJob: "intake" | "read_docs" | "photo_model" | "phase_a" | "phase_b" | "checks" | "report" | string | null;
  /** newest job of the case the worker parked as `paused`: the org's Merimen login is blocked, nothing runs until it is fixed */
  pausedJob?: string | null;
  /** the newest job is still `queued` and every slot of the Mac mini is taken: it waits its turn, nothing is wrong */
  inQueue?: boolean;
  /** the case's own job is running under a fresh lease on ANOTHER worker that is online itself: it moves, whatever the machine on the page does */
  jobAlive?: boolean;
  /** the worker stopped on it (case-stop-server.ts stopsOf) */
  stop: { kind: StopKind; step: "phase_a" | "phase_b" | "checks"; note?: string } | null;
  /** minutes since anything last happened on the case */
  idleMin: number;
  workerOnline: boolean;
};
/** act: who has to do something before the case moves again (null: nobody, the system is on it). */
export type Placed = { station: StationId; state: FlowState; why: string | null; act: "user" | "us" | null };

/** What a first-time reader needs to know about a station: who does the work, what the work is, and where the car goes next. */
export type Who = "user" | "ai" | "worker" | "person";
export const WHO_LABEL: Record<Who, string> = { user: "The user", ai: "AI", worker: "Mac mini, inside Merimen", person: "A person" };
export const WHO_SHORT: Record<Who, string> = { user: "User", ai: "AI", worker: "Mac mini", person: "Person" };
/** `jobs`: the work of the station, in order. A job with an `id` is one the worker reports when it is done (step-tasks.ts merimenDone),
 * so the page can tick it per case; a job without one is only described. */
export const STATION_INFO: Record<StationId, { who: Who; what: string; jobs: { id?: string; label: string }[]; after: string }> = {
  upload: { who: "user", what: "The user drops the claim documents and car photos on the website.",
    jobs: [{ label: "Claim documents (PDF) and car photos arrive" }, { label: "A case is opened for this car" }], after: "The AI starts reading by itself." },
  read: { who: "ai", what: "AI reads every document, so nobody has to type.",
    jobs: [{ label: "Read the plate, car model, owner and insurer" }, { label: "Check that no document is missing" }], after: "If a document is missing, the case waits here until the user uploads it." },
  create: { who: "worker", what: "The Mac mini opens Merimen and makes the case there.",
    jobs: [{ id: "created", label: "Create the case in Merimen" }, { id: "report", label: "Fill in the Adjuster Report" }, { id: "docsUp", label: "Upload the documents" }, { id: "photosUp", label: "Upload the photos" }],
    after: "Meanwhile the user can already name the photos." },
  photos: { who: "user", what: "The user checks the name the AI gave each photo, then presses Done.",
    jobs: [{ label: "AI names every photo (bumper, door, lamp…)" }, { label: "The user corrects any wrong name" }, { label: "The user presses Done" }], after: "Nothing moves until Done is pressed." },
  parts: { who: "worker", what: "The Mac mini ticks the damaged parts and the labour in Merimen.",
    jobs: [{ id: "parts", label: "Tick the damaged parts and labour" }, { id: "estimate", label: "Fill in the estimate details" }], after: "It works from the photo names the user confirmed." },
  check: { who: "worker", what: "The Mac mini checks the finished case against our rules.",
    jobs: [{ label: "Compare the case in Merimen with the documents" }, { label: "Fix what can be fixed by itself" }], after: "A case that fails a check stops here, with the reason." },
  ready: { who: "person", what: "Finished. A person opens Merimen and submits it to the insurer.",
    jobs: [{ label: "The case is complete in Merimen" }, { label: "A person reviews it and presses Submit" }], after: "The system never submits by itself." },
};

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
/** who can get a stopped case moving: the user has a button for these on the case line; the rest is ours */
const STOP_ACT: Record<StopKind, "user" | "us"> = { names: "user", workshop: "user", login: "user", merimen: "user", hand: "us", check: "us", ours: "us" };
const STEP_STATION = { phase_a: "create", phase_b: "parts", checks: "check" } as const;
const WORKER_STATIONS: StationId[] = ["create", "parts", "check"];

export function placeCase(c: FlowCaseIn): Placed {
  if (c.status === "done") return { station: "ready", state: "done", why: null, act: null };
  if (c.stop) return { station: STEP_STATION[c.stop.step], state: "stop", why: c.stop.kind === "hand" && c.stop.note ? c.stop.note : STOP_WHY[c.stop.kind], act: STOP_ACT[c.stop.kind] };
  // only a Merimen job that is queued or running again lifts the pause (a queued photo job does not)
  if (c.pausedJob && !(c.activeJob && c.activeJob in STEP_STATION) && c.pausedJob in STEP_STATION) return { station: STEP_STATION[c.pausedJob as keyof typeof STEP_STATION], state: "stop", why: "Paused: the Merimen login does not work", act: "user" };
  if (c.status === "failed") return { station: "read", state: "stop", why: c.error || "The documents could not be read", act: "us" };
  if (c.status === "pending_doc") return { station: "read", state: "wait", why: `Missing document${c.pendingDoc ? `: ${c.pendingDoc}` : ""}`, act: "user" };

  let station: StationId;
  if (c.status === "uploaded") station = "upload";
  else if (c.status === "reading") station = "read";
  else if (c.activeJob === "phase_a" || c.status === "phase_a") station = "create"; // read, Phase A not queued yet: it is the worker's turn all the same
  else if (c.status === "checking" || c.activeJob === "checks") station = "check";
  else if (c.status === "phase_b" || c.activeJob === "phase_b") station = "parts";
  else if (c.status === "naming") station = "photos";
  else if (!c.photosDone) return { station: "photos", state: "wait", why: "Waiting for the user to press Done", act: "user" };
  else station = "parts"; // Done was pressed: Phase B is next in the queue

  if (station === "create" && c.wsAsk) return { station, state: "wait", why: "Waiting for the user to confirm the workshop", act: "user" };
  if (WORKER_STATIONS.includes(station) && !c.workerOnline && !c.jobAlive) return { station, state: "stop", why: "The Mac mini is offline", act: "us" };
  if (c.inQueue && WORKER_STATIONS.includes(station)) return { station, state: "run", why: "In the queue for a free Mac mini slot", act: null };
  if (c.idleMin >= SLOW_MIN) return { station, state: "stop", why: `No movement for ${fmtIdle(c.idleMin)}`, act: "us" };
  return { station, state: "run", why: null, act: null };
}

export function fmtIdle(min: number): string {
  if (min < 60) return `${Math.max(1, Math.round(min))} min`;
  if (min < 48 * 60) return `${Math.round(min / 60)} h`;
  return `${Math.round(min / 1440)} d`;
}

/** jobsDone: ids of the Merimen jobs the worker has reported done for this case (STATION_INFO jobs with an id) */
export type FlowCase = Placed & { id: string; plate: string; carModel: string | null; idleMin: number; jobsDone: string[] };

export type JobMark = { label: string; mark: "done" | "now" | "stop" | "todo" | "plain" };
/** The jobs of the station a case stands at, each ticked or not. Only jobs the worker reports are ticked; the others stay plain. */
export function jobsOf(c: Pick<FlowCase, "station" | "state" | "jobsDone">): JobMark[] {
  const jobs = STATION_INFO[c.station].jobs;
  if (c.state === "done") return jobs.map((j, i) => ({ label: j.label, mark: i === 0 ? "done" : "plain" }));
  if (!jobs.some((j) => j.id)) return jobs.map((j) => ({ label: j.label, mark: "plain" }));
  let first = true;
  return jobs.map((j) => {
    if (j.id && c.jobsDone.includes(j.id)) return { label: j.label, mark: "done" };
    const mark = first ? (c.state === "stop" ? "stop" : c.state === "run" ? "now" : "todo") : "todo";
    first = false;
    return { label: j.label, mark };
  });
}
/** The Mac mini that runs the worker. A number the worker has not reported (or reported too long ago) is null. */
export type WorkerNow = {
  /** the worker's own name for itself (WORKER_ID), shown on the card so a wrong pick is seen at once */
  id: string | null;
  online: boolean; seenAgoSec: number | null;
  /** jobs running right now, and how many the worker may run at once (its slots) */
  busy: number; slots: number | null;
  /** percent of all CPU cores / of the GPU in use */
  cpu: number | null; gpu: number | null;
  memUsedGb: number | null; memTotalGb: number | null;
  /** storage of the disk the worker lives on */
  diskUsedGb: number | null; diskTotalGb: number | null;
  chip: string | null; cores: number | null;
};
/** Host numbers older than this are not shown: a dial that stopped moving must not look alive. */
export const HOST_FRESH_SEC = 120;
const num = (v: unknown, lo: number, hi: number): number | null => (typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi ? v : null);
/** worker_runtimes.host_stats (written by the worker, so never trusted) -> the numbers the page shows. */
export function hostOf(raw: unknown, nowSec: number): Pick<WorkerNow, "slots" | "cpu" | "gpu" | "memUsedGb" | "memTotalGb" | "diskUsedGb" | "diskTotalGb" | "chip" | "cores"> {
  const none = { slots: null, cpu: null, gpu: null, memUsedGb: null, memTotalGb: null, diskUsedGb: null, diskTotalGb: null, chip: null, cores: null };
  if (!raw || typeof raw !== "object") return none;
  const r = raw as Record<string, unknown>, at = num(r.at, 0, 1e11);
  const slots = num(r.slots, 1, 1000), cores = num(r.cores, 1, 4096), chip = typeof r.chip === "string" && r.chip.trim() ? r.chip.trim().slice(0, 40) : null;
  // what the machine IS stays true; what it is DOING goes stale
  if (at === null || nowSec - at > HOST_FRESH_SEC) return { ...none, slots, chip, cores };
  return { slots, cpu: num(r.cpu, 0, 100), gpu: num(r.gpu, 0, 100), memUsedGb: num(r.mem_used_gb, 0, 1e5), memTotalGb: num(r.mem_total_gb, 0, 1e5), diskUsedGb: num(r.disk_used_gb, 0, 1e7), diskTotalGb: num(r.disk_total_gb, 0, 1e7), chip, cores };
}

/** A worker is online when it reported in the last 90 seconds: the same rule the app uses everywhere (ext/worker-store.ts workerOnline). */
export const ONLINE_SEC = 90;
export const HOST_ROW_DAYS = 7;
export type WorkerRow = { id: string; ago: number | null; host: unknown; chrome?: boolean };
/** Several machines may have reported (an old one, a photo-only one). The page shows ONE, and judges online / offline, load and host
 * numbers all from that same row. Which one must not depend on who beat last, or another live worker would hide a dead Mac mini:
 * first the rows that have ever sent host numbers (only a worker with this code does), then the rows with the Merimen Chrome,
 * then any; inside the group, the one seen last. */
/** The worker id of the Mac mini (its WORKER_ID). FLOW_WORKER_ID on the website overrides it; with no row of that id the rule below applies. */
export const MAC_WORKER_ID = (typeof process !== "undefined" && process.env.FLOW_WORKER_ID?.trim()) || "macmini";
export function pickWorker(rows: WorkerRow[], macId: string = MAC_WORKER_ID): WorkerRow | null {
  // the Mac mini by name first: any other worker on the same code also sends host numbers (a photo worker, a test machine)
  const named = rows.find((r) => r.id === macId && r.ago !== null && Number.isFinite(r.ago));
  if (named) return named;
  const seen = rows.filter((r) => r.ago !== null && Number.isFinite(r.ago)).sort((a, b) => (a.ago as number) - (b.ago as number));
  // a machine that was replaced must not hold the page for ever: host numbers count for a week after its last heartbeat
  const hosts = seen.filter((r) => r.host && typeof r.host === "object" && (r.ago as number) < HOST_ROW_DAYS * 86400), chrome = seen.filter((r) => r.chrome);
  return hosts[0] ?? chrome[0] ?? seen[0] ?? null;
}

export type FlowData = {
  at: string;
  worker: WorkerNow;
  cases: FlowCase[];
  /** cases that reached the end in the last 24 hours (the dock shows the newest few, this is the real count) */
  doneToday: number;
  /** every open case there is; more than the open ones in `cases` when the list was cut (the page then says so) */
  openTotal: number;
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
    const [station, state, why, dur] = d.path[k];
    const ids = STATION_INFO[station].jobs.flatMap((j) => (j.id ? [j.id] : []));
    const jobsDone = state === "stop" ? [] : ids.slice(0, Math.min(ids.length - 1, Math.floor((t / Math.min(dur, 9)) * ids.length)));
    return { id: `demo-${i}`, plate: d.plate, carModel: d.car, station, state, why, act: state === "stop" || state === "wait" ? "user" : null, jobsDone, idleMin: state === "stop" ? 42 : state === "wait" ? 12 : 1 };
  });
  const busy = cases.filter((c) => c.state === "run" && (c.station === "create" || c.station === "parts" || c.station === "check")).length;
  const worker: WorkerNow = { id: "macmini", online: true, seenAgoSec: 4, busy, slots: 6, cpu: 18 + busy * 13 + (tick % 3) * 4, gpu: 6 + (tick % 4) * 5, memUsedGb: 9.5 + busy * 0.6, memTotalGb: 24, diskUsedGb: 148 + (tick % 5) * 0.2, diskTotalGb: 256, chip: "Apple M4", cores: 10 };
  return { at: new Date().toISOString(), worker, cases, doneToday: cases.filter((c) => c.state === "done").length + 6, openTotal: cases.filter((c) => c.state !== "done").length };
}
