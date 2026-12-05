import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
import { pollUntil } from './waitready.mjs';
// Select Parts -> Next ("Save & Edit Estimates", a save) -> every Thatcham "Apply & Submit" -> the estimate page.
// Review 2026-12-05: every way this can fail ends in ONE line starting with "STOP:" (apply_plan.py then writes nothing more on
// the plate and leaves it out of finish.py; the worker asks for 完成 again, which applies the plan again). On success the last
// line is "at <fuseaction>".
const [,,CID,EXT,SESSF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const NAV_MAX=30000;   // a Next / Apply & Submit is a save: a slow Merimen answer is waited for (never pressed again in flight)
const LATE=1500;      // after the page arrives, at least this long for a late-drawn Apply & Submit
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
let page=null;
const stop=async(msg)=>{console.log('STOP: '+msg);await page?.close().catch(()=>{});await b.close().catch(()=>{});process.exit(1);};
try{
  page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
  await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});
  // No RC shows dsp_selection is ready when its cells exist (on dsp_details it was not), so the original fixed wait stays
  // before this save
  await page.waitForTimeout(5000);
  const AS_VISIBLE=()=>!![...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null);
  const asNow=async()=>{try{return await page.evaluate(AS_VISIBLE);}catch(e){return false;}};
  // after Next: wait until the page has left `prev` (a new document loaded) or an Apply & Submit shows on it, up to NAV_MAX;
  // then the rest of the old fixed wait (from the click), and at least LATE after the page arrived, for a late-drawn Apply & Submit
  const settle=async(prev,t0,oldWait)=>{
    const moved=await pollUntil(page,(u)=>(location.href!==u&&document.readyState==='complete')||!![...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null),{timeout:NAV_MAX,settle:0,arg:prev});
    const left=Math.max(oldWait-(Date.now()-t0),LATE);if(moved)await pollUntil(page,AS_VISIBLE,{timeout:left,settle:0});
    return moved;
  };
  let prevUrl=page.url();
  const next=await page.evaluate(()=>{const t=[...document.querySelectorAll('td[onclick]')].find(e=>/MClk/.test(e.getAttribute('onclick'))&&/^Next/.test(e.textContent.trim()));if(t){t.click();return 1}return 0;});
  if(!next) await stop('Select Parts has no Next button (page not loaded)');
  if(!(await settle(prevUrl,Date.now(),4000))) await stop(`Next did not reach the estimate page in ${NAV_MAX/1000} s (Save & Edit Estimates may not have gone through)`);
  for(let i=0;i<3;i++){
    prevUrl=page.url();
    const a=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null);if(t){t.click();return 1}return 0});
    if(!a)break;
    const t0=Date.now();
    // a save like Next: wait up to NAV_MAX until a new page has loaded or the button is gone from a loaded page, so a slow save is
    // never pressed a second time while it runs (review 2026-12-05)
    const done=await pollUntil(page,(u)=>document.readyState==='complete'&&(location.href!==u||![...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null)),{timeout:NAV_MAX,settle:300,arg:prevUrl});
    if(!done) await stop(`Apply & Submit did not finish in ${NAV_MAX/1000} s (Thatcham parts may not be saved)`);
    // Apply & Submit is where Merimen assigns catalogue reference prices to the selected parts; a trailing AJAX price-lookup can
    // still be in flight after readyState===complete, so give the network a chance to go idle before the next click/read
    await page.waitForLoadState('networkidle',{timeout:2000}).catch(()=>{});
    const left=Math.max(6000-(Date.now()-t0),LATE);await pollUntil(page,AS_VISIBLE,{timeout:left,settle:0});
  }
  await pollUntil(page,()=>document.readyState==='complete',{timeout:5000,settle:300});
  await page.waitForLoadState('networkidle',{timeout:2000}).catch(()=>{});
  const fa=(page.url().match(/fuseaction=([a-z_]+)/)||[])[1];
  if(fa==='dsp_selection') await stop('Next did not reach the estimate page (still on Select Parts after Save & Edit Estimates)');
  if(!fa||/^act_/.test(fa)) await stop(`Next did not reach the estimate page (ended on ${fa||'a page with no fuseaction'})`);
  if(await asNow()) await stop('Apply & Submit still showing after 3 presses (Thatcham parts may not be saved)');
  console.log('at',fa);await page.close();await b.close();
}catch(e){await stop('gonext.mjs failed: '+String(e&&e.message||e).split('\n')[0].slice(0,120));}
