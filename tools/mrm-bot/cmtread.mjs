// print every row comment as {"<display name>": "<comment>"} (same reader as setcmt VERIFY). usage: node cmtread.mjs <cid> <ext>
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { detailsReady } from './waitready.mjs';
const [,,CID,EXT]=process.argv;const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`,{waitUntil:'domcontentloaded'});await detailsReady(page);
// review r4: a page that did not load has no row counter: say so (not JSON), never "[]" = "no comments" (finish.py then wrote
// its own comments over the ones on the page)
if(!(await page.evaluate(()=>!!document.querySelector('[name=PROWCNT]')).catch(()=>false))){console.log((await page.evaluate(()=>!!document.querySelector('input[type=password]')).catch(()=>false))?'LOGGEDOUT':'NOTLOADED');await page.close();await b.close();process.exit(0);}
console.log(JSON.stringify(await page.evaluate(()=>[...document.querySelectorAll('input.clsCmmt')].map(c=>{const td=c.closest('td');return [(((td&&td.childNodes[0])||{}).textContent||'').trim(),c.value]}))));await page.close();await b.close();
