import test from "node:test";
import assert from "node:assert/strict";
import { groupsOf, mixedRefused, sendPlan } from "./case-groups";

const f = (name: string) => new File(["x"], name);
const run = (rows: [string, string[]][]) => {
  const map = new Map<File, string[]>();
  const files = rows.map(([n, p]) => { const x = f(n); map.set(x, p); return x; });
  return groupsOf(files, (x) => map.get(x) ?? []).map((g) => [g.name, g.files.length]);
};

test("several folders dropped together: one group each", () => {
  assert.deepEqual(run([["a.pdf", ["CFE4197"]], ["b.jpg", ["CFE4197"]], ["c.pdf", ["JMS1491"]]]), [["CFE4197", 2], ["JMS1491", 1]]);
});
test("one parent folder holding case folders is looked through", () => {
  assert.deepEqual(run([["a.pdf", ["All", "CFE4197"]], ["b.pdf", ["All", "JMS1491"]], ["c.jpg", ["All", "JMS1491", "photos"]]]), [["CFE4197", 1], ["JMS1491", 2]]);
});
test("one case folder holding only Documents/ and Photos/ stays one case", () => {
  assert.deepEqual(run([["a.pdf", ["Claim123", "Documents"]], ["b.jpg", ["Claim123", "Photos"]]]), [["Claim123", 2]]);
});
test("a folder whose case folders each hold a PDF is looked through even with sub-folders", () => {
  assert.deepEqual(run([["a.pdf", ["All", "A"]], ["b.pdf", ["All", "B", "docs"]], ["c.jpg", ["All", "B", "photos"]]]), [["A", 1], ["B", 2]]);
});
test("a folder where only some cars have documents yet is still split, the rest is reported on its own", () => {
  assert.deepEqual(run([["a.pdf", ["All", "A"]], ["b.pdf", ["All", "B"]], ["c.jpg", ["All", "C"]]]), [["A", 1], ["B", 1], ["C", 1]]);
});
test("a single case folder with sub-folders stays one group", () => {
  assert.deepEqual(run([["a.pdf", ["WUH1984"]], ["b.jpg", ["WUH1984", "photos"]]]), [["WUH1984", 2]]);
});
test("loose files are a group with an empty name", () => {
  assert.deepEqual(run([["a.pdf", ["CFE4197"]], ["b.pdf", []]]), [["CFE4197", 1], ["", 1]]);
});
test("no folders at all: one unnamed group", () => {
  assert.deepEqual(run([["a.pdf", []], ["b.pdf", []]]), [["", 2]]);
});
test("review r15: a loose document beside two car folders is left in the unnamed group (the form refuses it)", () => {
  assert.deepEqual(run([["a.pdf", ["All", "A"]], ["b.pdf", ["All", "B"]], ["list.pdf", ["All"]]]), [["A", 1], ["B", 1], ["", 1]]);
});
test("review r14: a loose photo in the parent is looked through and left in the unnamed group", () => {
  assert.deepEqual(run([["a.pdf", ["All", "A"]], ["b.pdf", ["All", "B"]], ["x.jpg", ["All"]]]), [["A", 1], ["B", 1], ["", 1]]);
});
test("review r14: a wrapper folder around the car folders is looked through", () => {
  assert.deepEqual(run([["a.pdf", ["X", "X", "CAR1"]], ["b.pdf", ["X", "X", "CAR2"]]]), [["CAR1", 1], ["CAR2", 1]]);
});
test("review r14: a wrapper around one car stays one case named by the top folder", () => {
  assert.deepEqual(run([["a.pdf", ["X", "Docs"]], ["b.jpg", ["X", "Docs", "photos"]]]), [["X", 2]]);
});
test("review r15: a loose PDF beside two document sub-folders is ambiguous: split with an unnamed group (refused)", () => {
  assert.deepEqual(run([["claim.pdf", ["CAR"]], ["a.pdf", ["CAR", "police"]], ["b.pdf", ["CAR", "rc"]]]), [["", 1], ["police", 1], ["rc", 1]]);
});
test("review r15: a loose PDF beside one document sub-folder stays one case", () => {
  assert.deepEqual(run([["claim.pdf", ["CAR"]], ["a.pdf", ["CAR", "police"]], ["b.jpg", ["CAR", "photos"]]]), [["CAR", 3]]);
});
test("review r15: a loose photo beside a wrapper does not merge the cars below it", () => {
  assert.deepEqual(run([["x.jpg", ["X"]], ["a.pdf", ["X", "All", "A"]], ["b.pdf", ["X", "All", "B"]]]), [["", 1], ["A", 1], ["B", 1]]);
});
test("review r16: a PDF beside a photo folder is one named group plus the loose PDF (the form keeps it one case)", () => {
  assert.deepEqual(run([["claim.pdf", []], ["x.jpg", ["Photos"]]]), [["", 1], ["Photos", 1]]);
});
const refused = (rows: [string, string[]][]) => {
  const map = new Map<File, string[]>();
  const files = rows.map(([n, p]) => { const x = f(n); map.set(x, p); return x; });
  return mixedRefused(groupsOf(files, (x) => map.get(x) ?? []), (x) => /\.(pdf|zip)$/i.test(x.name), (x) => map.get(x) ?? []);
};
test("review r17: a loose PDF beside a Photos folder is one case (not refused)", () => {
  assert.equal(refused([["claim.pdf", []], ["x.jpg", ["Photos"]]]), false);
});
test("review r17: a car folder with a PDF beside a loose PDF of another car is refused", () => {
  assert.equal(refused([["claim.pdf", ["CFE4197"]], ["JMS1491.pdf", []]]), true);
});
test("review r17: two car folders beside a loose file are refused; folders alone are not", () => {
  assert.equal(refused([["a.pdf", ["CFE4197"]], ["b.pdf", ["JMS1491"]], ["x.jpg", []]]), true);
  assert.equal(refused([["a.pdf", ["CFE4197"]], ["b.pdf", ["JMS1491"]]]), false);
});
test("review r18: a loose photo beside a wrapper folder of two cars is refused", () => {
  assert.equal(refused([["x.jpg", []], ["a.pdf", ["All", "A"]], ["b.pdf", ["All", "B"]]]), true);
  assert.equal(refused([["x.jpg", []], ["a.pdf", ["CAR", "Docs"]], ["b.jpg", ["CAR", "Photos"]]]), false);
});
test("review r19: a wrapper folder of two cars beside another car folder is refused, never one case of two cars", () => {
  assert.equal(refused([["a.pdf", ["CFE4197"]], ["b.pdf", ["Batch2", "JMS1491"]], ["c.pdf", ["Batch2", "ABC1234"]]]), true);
  assert.equal(refused([["a.pdf", ["All", "CFE4197"]], ["b.pdf", ["All", "Batch2", "JMS1491"]], ["c.pdf", ["All", "Batch2", "ABC1234"]]]), true);
  assert.equal(refused([["a.pdf", ["CFE4197", "Docs"]], ["p.jpg", ["CFE4197", "Photos"]], ["b.pdf", ["JMS1491"]]]), false);
});
test("review r19: one car folder with two document sub-folders beside a loose photo is refused (looks like two cars)", () => {
  assert.equal(refused([["p.pdf", ["CAR", "police"]], ["r.pdf", ["CAR", "rc"]], ["x.jpg", []]]), true);
});
const plan = (rows: [string, string[]][]) => {
  const map = new Map<File, string[]>();
  const files = rows.map(([n, p]) => { const x = f(n); map.set(x, p); return x; });
  const pathOf = (x: File) => map.get(x) ?? [];
  return sendPlan(groupsOf(files, pathOf), (x) => /\.(pdf|zip)$/i.test(x.name), pathOf);
};
test("review r20: Upload refuses a wrapper of two cars beside another car folder before it sends one case per folder", () => {
  assert.equal(plan([["a.pdf", ["CFE4197"]], ["b.pdf", ["Batch2", "JMS1491"]], ["c.pdf", ["Batch2", "ABC1234"]]]), "refuse");
  assert.equal(plan([["a.pdf", ["All", "CFE4197"]], ["b.pdf", ["All", "Batch2", "JMS1491"]], ["c.pdf", ["All", "Batch2", "ABC1234"]]]), "refuse");
  assert.equal(plan([["a.pdf", ["CFE4197"]], ["b.pdf", ["JMS1491"]]]), "groups");
  assert.equal(plan([["claim.pdf", []], ["x.jpg", ["Photos"]]]), "one");
});
test("review r20: one car folder with police/ and rc/ (not plates) is refused; plate folders inside one folder still split", () => {
  assert.equal(plan([["p.pdf", ["CAR", "police"]], ["r.pdf", ["CAR", "rc"]], ["x.jpg", ["CAR", "Photos"]]]), "refuse");
  assert.equal(plan([["a.pdf", ["All", "CFE4197"]], ["b.pdf", ["All", "JMS1491"]]]), "groups");
  assert.equal(plan([["a.pdf", ["Ahmad"]], ["b.pdf", ["Siti"]]]), "groups"); // folders dropped side by side: the user's own split
});
test("review r21: one plate-named folder holding Police/ and Claim/ is that one car (one case, not refused)", () => {
  assert.equal(plan([["r.pdf", ["CFE4197", "Police"]], ["f.pdf", ["CFE4197", "Claim"]], ["x.jpg", ["CFE4197", "Photos"]]]), "one");
  assert.equal(plan([["a.pdf", ["CFE4197", "JMS1491"]], ["b.pdf", ["CFE4197", "ABC1234"]]]), "groups");
});

