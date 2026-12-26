import type { Lang } from "./i18n";

/**
 * Words of the scroll journey on the landing page. Four stops, one word and one line each.
 * A line comes in pieces: it may break between two pieces, not inside one, and each piece comes in on its own.
 */
export type JourneyCopy = {
  h1: [string, string];
  sub: string;
  skip: string;
  steps: { word: string; line: string[] }[];
};

export const JOURNEY: Record<Lang, JourneyCopy> = {
  en: {
    h1: ["Claims on", "autopilot."],
    sub: "For Malaysian motor claim adjusters.",
    skip: "Skip the animation",
    steps: [
      { word: "Upload", line: ["Drop in", "the case file."] },
      { word: "Scan", line: ["Every document read.", "Every photo named."] },
      { word: "Autopilot", line: ["The case keys itself", "into your Merimen."] },
      { word: "Done", line: ["About 5 minutes.", "By hand, 15 to 20."] },
    ],
  },
  zh: {
    h1: ["理赔录入，", "自动完成。"],
    sub: "为马来西亚车险理算师而做。",
    skip: "跳过动画",
    steps: [
      { word: "上传", line: ["把案件资料", "放进来。"] },
      { word: "扫描", line: ["每份文件读完，", "每张照片命名。"] },
      { word: "自动录入", line: ["案件自动录入", "你的 Merimen。"] },
      { word: "完成", line: ["约 5 分钟。", "人手要 15 到 20 分钟。"] },
    ],
  },
  ms: {
    h1: ["Tuntutan secara", "autopilot."],
    sub: "Untuk adjuster tuntutan motor di Malaysia.",
    skip: "Langkau animasi",
    steps: [
      { word: "Muat naik", line: ["Masukkan", "fail kes."] },
      { word: "Imbas", line: ["Setiap dokumen dibaca.", "Setiap foto dinamakan."] },
      { word: "Autopilot", line: ["Kes dimasukkan sendiri", "ke Merimen anda."] },
      { word: "Selesai", line: ["Kira-kira 5 minit.", "Secara manual, 15 hingga 20."] },
    ],
  },
};

/** What goes between two pieces of a line: a space, or nothing where the writing uses none (after a Chinese character or mark). */
export const gap = (before: string) => (/[\u3000-\u9fff\uff00-\uffef]$/.test(before) ? "" : " ");
