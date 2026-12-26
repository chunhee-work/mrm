// Change ONLY the Collision Type and the cause of loss of a saved Adjuster Report (2026-12-26: BPL9459, CBL3758 "Accdt @ Traffic Light Junction", TAV9292 "Private Vehicle").
//   node setloss.mjs <cid> <ext> <session file> "<collision type>" "<loss description>" [save]      exact option texts (lossopts.mjs lists them)
// Without "save": prints NOW, nothing changed. With "save": sets the two lists + the description box, checks that no other box moved, saves, opens the page again and prints AFTER
// and every other box that differs from before.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [cid,ext,sf,COLL,LOSS,MODE]=process.argv.slice(2); const SESS=readFileSync(sf,'utf8').trim();
const MINE=['ddlbCollType','ddlbLossDesc','mleLossDesc'];
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const page=await b.contexts()[0].newPage(); const said=[]; page.on('dialog',async d=>{said.push(d.message().slice(0,160));await d.accept().catch(()=>{});});
const open=async()=>{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_estmain&caseid=${cid}&extid=${ext}&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(2500);};
const snap=()=>page.evaluate(()=>Object.fromEntries([...document.querySelectorAll('select,input[type=text],textarea')].filter(e=>e.name).map(e=>[e.name,e.value])));
const at=()=>page.evaluate(N=>N.map(n=>{const e=document.querySelector('[name='+n+']');return e?(e.tagName==='SELECT'?((e.options[e.selectedIndex]||{}).text||'').trim():e.value):null;}),MINE);
const pick=(n,t)=>page.waitForFunction(({n,t})=>{const s=document.querySelector('select[name='+n+']');const o=s&&[...s.options].find(x=>x.text.trim()===t);if(!o)return false;if(s.value!==o.value){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();}return true;},{n,t},{timeout:5000}).then(()=>1,()=>0);
const moved=(a,z)=>Object.keys(a).filter(k=>!MINE.includes(k)&&a[k]!==z[k]).map(k=>`${k}: ${a[k]} -> ${z[k]}`);
let r='';
try{
 await open(); const s0=await snap(),now=await at(); console.log('NOW',JSON.stringify(now));
 if(!('ddlbCollType' in s0)) r='STOP this page is not an open Adjuster Report (sent already, or logged out)';
 else if(MODE!=='save') r='dry run, nothing changed';
 else{
  const c=await pick('ddlbCollType',COLL); await page.waitForTimeout(1200); const l=await pick('ddlbLossDesc',LOSS); await page.waitForTimeout(800);
  await page.evaluate(t=>{const e=document.querySelector('[name=mleLossDesc]');if(!e)return;if(e.tagName==='SELECT'){const o=[...e.options].find(x=>x.text.trim()===t);if(o)e.value=o.value;}else e.value=t;e.dispatchEvent(new Event('change',{bubbles:true}));},LOSS);
  const m=moved(s0,await snap()),set=await at();
  if(!c||!l||set[0]!==COLL||set[1]!==LOSS) r='STOP not saved: '+(!c?'no such collision type':!l?'no such loss description':'the pick did not hold '+JSON.stringify(set));
  else if(m.length) r='STOP not saved, another box moved: '+m.join(' | ');
  else{
   await page.evaluate(()=>{try{SaveReport(1);}catch(e){}});
   const gone=await page.waitForFunction(()=>/fuseaction=dsp_(selection|details)/i.test(location.href),null,{timeout:12000}).then(()=>1,()=>0);
   const txt=gone?'':await page.evaluate(()=>[...document.querySelectorAll('td,div')].map(e=>(e.innerText||'').trim()).filter(t=>t&&t.length<140&&/should|must|invalid|specified/i.test(t)).slice(0,4).join(' | '));
   await open(); const z=await at(),d=moved(s0,await snap());
   r=(gone&&z[0]===COLL&&z[1]===LOSS?'OK saved ':'STOP not saved '+txt+' ')+JSON.stringify(z)+(d.length?' OTHER BOXES CHANGED: '+d.join(' | '):' other boxes unchanged')+(said.length?' ALERTS '+JSON.stringify(said):'');
  }
 }
}catch(e){r='ERR '+e.message.slice(0,120);}finally{await page.close().catch(()=>{});}
console.log('RESULT',r); process.exit(0);