test("review r22: a plate folder with its photos loose beside Police/ and Claim/, or papers in KP1/ KP2/ or RC 1/, is that one car", () => {
  assert.equal(plan([["x.jpg", ["CFE4197"]], ["r.pdf", ["CFE4197", "Police"]], ["f.pdf", ["CFE4197", "Claim"]]]), "one");
  assert.equal(plan([["rc.pdf", ["CFE4197"]], ["r.pdf", ["CFE4197", "Police"]], ["f.pdf", ["CFE4197", "Claim"]]]), "one");
  assert.equal(plan([["a.pdf", ["WA1234B", "KP1"]], ["b.pdf", ["WA1234B", "KP2"]], ["x.jpg", ["WA1234B", "Photos"]]]), "one");
  assert.equal(plan([["a.pdf", ["WA1234B", "RC 1"]], ["b.pdf", ["WA1234B", "Police"]]]), "one");
  assert.equal(plan([["a.pdf", ["CFE4197", "W88"]], ["b.pdf", ["CFE4197", "VCE12"]]]), "one"); // review r24: the zip rule (3+ digits), as a zip of the same layout
  assert.equal(plan([["a.pdf", ["CFE4197", "P1"]], ["b.pdf", ["CFE4197", "P2"]]]), "one"); // review r24: numbered parts of one car
  assert.equal(plan([["a.pdf", ["CFE4197", "TP1"]], ["b.pdf", ["CFE4197", "TP2"]], ["x.jpg", ["CFE4197", "Photos"]]]), "one");
  assert.notEqual(plan([["a.pdf", ["CFE4197", "WXY123"]], ["b.pdf", ["CFE4197", "VCE1234"]]]), "one"); // two real plates stay two cars
  assert.equal(plan([["a.pdf", ["CFE4197", "Police"]], ["b.pdf", ["CFE4197", "VCE1234"]]]), "one"); // review r25: one third-party plate folder, as the zip
  assert.equal(plan([["c.pdf", ["WA1234B"]], ["a.pdf", ["WA1234B", "NCH5773"]], ["b.pdf", ["WA1234B", "DCD4004"]]]), "one"); // own files loose: that car, as the zip
});
