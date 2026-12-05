// What the screens on the factory floor show. Each one is a small picture of the real thing that happens at that step
// (the upload page, the documents being read, the Merimen form, the photo naming page ...), so the floor explains itself.
import type { WorkerNow } from "@/lib/admin/flow-place";
// Pure canvas drawing: (kind, 2D context, size, seconds, what is going on) -> pixels. scene.ts puts the canvas on the model's screen.
export type ScreenKind = "CvUpload" | "CvRead" | "CvMerimen" | "CvPhotos" | "CvParts" | "CvCheck" | "CvSubmit" | "CvWorker";
export const SCREEN_KINDS: ScreenKind[] = ["CvUpload", "CvRead", "CvMerimen", "CvPhotos", "CvParts", "CvCheck", "CvSubmit", "CvWorker"];
export const SCREEN_SIZE: Record<ScreenKind, [number, number]> = {
  CvUpload: [640, 416], CvRead: [640, 384], CvMerimen: [640, 400], CvPhotos: [320, 646], CvParts: [640, 400], CvCheck: [640, 400], CvSubmit: [640, 402], CvWorker: [800, 500],
};
export type ScreenInfo = {
  light: "run" | "wait" | "stop" | "idle";
  /** the case being worked on here, if any */
  plate: string | null;
  /** cases standing at this step */
  count: number;
  /** CvWorker only */
  worker?: WorkerNow & { doing: string | null };
};

const F = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const INK = "#1d1d1f", MUTE = "#6b7280", HAIR = "#e3e6ea", BLUE = "#0071e3", GREEN = "#12a150", AMBER = "#f59e0b", RED = "#e5352b";
type G = CanvasRenderingContext2D;

function rr(g: G, x: number, y: number, w: number, h: number, r: number) { g.beginPath(); g.roundRect(x, y, w, h, r); }
function fillR(g: G, x: number, y: number, w: number, h: number, r: number, c: string) { g.fillStyle = c; rr(g, x, y, w, h, r); g.fill(); }
function text(g: G, s: string, x: number, y: number, size: number, c = INK, weight = 500, align: CanvasTextAlign = "left", max?: number) {
  g.font = `${weight} ${size}px ${F}`; g.fillStyle = c; g.textAlign = align; g.textBaseline = "middle"; g.fillText(s, x, y, max);
}
function tick(g: G, x: number, y: number, r: number, c = GREEN) {
  g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
  g.strokeStyle = "#fff"; g.lineWidth = r * 0.28; g.lineCap = "round"; g.lineJoin = "round";
  g.beginPath(); g.moveTo(x - r * 0.45, y + r * 0.02); g.lineTo(x - r * 0.12, y + r * 0.36); g.lineTo(x + r * 0.48, y - r * 0.32); g.stroke();
}
/** A browser window: three dots, the address, white page below. Returns the y where the page starts. */
function browser(g: G, w: number, h: number, url: string): number {
  g.fillStyle = "#ffffff"; g.fillRect(0, 0, w, h);
  g.fillStyle = "#eceef1"; g.fillRect(0, 0, w, 44);
  ["#ff5f57", "#febc2e", "#28c840"].forEach((c, i) => { g.fillStyle = c; g.beginPath(); g.arc(22 + i * 22, 22, 7, 0, 7); g.fill(); });
  fillR(g, 96, 9, w - 120, 26, 13, "#ffffff"); text(g, url, 112, 23, 15, MUTE);
  return 44;
}
/** Typing: the first part of `s` that has been typed by time p (0..1). */
const typed = (s: string, p: number) => s.slice(0, Math.max(0, Math.round(s.length * Math.min(1, p))));
/** A little car seen from the side, for photos and headers. */
function car(g: G, x: number, y: number, s: number, body: string) {
  g.fillStyle = body; rr(g, x, y + 14 * s, 80 * s, 18 * s, 6 * s); g.fill();
  g.beginPath(); g.moveTo(x + 16 * s, y + 15 * s); g.lineTo(x + 26 * s, y); g.lineTo(x + 56 * s, y); g.lineTo(x + 68 * s, y + 15 * s); g.closePath(); g.fill();
  g.fillStyle = "#cfe3f7"; g.beginPath(); g.moveTo(x + 22 * s, y + 13 * s); g.lineTo(x + 29 * s, y + 3 * s); g.lineTo(x + 40 * s, y + 3 * s); g.lineTo(x + 40 * s, y + 13 * s); g.closePath(); g.fill();
  g.beginPath(); g.moveTo(x + 43 * s, y + 13 * s); g.lineTo(x + 43 * s, y + 3 * s); g.lineTo(x + 54 * s, y + 3 * s); g.lineTo(x + 62 * s, y + 13 * s); g.closePath(); g.fill();
  for (const wx of [20, 60]) { g.fillStyle = "#1d1d1f"; g.beginPath(); g.arc(x + wx * s, y + 32 * s, 8 * s, 0, 7); g.fill(); g.fillStyle = "#c9d0d9"; g.beginPath(); g.arc(x + wx * s, y + 32 * s, 3.5 * s, 0, 7); g.fill(); }
}
/** The banner over a screen whose step is not moving. */
function banner(g: G, w: number, h: number, i: ScreenInfo) {
  if (i.light === "run") return;
  const c = i.light === "stop" ? RED : i.light === "wait" ? AMBER : "#7b8794";
  g.fillStyle = i.light === "idle" ? "rgba(236,239,243,0.82)" : "rgba(255,255,255,0.6)"; g.fillRect(0, 0, w, h);
  const bh = Math.round(h * 0.2), y = (h - bh) / 2;
  g.fillStyle = c; g.fillRect(0, y, w, bh);
  text(g, i.light === "stop" ? "STOPPED" : i.light === "wait" ? "WAITING FOR USER" : "NO CASE HERE", w / 2, y + bh / 2 + 2, Math.min(bh * 0.5, w * 0.085), "#fff", 800, "center", w - 30);
}

