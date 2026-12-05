import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
import { pollUntil, pollUntilNavigated } from './waitready.mjs';
const [,,CID,EXT,SESSF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});
// Next here is "Save & Edit Estimates": it saves this page. No RC shows dsp_selection is ready when its cells exist (on
// dsp_details it was not), so the original fixed wait stays before this save (review 2026-12-05)
await page.waitForTimeout(5000);
let prevUrl=page.url();
const AS_VISIBLE=()=>!![...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null);
// a Thatcham "Apply & Submit" can be drawn after the page reports loaded: before deciding it is not there, wait for it up to the
// old fixed wait counted from the click (4 s after Next, 6 s after each Apply & Submit), so a late one is never missed (review 2026-12-05)
const waitAS=async(t0,ceil)=>{const left=ceil-(Date.now()-t0);if(left>0)await pollUntil(page,AS_VISIBLE,{timeout:left,settle:0});};
const next=await page.evaluate(()=>{const t=[...document.querySelectorAll('td[onclick]')].find(e=>/MClk/.test(e.getAttribute('onclick'))&&/^Next/.test(e.textContent.trim()));if(t){t.click();return 1}return 0;});
if(!next){console.log('STOP: Select Parts has no Next button (page not loaded)');await page.close();await b.close();process.exit(1);}
let t0=Date.now();
// review 2026-12-05: a Next that never left dsp_selection (slow page, lost click) is said, never passed over: nothing after it
// may write on the estimate (apply_plan.py stops the plate on this STOP)
// (a Thatcham "Apply & Submit" drawn on dsp_selection itself is not such a case: the loop below presses it)
const asNow=async()=>{try{return await page.evaluate(AS_VISIBLE);}catch(e){return false;}};
if(!(await pollUntilNavigated(page,prevUrl,{timeout:4000}))&&/fuseaction=dsp_selection/.test(page.url())&&!(await asNow())){
  await page.waitForTimeout(4000);   // one more chance for a slow page, as long as the old wait again
  if(/fuseaction=dsp_selection/.test(page.url())&&!(await asNow())){console.log('STOP: Next did not reach the estimate page (Save & Edit Estimates did not go through)');await page.close();await b.close();process.exit(1);}
}
await waitAS(t0,4000);
for(let i=0;i<3;i++){
  prevUrl=page.url();
  const a=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null);if(t){t.click();return 1}return 0});
  if(!a)break;
  t0=Date.now();
  await pollUntilNavigated(page,prevUrl,{timeout:6000});
  // Apply & Submit is where Merimen assigns catalogue reference prices to the
  // selected parts; a trailing AJAX price-lookup can still be in flight after
  // the page itself reports readyState===complete, so give the network a
  // chance to go idle before the next click/read.
  await page.waitForLoadState('networkidle',{timeout:2000}).catch(()=>{});
  await waitAS(t0,6000);
}
// settle: give the final page's own JS a moment after navigation/readyState before we read its URL for logging
await pollUntil(page,()=>document.readyState==='complete',{timeout:5000,settle:300});
await page.waitForLoadState('networkidle',{timeout:2000}).catch(()=>{});
console.log('at',(page.url().match(/fuseaction=([a-z_]+)/)||[])[1]);await page.close();await b.close();
