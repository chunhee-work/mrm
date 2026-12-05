import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
import { pollUntil, pollUntilNavigated } from './waitready.mjs';
const [,,CID,EXT,SESSF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});
await pollUntil(page,()=>!![...document.querySelectorAll('td[onclick]')].find(e=>/MClk/.test(e.getAttribute('onclick'))&&/^Next/.test(e.textContent.trim())),{timeout:5000});
let prevUrl=page.url();
await page.evaluate(()=>{const t=[...document.querySelectorAll('td[onclick]')].find(e=>/MClk/.test(e.getAttribute('onclick'))&&/^Next/.test(e.textContent.trim()));t.click();});
await pollUntilNavigated(page,prevUrl,{timeout:4000});
for(let i=0;i<3;i++){
  prevUrl=page.url();
  const a=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null);if(t){t.click();return 1}return 0});
  if(!a)break;
  await pollUntilNavigated(page,prevUrl,{timeout:6000});
  // Apply & Submit is where Merimen assigns catalogue reference prices to the
  // selected parts; a trailing AJAX price-lookup can still be in flight after
  // the page itself reports readyState===complete, so give the network a
  // chance to go idle before the next click/read.
  await page.waitForLoadState('networkidle',{timeout:2000}).catch(()=>{});
}
// settle: give the final page's own JS a moment after navigation/readyState before we read its URL for logging
await pollUntil(page,()=>document.readyState==='complete',{timeout:5000,settle:300});
await page.waitForLoadState('networkidle',{timeout:2000}).catch(()=>{});
console.log('at',(page.url().match(/fuseaction=([a-z_]+)/)||[])[1]);await page.close();await b.close();
