// READ-ONLY read-back of dsp_selection after tickall.mjs (2026-12-06, WYP5152 live test + b14 review "Door Mirror planned, never ticked").
// usage: node selcheck.mjs <cid> <extid> session_base.txt <s2/apply_<P>.json>
// prints ONE line: {"sel":{CP,CL,CLR,CM,btns} (as selstate.mjs), "miss":["CP <value>"|"N <label>"|"R <label>"|"CM <label>"],
//   "gone":[planned but not on the page], "n":<CP checkboxes>, "cp":[ticked CP values]}. miss = planned, on the page, not ticked. Nothing is clicked or saved.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,SESSF,TF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const T=JSON.parse(readFileSync(TF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
try{
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});
await page.waitForSelector('input[type=checkbox][name=CP]',{state:'attached',timeout:20000}).catch(()=>{});await page.waitForLoadState('load',{timeout:10000}).catch(()=>{});await page.waitForTimeout(1500);
const r=await page.evaluate((T)=>{const lab=c=>{let t='';let n=c.nextSibling;while(n&&!(n.tagName==='INPUT'||n.tagName==='BR')){t+=n.textContent||'';n=n.nextSibling;}if(!t.trim()){const s=c.closest('span,td');t=s?s.textContent:'';}return t.replace(/\s+/g,' ').trim();};
  const o={};const all={};
  for(const nm of ['CP','CL','CLR','CM']){const cs=[...document.querySelectorAll('input[type=checkbox][name='+nm+']')];o[nm]=[...new Set(cs.filter(c=>c.checked).map(lab))];all[nm]=cs;}
  o.btns=[...document.querySelectorAll('td[onclick]')].map(e=>e.textContent.trim()).filter(t=>/Next|Save/.test(t));
  const miss=[],gone=[];const cv=new Set(all.CP.filter(c=>c.checked).map(c=>c.value));const pv=new Set(all.CP.map(c=>c.value));
  for(const v of (T.CP||[])){if(!pv.has(v))gone.push('CP '+v);else if(!cv.has(v))miss.push('CP '+v);}
  for(const [k,nm] of [['N','CL'],['R','CLR'],['CM','CM']]){const on=new Set(o[nm]);const pg=new Set(all[nm].map(lab));
    for(const l of (T[k]||[])){if(!pg.has(l))gone.push(k+' '+l);else if(!on.has(l))miss.push(k+' '+l);}}
  return {sel:o,miss,gone,n:all.CP.length,cp:[...cv]};},T);
console.log(JSON.stringify(r));
}catch(e){console.log('ERR selcheck '+String(e&&e.message||e).split('\n')[0].slice(0,120));}
await page.close().catch(()=>{});await b.close().catch(()=>{});
