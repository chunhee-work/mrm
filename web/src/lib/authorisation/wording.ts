// The customer authorisation wording (plan #330). Pure text, no database: the page shows it, the signing stores a snapshot of it,
// the PDF prints that snapshot. Changing any sentence means a new WORDING_VERSION (older signed rows keep their own text).
export const WORDING_VERSION = "auth-1";
export type Loc = "en" | "zh" | "ms";
export const LOCALES: Loc[] = ["en", "zh", "ms"];
export const asLoc = (v: unknown): Loc => (v === "zh" || v === "ms" ? v : "en");

type Words = { title: string; lead: string; items: string[]; paras: string[]; confirm: string; tick: string };

const W: Record<Loc, Words> = {
  en: {
    title: "Authorisation to use our Merimen login",
    lead: "We, {firm}, authorise Autopilotclaim to:",
    items: [
      "Store our Merimen login in encrypted form.",
      "Use it only to prepare motor claim cases in our own Merimen account on our behalf: creating the case, filling the Adjuster Report, uploading documents and photos, and preparing the estimate.",
      "Log in again automatically when Merimen logs the session out.",
    ],
    paras: [
      "Autopilotclaim will never submit a claim to the insurer. A person from our company reviews each case and submits it in Merimen.",
      "Autopilotclaim will not use our login for anything else, will not show it to anyone, and will not share it with other customers.",
      "We can delete the saved login at any time on the Details page. Our authorisation ends at that moment, and Autopilotclaim stops using the login.",
    ],
    confirm: "We confirm that the person agreeing below is allowed to give this authorisation for our company.",
    tick: "I have read and agree to this authorisation on behalf of my company.",
  },
  zh: {
    title: "使用我司 Merimen 登录的授权书",
    lead: "我司 {firm} 授权 Autopilotclaim：",
    items: [
      "以加密方式保存我司的 Merimen 登录。",
      "仅用于代表我司，在我司自己的 Merimen 账号内准备汽车理赔案件：建立案件、填写 Adjuster Report、上传文件和照片、准备估价。",
      "当 Merimen 把登录状态踢出时，自动重新登录。",
    ],
    paras: [
      "Autopilotclaim 绝不会向保险公司提交理赔。我司的人会检查每个案件，并在 Merimen 里自行提交。",
      "Autopilotclaim 不会把我司的登录用于其他用途，不会给任何人看，也不会与其他客户共用。",
      "我司可随时在“资料”页面删除已保存的登录。删除的那一刻，本授权即终止，Autopilotclaim 停止使用该登录。",
    ],
    confirm: "我司确认，下方同意的人有权代表我司给出本授权。",
    tick: "我已阅读并代表我的公司同意本授权。",
  },
  ms: {
    title: "Kebenaran menggunakan log masuk Merimen kami",
    lead: "Kami, {firm}, membenarkan Autopilotclaim untuk:",
    items: [
      "Menyimpan log masuk Merimen kami dalam bentuk disulitkan.",
      "Menggunakannya hanya untuk menyediakan kes tuntutan motor dalam akaun Merimen kami sendiri bagi pihak kami: mencipta kes, mengisi Adjuster Report, memuat naik dokumen dan gambar, serta menyediakan anggaran.",
      "Log masuk semula secara automatik apabila Merimen mengeluarkan sesi.",
    ],
    paras: [
      "Autopilotclaim tidak akan sekali-kali menghantar tuntutan kepada syarikat insurans. Seorang daripada syarikat kami menyemak setiap kes dan menghantarnya sendiri dalam Merimen.",
      "Autopilotclaim tidak akan menggunakan log masuk kami untuk perkara lain, tidak akan menunjukkannya kepada sesiapa, dan tidak akan berkongsi dengan pelanggan lain.",
      "Kami boleh memadam log masuk yang disimpan pada bila-bila masa di halaman Butiran. Kebenaran kami tamat pada saat itu, dan Autopilotclaim berhenti menggunakan log masuk tersebut.",
    ],
    confirm: "Kami mengesahkan bahawa orang yang bersetuju di bawah dibenarkan memberi kebenaran ini bagi pihak syarikat kami.",
    tick: "Saya telah membaca dan bersetuju dengan kebenaran ini bagi pihak syarikat saya.",
  },
};

const LABELS: Record<Loc, { by: string; email: string; at: string; ssm: string; version: string }> = {
  en: { by: "Agreed by", email: "Account email", at: "Date and time", ssm: "Registration no.", version: "Wording version" },
  zh: { by: "同意人", email: "账号邮箱", at: "日期和时间", ssm: "注册号", version: "文本版本" },
  ms: { by: "Dipersetujui oleh", email: "E-mel akaun", at: "Tarikh dan masa", ssm: "No. pendaftaran", version: "Versi teks" },
};

export const wordingTitle = (loc: Loc) => W[loc].title;
export const wordingTick = (loc: Loc) => W[loc].tick;

/** The authorisation as a list of blocks, with the firm's name put in. Used by the page and by the stored snapshot. */
export function wordingBlocks(loc: Loc, firm: string) {
  const w = W[loc];
  const name = firm.trim() || (loc === "zh" ? "［公司名称］" : loc === "ms" ? "[Nama syarikat]" : "[Company name]");
  return { title: w.title, lead: w.lead.replace("{firm}", () => name), items: w.items, paras: [...w.paras, w.confirm] };
}

export type Signer = { firmName: string; ssmNo?: string | null; signerName: string; signerPosition: string; accountEmail: string };

/** The plain text stored with the signature: wording first, then who agreed. The PDF prints exactly this. */
export function snapshotText(loc: Loc, s: Signer, agreedAt: Date): string {
  const b = wordingBlocks(loc, s.firmName);
  const L = LABELS[loc];
  const when = new Intl.DateTimeFormat(loc === "zh" ? "zh-CN" : loc === "ms" ? "ms-MY" : "en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kuala_Lumpur" }).format(agreedAt) + " MYT";
  return [
    b.title, "",
    b.lead, ...b.items.map((t, i) => `${i + 1}. ${t}`), "",
    ...b.paras.flatMap((p) => [p, ""]),
    `${L.by}: ${s.signerName}, ${s.signerPosition}`,
    ...(s.ssmNo ? [`${L.ssm}: ${s.ssmNo}`] : []),
    `${L.email}: ${s.accountEmail}`,
    `${L.at}: ${when}`,
    `${L.version}: ${WORDING_VERSION}`,
  ].join("\n");
}

const clean = (v: unknown, max: number) => (typeof v === "string" ? v.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, max) : "");

/** Checks what the form sent. Returns the cleaned fields or the name of the first wrong field. */
export function cleanSigning(b: unknown): { ok: true; firmName: string; ssmNo: string | null; signerName: string; signerPosition: string} | { ok: false; field: string } {
  const o = (b ?? {}) as Record<string, unknown>;
  const firmName = clean(o.firmName, 120), signerName = clean(o.signerName, 80), signerPosition = clean(o.signerPosition, 60);
  const ssmNo = clean(o.ssmNo, 40) || null;
  if (firmName.length < 2) return { ok: false, field: "firmName" };
  if (signerName.length < 2) return { ok: false, field: "signerName" };
  if (signerPosition.length < 2) return { ok: false, field: "signerPosition" };
  if (o.agree !== true) return { ok: false, field: "agree" };
  return { ok: true, firmName, ssmNo, signerName, signerPosition };
}
