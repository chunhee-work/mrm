// Real (not mocked) check that the API accepts the output schemas of the step-1 reader and of the second check.
// PR #282 added three fields to the reader schema; the API answered "The compiled grammar is too large" and EVERY case failed at step 1, but the
// site's tests mock the API and could not see it. This sends one tiny request per schema (no document, no personal data) and fails when the API refuses it.
// Needs ANTHROPIC_API_KEY_APP (or ANTHROPIC_API_KEY). Without a key: skipped, unless REQUIRE_API_CHECK=1 (then it fails).
import { schemaCompileError, zodOutputFormat } from "../src/lib/claude";
import { CaseData } from "../src/lib/read-docs";
import { Answer } from "../src/lib/second-check";

async function main() {
  if (!(process.env.ANTHROPIC_API_KEY_APP || process.env.ANTHROPIC_API_KEY)) {
    if (process.env.REQUIRE_API_CHECK === "1") { console.error("check:schema: no API key, and REQUIRE_API_CHECK=1"); process.exit(1); }
    console.log("check:schema: no API key, skipped"); return;
  }
  let bad = 0;
  for (const [name, schema] of [["reader (CaseData)", CaseData], ["second check (Answer)", Answer]] as const) {
    const err = await schemaCompileError(zodOutputFormat(schema as never));
    if (err) { bad++; console.error(`check:schema: ${name} is refused by the API: ${err}`); } else console.log(`check:schema: ${name} compiles`);
  }
  if (bad) process.exit(1);
}
main().catch((e) => { console.error("check:schema: could not ask the API:", e instanceof Error ? e.message : e); process.exit(1); });
