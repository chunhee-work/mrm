// Print how many PDF document rows a case has in Merimen (dsp_docview). usage: node listdocs_pdf.mjs <cid> <ext>
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const SESS = readFileSync(process.env.SESSF || 'session_base.txt', 'utf8').trim(); const [, , cid, ext] = process.argv;
const b = await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const page = await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${cid}&extid=${ext}&corole=4&` + SESS, { waitUntil: 'domcontentloaded' });
// review r4: a list that did not load (blank page, time-out, logged out) is -1 "not read", never 0 rows: with 0 every PDF of a
// put-back job was uploaded a second time. Loaded = a document row, or the page's own Upload Documents button / its footer (an empty list).
// 2026-12-22 speed job (Mac): it waited up to 30 s for a first "Load PDF / Load JPG" row. Now the list is believed when the page is loaded and its row
// count stands still: 0.7 s with rows, 2.5 s for an empty list that shows its footer, 5 s when only its Upload Documents button is there (0 here means "send the documents", so it waits longer).
// Neither of them = not loaded: read on to the 30 s ceiling, then -1 (review r4).
// a document row reads "<n>\t<date>\t<name>\t\tLoad PDF" (the page header row also contains the words, so require the row number first)
let s = null, last = -1, since = Date.now(), ok = false;
for (const t0 = Date.now(); Date.now() - t0 < 30000; await page.waitForTimeout(150)) {
  s = await page.evaluate(() => { const body = document.body.innerText, R = [...document.querySelectorAll('tr')].map((tr) => tr.innerText).filter((x) => /^\s*\d+\s/.test(x));
    const all = R.filter((x) => /Load (PDF|JPG)/.test(x)).length;
    return { login: !!document.querySelector('input[type=password]') || (!all && /Not Logged|Session Timeout|Please login|User Not Logged/i.test(body)), all,
      rows: R.filter((x) => /Load PDF/.test(x)).map((x) => x.replace(/\s+/g, ' ').trim()),
      foot: /Documentation 1 per page/.test(body), empty: /Documentation 1 per page/.test(body) || /Upload Documents/i.test(body) || [...document.querySelectorAll('input')].some((e) => /Upload Documents/i.test(e.value || '')),
      done: document.readyState === 'complete' }; }).catch(() => null);
  if (!s) continue;
  if (s.login) break;
  if (s.all !== last) { last = s.all; since = Date.now(); }
  if (s.done && (s.all || s.empty) && Date.now() - since >= (s.all ? 700 : s.foot ? 2500 : 5000)) { ok = true; break; }
}
if (!ok) {
  if (!s?.login) console.error('listdocs_pdf: the list did not load or stand still in 30 s');
  console.log(s?.login ? 'LOGGEDOUT: the document list page shows the Merimen login' : '-1'); await page.close(); await b.close(); process.exit(0);
}
if (process.env.LISTROWS) for (const r of s.rows) console.log('ROW: ' + r); // 2026-12-14: also print each PDF row's text (one line, "ROW: ...") so the caller can see WHICH documents are there
console.log(s.rows.length); await page.close(); await b.close();