const DRAW: Record<ScreenKind, (g: G, w: number, h: number, t: number, i: ScreenInfo) => void> = {
  // the user's laptop: the website's upload box, files going up
  CvUpload(g, w, h, t) {
    const y0 = browser(g, w, h, "app.autopilotclaim.com");
    text(g, "New case", 30, y0 + 38, 28, INK, 700);
    g.setLineDash([10, 8]); g.strokeStyle = BLUE; g.lineWidth = 3; rr(g, 30, y0 + 68, w - 60, 130, 16); g.stroke(); g.setLineDash([]);
    const bob = Math.sin(t * 3) * 5;
    g.strokeStyle = BLUE; g.lineWidth = 8; g.lineCap = "round"; g.lineJoin = "round";
    g.beginPath(); g.moveTo(w / 2, y0 + 150 + bob); g.lineTo(w / 2, y0 + 98 + bob); g.moveTo(w / 2 - 22, y0 + 120 + bob); g.lineTo(w / 2, y0 + 98 + bob); g.lineTo(w / 2 + 22, y0 + 120 + bob); g.stroke();
    text(g, "Drop the case files here", w / 2, y0 + 178, 18, MUTE, 500, "center");
    const p = (t % 5) / 5;
    [["Police report.pdf", RED], ["Registration card.pdf", RED], ["Photos (24)", BLUE]].forEach(([name, c], k) => {
      const y = y0 + 222 + k * 48, done = Math.min(1, Math.max(0, p * 3.4 - k * 0.9));
      fillR(g, 30, y, w - 60, 38, 10, "#f5f6f8"); fillR(g, 40, y + 7, 22, 24, 4, c);
      text(g, name, 74, y + 19, 17, INK, 600);
      fillR(g, w - 250, y + 15, 170, 8, 4, HAIR); fillR(g, w - 250, y + 15, 170 * done, 8, 4, done >= 1 ? GREEN : BLUE);
      if (done >= 1) tick(g, w - 52, y + 19, 12);
    });
  },
  // the documents being read: a page on the left, the facts found on the right
  CvRead(g, w, h, t, i) {
    g.fillStyle = "#0f1722"; g.fillRect(0, 0, w, h);
    text(g, "Reading the documents", 24, 30, 22, "#ffffff", 700);
    fillR(g, 24, 56, 230, h - 76, 8, "#ffffff"); fillR(g, 24, 56, 230, 34, 8, RED); text(g, "PDF", 40, 74, 18, "#fff", 800);
    for (let k = 0; k < 9; k++) fillR(g, 42, 108 + k * 26, 150 + ((k * 37) % 46), 10, 5, k % 4 === 0 ? "#b9c2cf" : "#dfe4ea");
    const p = (t % 5) / 5, sy = 100 + p * (h - 150);
    g.fillStyle = "rgba(47,143,255,0.25)"; g.fillRect(28, sy, 222, 30); g.fillStyle = "#2f8fff"; g.fillRect(28, sy + 28, 222, 3);
    const rows: [string, string][] = [["Car plate", i.plate ?? "WXY 1234"], ["Car model", "Perodua Myvi"], ["Owner", "found"], ["Policy no.", "found"], ["Insurer", "found"], ["Workshop", "found"]];
    rows.forEach(([k, v], n) => {
      const y = 78 + n * 48, on = p * 7.5 > n + 1;
      fillR(g, 278, y - 20, w - 302, 40, 8, on ? "#16283b" : "#152030");
      text(g, k, 294, y, 17, "#9fb0c3", 500);
      if (on) { text(g, v, w - 76, y, 18, "#ffffff", 700, "right", 190); tick(g, w - 48, y, 12); } else fillR(g, w - 200, y - 5, 120, 10, 5, "#24344a");
    });
  },
  // the Merimen form being filled in for a new case
  CvMerimen(g, w, h, t, i) {
    const y0 = browser(g, w, h, "merimen.com.my");
    g.fillStyle = "#12365c"; g.fillRect(0, y0, w, 50); text(g, "Merimen", 22, y0 + 26, 24, "#ffffff", 800); text(g, "New case", w - 22, y0 + 26, 19, "#b7cbe0", 600, "right");
    const p = (t % 5) / 5;
    const rows: [string, string][] = [["Vehicle no.", i.plate ?? "WXY 1234"], ["Insurer", "Selected from the list"], ["Adjuster", "Selected from the list"], ["Workshop", "Selected from the list"], ["Documents", "Uploaded"]];
    rows.forEach(([k, v], n) => {
      const y = y0 + 84 + n * 46, q = p * 6 - n;
      text(g, k, 28, y, 18, MUTE, 500);
      g.strokeStyle = q > 0 && q < 1 ? BLUE : "#cfd5dc"; g.lineWidth = q > 0 && q < 1 ? 3 : 2; rr(g, 180, y - 18, w - 250, 36, 7); g.stroke();
      if (q > 0) text(g, typed(v, q), 192, y, 18, INK, 600, "left", w - 280);
      if (q >= 1) tick(g, w - 40, y, 12);
    });
    fillR(g, w - 170, h - 52, 142, 38, 8, p > 0.9 ? GREEN : "#12365c"); text(g, p > 0.9 ? "Saved" : "Save", w - 99, h - 32, 19, "#fff", 700, "center");
  },
  // the user's phone: the photo naming page
  CvPhotos(g, w, h, t, i) {
    g.fillStyle = "#ffffff"; g.fillRect(0, 0, w, h);
    g.fillStyle = "#f5f6f8"; g.fillRect(0, 0, w, 70); text(g, "Name photos", w / 2, 30, 22, INK, 700, "center"); text(g, i.plate ?? "WXY 1234", w / 2, 54, 15, MUTE, 600, "center");
    const names = ["Front", "Rear", "Left side", "Damage", "Chassis no.", "Odometer"], p = (t % 5) / 5;
    names.forEach((name, n) => {
      const x = 14 + (n % 2) * 150, y = 84 + Math.floor(n / 2) * 152, on = p * 7.2 > n + 1;
      fillR(g, x, y, 142, 100, 10, ["#dfe9f3", "#e9e4da", "#dde7de", "#efe0dc", "#e3e3ea", "#e6e9ee"][n]);
      if (n < 4) car(g, x + 26, y + 30, 1.1, ["#2f6fd0", "#2f6fd0", "#2f6fd0", "#2f6fd0"][n]);
      if (n === 3) { g.strokeStyle = RED; g.lineWidth = 4; g.beginPath(); g.arc(x + 100, y + 58, 16, 0, 7); g.stroke(); }
      if (n === 4) { fillR(g, x + 20, y + 36, 102, 28, 4, "#9aa4b2"); text(g, "PM2L5…", x + 71, y + 51, 15, "#fff", 700, "center"); }
      if (n === 5) { g.strokeStyle = "#4b5563"; g.lineWidth = 5; g.beginPath(); g.arc(x + 71, y + 62, 30, Math.PI, 0); g.stroke(); g.beginPath(); g.moveTo(x + 71, y + 62); g.lineTo(x + 88, y + 40); g.stroke(); }
      fillR(g, x, y + 106, 142, 32, 8, on ? "#e8f6ee" : "#f1f3f6"); g.strokeStyle = on ? GREEN : "#cfd5dc"; g.lineWidth = 2; rr(g, x, y + 106, 142, 32, 8); g.stroke();
      if (on) { text(g, name, x + 12, y + 123, 16, "#0b7a3b", 700); tick(g, x + 124, y + 122, 9); } else text(g, "Name…", x + 12, y + 123, 16, "#9aa4b2", 500);
    });
    fillR(g, 14, h - 86, w - 28, 56, 14, p > 0.92 ? GREEN : INK); text(g, "Done", w / 2, h - 57, 24, "#fff", 700, "center");
  },
  // Merimen again: parts and labour ticked for this car
  CvParts(g, w, h, t, i) {
    const y0 = browser(g, w, h, "merimen.com.my");
    g.fillStyle = "#12365c"; g.fillRect(0, y0, w, 50); text(g, "Merimen", 22, y0 + 26, 24, "#ffffff", 800); text(g, `Parts & labour · ${i.plate ?? "WXY 1234"}`, w - 22, y0 + 26, 18, "#b7cbe0", 600, "right", 330);
    const p = (t % 5) / 5, rows = ["Front bumper", "Bonnet", "Headlamp, left", "Fender, left", "Labour: repair & paint"];
    rows.forEach((name, n) => {
      const y = y0 + 84 + n * 46, on = p * 6.4 > n + 1;
      g.fillStyle = n % 2 ? "#ffffff" : "#f5f7fa"; g.fillRect(16, y - 22, w - 32, 44);
      g.strokeStyle = on ? GREEN : "#b8c0ca"; g.lineWidth = 2.5; rr(g, 30, y - 12, 24, 24, 5); g.stroke();
      if (on) { fillR(g, 30, y - 12, 24, 24, 5, GREEN); g.strokeStyle = "#fff"; g.lineWidth = 3.5; g.lineCap = "round"; g.beginPath(); g.moveTo(35, y + 1); g.lineTo(40, y + 6); g.lineTo(49, y - 6); g.stroke(); }
      text(g, name, 70, y, 19, INK, 600);
      fillR(g, w - 150, y - 6, on ? 110 : 70, 12, 6, on ? "#b9c2cf" : "#e3e6ea");
    });
    text(g, "Photos matched to parts", 30, h - 30, 16, MUTE, 500);
  },
  // the last look before a person takes over
  CvCheck(g, w, h, t) {
    g.fillStyle = "#0f1722"; g.fillRect(0, 0, w, h);
    text(g, "Final check", 26, 36, 26, "#ffffff", 700);
    const p = (t % 5) / 5, rows = ["Documents uploaded", "Photos named and in order", "Parts and labour filled", "Rates and narratives", "Nothing missing"];
    rows.forEach((name, n) => {
      const y = 92 + n * 52, on = p * 6.4 > n + 1;
      fillR(g, 24, y - 22, w - 48, 44, 10, "#16283b");
      if (on) tick(g, 52, y, 14); else { g.strokeStyle = "#4a5f78"; g.lineWidth = 3; g.beginPath(); g.arc(52, y, 12, 0, 7); g.stroke(); }
      text(g, name, 84, y, 20, on ? "#ffffff" : "#8fa2b8", 600);
    });
    fillR(g, 24, h - 34, w - 48, 10, 5, "#24344a"); fillR(g, 24, h - 34, (w - 48) * Math.min(1, p * 1.2), 10, 5, "#25d07a");
  },
  // the end of the line: a person presses Submit in Merimen, the system never does
  CvSubmit(g, w, h, t, i) {
    const y0 = browser(g, w, h, "merimen.com.my");
    g.fillStyle = "#12365c"; g.fillRect(0, y0, w, 50); text(g, "Merimen", 22, y0 + 26, 24, "#ffffff", 800);
    text(g, String(i.count), w / 2, y0 + 118, 76, INK, 800, "center"); text(g, i.count === 1 ? "case ready" : "cases ready", w / 2, y0 + 172, 22, MUTE, 600, "center");
    const press = Math.sin(t * 2.2) > 0.7 ? 3 : 0;
    fillR(g, w / 2 - 170, y0 + 216 + press, 340, 62, 14, GREEN); text(g, "Submit to insurer", w / 2, y0 + 248 + press, 25, "#fff", 800, "center");
    text(g, "Pressed by a person", w / 2, y0 + 310, 18, MUTE, 500, "center");
  },
  // the Mac mini's own screen: the browser it drives, and whether it is alive
  CvWorker(g, w, h, t, i) {
    const wk = i.worker; if (!wk) return;
    if (!wk.online) {
      g.fillStyle = "#14171c"; g.fillRect(0, 0, w, h);
      g.fillStyle = RED; g.beginPath(); g.arc(w / 2, h / 2 - 70, 34, 0, 7); g.fill(); text(g, "!", w / 2, h / 2 - 68, 46, "#fff", 800, "center");
      text(g, "WORKER OFFLINE", w / 2, h / 2 + 10, 46, "#ffffff", 800, "center");
      text(g, wk.seenAgoSec === null ? "It has never reported" : `Last seen ${wk.seenAgoSec < 90 ? `${wk.seenAgoSec} s` : wk.seenAgoSec < 5400 ? `${Math.round(wk.seenAgoSec / 60)} min` : `${Math.round(wk.seenAgoSec / 3600)} h`} ago`, w / 2, h / 2 + 62, 24, "#9aa4b2", 500, "center");
      return;
    }
    // the machine's own dials: processor, graphics, memory, and how many cases it has in hand out of how many it can take
    g.fillStyle = "#0f1722"; g.fillRect(0, 0, w, h);
    text(g, "Mac mini", 30, 44, 34, "#ffffff", 800); text(g, [wk.chip, wk.cores ? `${wk.cores} cores` : null].filter(Boolean).join(" · ") || "the worker", 30, 80, 19, "#9aa4b2", 500);
    g.fillStyle = "#25d07a"; g.beginPath(); g.arc(w - 150, 46, 9 + Math.sin(t * 4) * 1.5, 0, 7); g.fill(); text(g, "ONLINE", w - 132, 47, 22, "#25d07a", 800);
    const dial = (x: number, name: string, v: number | null, shown: string) => {
      const cy = 204, r = 70, a0 = Math.PI * 0.8, a1 = Math.PI * 2.2;
      g.lineCap = "round"; g.lineWidth = 16; g.strokeStyle = "#24344a"; g.beginPath(); g.arc(x, cy, r, a0, a1); g.stroke();
      if (v !== null) { g.strokeStyle = v > 85 ? RED : v > 65 ? AMBER : "#2f8fff"; g.beginPath(); g.arc(x, cy, r, a0, a0 + (a1 - a0) * Math.max(0.02, v / 100)); g.stroke(); }
      text(g, v === null ? "–" : shown, x, cy + 2, 34, "#ffffff", 800, "center"); text(g, name, x, cy + 62, 19, "#9fb0c3", 600, "center");
    };
    const pct = (v: number | null) => (v === null ? "" : `${Math.round(v)}%`), mem = wk.memUsedGb !== null && wk.memTotalGb ? (wk.memUsedGb / wk.memTotalGb) * 100 : null;
    dial(120, "CPU", wk.cpu, pct(wk.cpu)); dial(300, "GPU", wk.gpu, pct(wk.gpu)); dial(480, "Memory", mem, wk.memUsedGb !== null ? `${Math.round(wk.memUsedGb)} GB` : "");
    // one square per slot: lit = a case is being worked on in it
    const slots = wk.slots ?? Math.max(1, wk.busy), cols = Math.min(slots, 6), rows = Math.ceil(Math.min(slots, 24) / cols), cell = Math.min(34, 150 / rows - 6);
    text(g, "Workers", 690, 118, 19, "#9fb0c3", 600, "center");
    text(g, wk.slots === null ? String(wk.busy) : `${wk.busy} / ${wk.slots}`, 690, 160, 44, "#ffffff", 800, "center");
    for (let k = 0; k < Math.min(slots, 24); k++) {
      const x = 690 - (cols * (cell + 6) - 6) / 2 + (k % cols) * (cell + 6), y = 196 + Math.floor(k / cols) * (cell + 6);
      fillR(g, x, y, cell, cell, 7, k < wk.busy ? "#25d07a" : "#24344a");
    }
    text(g, wk.slots === null ? "working now" : "working / can run at once", 690, 196 + rows * (cell + 6) + 14, 15, "#9fb0c3", 500, "center");
    fillR(g, 24, h - 110, w - 48, 86, 14, "#16283b");
    text(g, "Now", 46, h - 82, 17, "#9fb0c3", 600); text(g, wk.doing ?? "Waiting for work", 46, h - 50, 27, "#ffffff", 700, "left", w - 300);
    text(g, "drives Merimen in Chrome", w - 46, h - 50, 17, "#9fb0c3", 500, "right");
  },
};

export function drawScreen(kind: ScreenKind, g: G, t: number, info: ScreenInfo) {
  const [w, h] = SCREEN_SIZE[kind];
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, h);
  // a step that is not working shows its page as it stands, not half way through
  DRAW[kind](g, w, h, info.light === "run" || kind === "CvWorker" || kind === "CvSubmit" ? t : info.light === "wait" ? 0.5 : info.light === "stop" ? 2.4 : 4.9, info);
  if (kind !== "CvWorker" && kind !== "CvSubmit") banner(g, w, h, info);
  g.restore();
}
