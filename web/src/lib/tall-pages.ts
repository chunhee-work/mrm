import { PDFDocument } from "pdf-lib";

/**
 * Owner 2026-12-11 (WUH1984): a phone scan app (CamScanner) can save several A4 sheets as ONE very tall page (here 1000 x 6979 pt: the
 * Keputusan, both police reports, the sketch and the police photos on page 3). The model sees each PDF page as one picture, so that
 * page was shrunk until no word could be read and the case went "pending: Police report" although the report was there.
 *
 * Every page taller than `ratio` x its width is cut into slices of about one A4 page (height = width x 1.414), top to bottom, each slice
 * overlapping the next by `overlap` of a slice so a line cut at the edge is whole on one of them. Only the copy sent to the reader is
 * cut: the stored file (uploaded to Merimen) stays as it is. A file with no tall page comes back unchanged (same bytes).
 */
export async function splitTallPages(pdf: Buffer, ratio = 2.2, overlap = 0.04): Promise<Buffer> {
  try {
    return await split(pdf, ratio, overlap);
  } catch {
    return pdf;   // a PDF pdf-lib cannot open or cut goes to the reader as before (the model may still read it)
  }
}

async function split(pdf: Buffer, ratio: number, overlap: number): Promise<Buffer> {
  const src = await PDFDocument.load(pdf, { ignoreEncryption: true, updateMetadata: false });
  const sizes = src.getPages().map((p) => { const b = p.getMediaBox(); return { x: b.x, y: b.y, w: b.width, h: b.height }; });
  if (!sizes.some((s) => s.h > s.w * ratio)) return pdf;
  const out = await PDFDocument.create();
  // one copyPages call per source page keeps that page's images shared between its slices (not copied once per slice)
  for (let i = 0; i < sizes.length; i++) {
    const { x, y, w, h } = sizes[i];
    if (h <= w * ratio) {
      const [p] = await out.copyPages(src, [i]);
      out.addPage(p);
      continue;
    }
    const slice = w * 1.414, step = slice * (1 - overlap);
    const n = Math.max(1, Math.ceil((h - slice) / step) + 1);
    const copies = await out.copyPages(src, Array(n).fill(i));
    copies.forEach((p, k) => {
      const top = y + h - k * step;                  // PDF y grows upwards: the first slice is the top of the page
      const bottom = Math.max(y, top - slice);
      p.setMediaBox(x, bottom, w, top - bottom);
      p.setCropBox(x, bottom, w, top - bottom);
      out.addPage(p);
    });
  }
  return Buffer.from(await out.save());
}
