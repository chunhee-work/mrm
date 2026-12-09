// The insurers of Merimen's dropdown (ddlbInsurer / ddlb3INSCOID) with the option text Merimen shows and its COID (the values a past batch
// really used; names as tools/step1/formats.json insurer_coid writes them). No imports: safe in the browser and in tests. The worker keeps the same table in worker/autopilot_worker/create_spec.py
// (INSURERS); a change here is a change there. Most specific rule first.
export type MerimenInsurer = { coid: string; text: string };
const T: [RegExp, MerimenInsurer][] = [
  [/etiqa.*takaful|takaful.*etiqa|maybank.*takaful/i, { coid: "9516", text: "Etiqa General Takaful Berhad" }],
  [/etiqa|maybank.*general/i, { coid: "9517", text: "Etiqa General Insurance Berhad" }],
  [/zurich.*takaful|takaful.*zurich/i, { coid: "9616", text: "Zurich General Takaful Malaysia Berhad" }],
  [/zurich/i, { coid: "70", text: "Zurich General Insurance Malaysia Berhad" }],
  [/allianz/i, { coid: "35", text: "Allianz General Insurance Company (Malaysia) Berhad" }],
  [/liberty/i, { coid: "61", text: "Liberty General Insurance Berhad" }],
  [/ikhlas/i, { coid: "1713", text: "Takaful Ikhlas General Berhad" }],
  [/takaful\s+malaysia|syarikat\s+takaful/i, { coid: "72", text: "Syarikat Takaful Malaysia Am Berhad" }],
  [/^(?!.*motor insurance pool).*generali/i, { coid: "37", text: "Generali Insurance Malaysia Berhad" }],
  [/sompo|berjaya\s+general/i, { coid: "32", text: "Berjaya Sompo Insurance Berhad" }],
  [/hong\s*leong.*(?:msig|takaful)|(?:msig|takaful).*hong\s*leong/i, { coid: "8070", text: "Hong Leong MSIG Takaful Berhad" }],
  [/msig|mitsui\s+sumitomo/i, { coid: "44", text: "MSIG Insurance (Malaysia) Bhd" }],
  [/\brhb\b/i, { coid: "67", text: "RHB Insurance Berhad" }],
  [/tokio/i, { coid: "64", text: "Tokio Marine Insurans (Malaysia) Berhad" }],
  [/\baig\b/i, { coid: "29", text: "AIG Malaysia Insurance Berhad" }],
  [/pacific\s*(?:&|and)\s*orient|\bp\s*&\s*o\b/i, { coid: "38", text: "Pacific & Orient Insurance Co.Berhad" }],
  [/the\s+pacific|pacific\s+insurance/i, { coid: "57", text: "The Pacific Insurance Bhd" }],
  [/lonpac/i, { coid: "34", text: "Lonpac Insurance Berhad" }],
  [/\btune\b/i, { coid: "46", text: "Tune Insurance Malaysia Berhad" }],
  [/\baia\b/i, { coid: "77", text: "AIA General Berhad" }],
  [/chubb/i, { coid: "50", text: "Chubb Insurance Malaysia Berhad" }],
  [/great\s+eastern/i, { coid: "69", text: "Great Eastern General Insurance (Malaysia) Berhad" }],
  [/progressive\s+insurance/i, { coid: "40", text: "Progressive Insurance Bhd" }],
  [/\bqbe\b/i, { coid: "41", text: "QBE Insurance (Malaysia) Berhad" }],
  [/prudential.*takaful|\bbsn\b.*takaful/i, { coid: "3062", text: "Prudential BSN Takaful Berhad" }],
  [/sun\s*life.*takaful/i, { coid: "2622", text: "Sun Life Malaysia Takaful Berhad" }],
];
export function merimenInsurer(text: string): MerimenInsurer | null {
  for (const [rx, v] of T) if (rx.test(text || "")) return v;
  return null;
}
