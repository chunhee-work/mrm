// Print how many PDF document rows a case has in Merimen (dsp_docview). usage: node listdocs_pdf.mjs <cid> <ext>
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const SESS = readFileSync(process.env.SESSF || 'session_base.txt', 'utf8').trim(); const [, , cid, ext] = process.argv;
const b = await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const page = await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${cid}&extid=${ext}&corole=4&` + SESS, { waitUntil: 'domcontentloaded' });
// review r4: a list that did not load (blank page, time-out, logged out) is -1 "not read", never 0 rows: with 0 every PDF of a
// put-back job was uploaded a second time. Loaded = a document row, or the page's own Upload Documents button (an empty list).
const loaded = await page.waitForFunction(() => /\d+\s[^]*Load (PDF|JPG)/.test(document.body.innerText) || /Upload Documents/i.test(document.body.innerText) || [...document.querySelectorAll('input')].some(e => /Upload Documents/i.test(e.value || '')), null, { timeout: 30000 }).then(() => true).catch(() => false); await page.waitForTimeout(1500);
if (!loaded) {
  const out = await page.evaluate(() => !!document.querySelector('input[type=password]') || /Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body.innerText)).catch(() => false);
  console.log(out ? 'LOGGEDOUT: the document list page shows the Merimen login' : '-1'); await page.close(); await b.close(); process.exit(0);
}
// a document row reads "<n>\t<date>\t<name>\t\tLoad PDF" (the page header row also contains the words, so require the row number first)
const n = await page.evaluate(() => [...document.querySelectorAll('tr')].filter(tr => (/^\s*\d+\s/.test(tr.innerText) && /Load PDF/.test(tr.innerText))).length);
if (process.env.LISTROWS) { // 2026-12-14: also print each PDF row's text (one line, "ROW: ...") so the caller can see WHICH documents are there
  const rows = await page.evaluate(() => [...document.querySelectorAll('tr')].filter(tr => (/^\s*\d+\s/.test(tr.innerText) && /Load PDF/.test(tr.innerText))).map(tr => tr.innerText.replace(/\s+/g, ' ').trim()));
  for (const r of rows) console.log('ROW: ' + r);
}
console.log(n); await page.close(); await b.close();
