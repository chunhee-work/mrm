import { test } from "node:test";
import assert from "node:assert/strict";
import { PDFDocument } from "pdf-lib";
import { splitTallPages } from "./tall-pages";

const make = async (sizes: [number, number][]) => {
  const d = await PDFDocument.create();
  for (const [w, h] of sizes) d.addPage([w, h]);
  return Buffer.from(await d.save());
};
const sizesOf = async (b: Buffer) => (await PDFDocument.load(b)).getPages().map((p) => { const m = p.getMediaBox(); return [Math.round(m.width), Math.round(m.height), Math.round(m.y)]; });

test("tall pages: a file with only normal pages comes back as the same bytes", async () => {
  const a = await make([[612, 792], [595, 842], [842, 595]]);
  assert.equal(await splitTallPages(a), a);
});

test("tall pages: a 1000 x 6979 scan page (WUH1984) is cut into A4-sized slices, top first, the other pages kept in order", async () => {
  const out = await splitTallPages(await make([[612, 792], [1000, 6979], [595, 842]]));
  const s = await sizesOf(out);
  assert.deepEqual(s[0], [612, 792, 0]);
  assert.deepEqual(s[s.length - 1], [595, 842, 0]);
  const slices = s.slice(1, -1);
  assert.ok(slices.length >= 5, `slices: ${slices.length}`);
  assert.ok(slices.every(([w, h]) => w === 1000 && h <= 1414), JSON.stringify(slices));
  assert.ok(slices[0][2] > slices[1][2], "the first slice is the top of the page");
  assert.equal(Math.min(...slices.map((x) => x[2])), 0, "the last slice reaches the bottom");
  // neighbouring slices overlap, so a line cut at the edge is whole on one of them
  for (let k = 1; k < slices.length; k++) assert.ok(slices[k][2] + slices[k][1] > slices[k - 1][2], `slice ${k} overlaps the one above`);
});

test("tall pages: a file pdf-lib cannot open goes on unchanged", async () => {
  const junk = Buffer.from("%PDF-1.4 not really a pdf");
  assert.equal(await splitTallPages(junk), junk);
});
