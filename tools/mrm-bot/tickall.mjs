import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
import { pollUntil, navWatch, navSettled, PRESS_AS } from './waitready.mjs';
const [,,CID,EXT,SESSF,TF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const T=JSON.parse(readFileSync(TF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));let page=null;
// review round 10: every failure after connecting ends in ONE "STOP:" line (apply_plan.py stops the plate), else the last line is "at ..."
const stop=async(msg)=>{console.log('STOP: '+msg);await page?.close().catch(()=>{});await b.close().catch(()=>{});process.exit(1);};
try{
page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(5000);
const got=await page.evaluate((T)=>{const lab=c=>{let t='';let n=c.nextSibling;while(n&&!(n.tagName==='INPUT'||n.tagName==='BR')){t+=n.textContent||'';n=n.nextSibling;}if(!t.trim()){const s=c.closest('span,td');t=s?s.textContent:'';}return t.replace(/\s+/g,' ').trim();};
 // 2026-12-22 (the photo names changed after the parts were ticked): what is ticked now goes on a line of its own (apply_plan.py's record), and
 // T.OFF = what an earlier plan of the worker brought in and this plan does not have comes off before anything is ticked
 const box=nm=>[...document.querySelectorAll('input[type=checkbox][name='+nm+']')],K=[['CP','CP',c=>c.value],['N','CL',lab],['R','CLR',lab],['CM','CM',lab]];
 const before=Object.fromEntries(K.map(([k,nm,id])=>[k,[...new Set(box(nm).filter(c=>c.checked).map(id))]]));
 const off=T.OFF?K.map(([k,nm,id])=>{let x=0;for(const c of box(nm))if(c.checked&&(T.OFF[k]||[]).includes(id(c))){c.click();x++;}return x;}).join('|'):'';
 let p=0,n=0,r=0,seen={};document.querySelectorAll('input[type=checkbox][name=CP]').forEach(c=>{if(T.CP.includes(c.value)&&!seen[c.value]){seen[c.value]=1;if(!c.checked)c.click();p++;}});
 document.querySelectorAll('input[type=checkbox][name=CL]').forEach(c=>{if(T.N.includes(lab(c))&&!c.checked){c.click();n++;}});
 document.querySelectorAll('input[type=checkbox][name=CLR]').forEach(c=>{if(T.R.includes(lab(c))&&!c.checked){c.click();r++;}});
 let m=0;document.querySelectorAll('input[type=checkbox][name=CM]').forEach(c=>{if((T.CM||[]).includes(lab(c))&&!c.checked){c.click();m++;}});
 // owner 2026-12-06 ("all automated"): T.UN = N labels to UNtick (the labour Thatcham ticked for a door / windscreen no photo asks for)
 let u=0;document.querySelectorAll('input[type=checkbox][name=CL]').forEach(c=>{if((T.UN||[]).includes(lab(c))&&c.checked){c.click();u++;}});
 return {r:p+'|'+n+'|'+r+'|'+m+(T.UN?' untick '+u:''),before,off};},T),r=got.r;
console.log('ticked',r);console.log('before',JSON.stringify(got.before));if(got.off)console.log('off',got.off);
// review round 12: an untick-only run (apply_plan passes empty CP/N/R/CM with UN, and OFF for what the first Save did not take off) that
// found nothing to untick saves nothing: no Select Parts Save and no Thatcham round for nothing (the labels read differently, or Merimen
// already had them off)
if(T.UN&&/^0\|0\|0\|0 untick 0$/.test(r)&&!/[1-9]/.test(got.off)){console.log('untick nothing to save');await page.close().catch(()=>{});await b.close().catch(()=>{});console.log('at dsp_selection');process.exit(0);}
const clk=async rx=>page.evaluate((rx)=>{const t=[...document.querySelectorAll('td[onclick]')].filter(e=>/MClk/.test(e.getAttribute('onclick'))).find(e=>new RegExp(rx).test((e.value||e.textContent||'').trim()));if(t){t.click();return 1}return 0},rx);
const ok=async()=>{for(let i=0;i<3;i++){const o=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!o)break;await page.waitForTimeout(1200);}};
const sv=await clk('^Save$');console.log('save',sv);if(!sv)await stop('Select Parts has no Save button (the ticks were not saved)');await page.waitForTimeout(3500);
// review round 8 (2026-12-05): like gonext.mjs, the pressed Apply & Submit is marked and never pressed again while its save runs
// (up to 30 s until THAT button is gone or hidden on a loaded page, or a new page loaded); another one is the next press
let pressed=0;
// presses every unpressed Apply & Submit showing now (marked, waited like a save); called again after the late window below
const pressAll=async()=>{
for(let i=0;i<3;i++){if(pressed>=3)break;const u=page.url();const w=await navWatch(page);
  const a=await page.evaluate(PRESS_AS,pressed);
  console.log('thatcham',a);if(!a){w.off();break;}pressed++;const t0=Date.now();
  const done=await pollUntil(page,(x)=>{if(document.readyState!=='complete')return false;if(location.href!==x.u)return true;const el=document.querySelector(`[data-mrm-pressed="${x.i}"]`);return !el||el.offsetParent===null;},{timeout:30000,settle:300,arg:{u,i:pressed-1}});
  let fin=done;
  // a dialog hidden on click while its form posts: its navigation request must end and the new page load (up to 30 s)
  if(fin)fin=await navSettled(page,w,{timeout:30000});else w.off();
  if(!fin)await stop('Apply & Submit after Save did not finish in 30 s (Thatcham parts may not be saved)');
  await page.waitForTimeout(Math.max(0,6000-(Date.now()-t0)));}
};
await pressAll();
await ok();
// kept on purpose: a Save still in flight must land before the second scan and the checks below, and before the tab is closed (no RC shows when it has landed)
console.log('next',0);await page.waitForTimeout(8000);await ok();
// review round 17: a Thatcham dialog drawn after the first scan (a slow Save) is pressed now, the same way, before the check below
await pressAll();await ok();
// review round 13: like gonext's STOP 5, a Thatcham dialog still open after the presses is a STOP
const asLeft=await page.evaluate(()=>!![...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null));
if(asLeft)await stop(`Apply & Submit still showing after ${pressed} press${pressed===1?'':'es'} (Thatcham parts may not be saved)`);
// the page tickall's Save ends on is not recorded (no RC log), so it is printed, not checked; the selstate read-back follows
console.log('at',(page.url().match(/fuseaction=([a-z_]+)/)||[])[1]);
await page.close();await b.close();
}catch(e){await stop('tickall.mjs failed: '+String(e&&e.message||e).split('\n')[0].slice(0,120));}
