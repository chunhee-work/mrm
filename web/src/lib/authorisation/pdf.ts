import "server-only";
import { PDFDocument, StandardFonts, rgb, type PDFFont } from "pdf-lib";

// One A4 page (more if the text is long): the stored snapshot, word for word. Helvetica cannot print every letter, so a
// letter it cannot draw (a Chinese name, say) becomes "?" in the PDF; the stored text keeps the original.
export async function authorisationPdf(text: string): Promise<Uint8Array> {
  const pdf = await PDFDocument.create();
  const font = await pdf.embedFont(StandardFonts.Helvetica);
  const bold = await pdf.embedFont(StandardFonts.HelveticaBold);
  const ok = new Set(font.getCharacterSet());
  const safe = (s: string) => Array.from(s).map((c) => (ok.has(c.codePointAt(0)!) ? c : "?")).join("");
  const W = 595.28, H = 841.89, M = 56, size = 11, lead = 16;
  const wrap = (line: string, f: PDFFont, sz: number): string[] => {
    const out: string[] = []; let cur = "";
    // a word wider than the page (a long name typed without spaces) is cut into pieces that fit
    const words = line.split(" ").flatMap((w) => {
      if (f.widthOfTextAtSize(w, sz) <= W - 2 * M) return [w];
      const parts: string[] = []; let cut = "";
      for (const c of Array.from(w)) { if (f.widthOfTextAtSize(cut + c, sz) > W - 2 * M) { parts.push(cut); cut = ""; } cut += c; }
      return [...parts, cut];
    });
    for (const word of words) {
      const t = cur ? `${cur} ${word}` : word;
      if (f.widthOfTextAtSize(t, sz) > W - 2 * M && cur) { out.push(cur); cur = word; } else cur = t;
    }
    out.push(cur);
    return out;
  };
  let page = pdf.addPage([W, H]);
  let y = H - M;
  const lines = text.split("\n");
  lines.forEach((raw, i) => {
    const title = i === 0;
    const f = title ? bold : font, sz = title ? 16 : size;
    for (const l of wrap(safe(raw), f, sz)) {
      if (y < M) { page = pdf.addPage([W, H]); y = H - M; }
      if (l) page.drawText(l, { x: M, y, size: sz, font: f, color: rgb(0.1, 0.1, 0.1) });
      y -= title ? 26 : lead;
    }
  });
  return pdf.save();
}
