import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
import { pollUntil, clickOks } from './waitready.mjs';
const [,,CID,EXT,SESSF,PARTSF,MODE]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const P=JSON.parse(readFileSync(PARTSF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
// RC confirmed (10/10 vs 2/7-4/7 reproduction): the row's price field can
// still be unpopulated right after PDC/row elements exist, so the
// element-presence poll isn't a safe stand-in here — keep the original
// fixed wait for this specific goto.
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
// 2026-12-06 (WYP5152 test): a SAVED manual row is plain text (td PTDS<i>) + a part-number input PPN<i>, no PDS<i> input ->
// it was not seen and a second run added the row again. Manual row = PDS<i> input (not saved yet) or PPN<i> (saved).
const existing=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const d=document.getElementById('PDS'+i),td=document.getElementById('PTDS'+i);if(d&&d.value)o.push(d.value.trim().toLowerCase());else if(td&&document.querySelector('[name=PPN'+i+']'))o.push(((td.childNodes[0]||{}).textContent||'').replace(/\s+/g,' ').trim().toLowerCase());}return o;});
let added=0;
// review r20 (WUH1984: Door Striker Rear LH + Rear RH): counted per name, so a second manual copy of one name is still added
for(const [g,desc,price,qty,cmt] of P){ const at=existing.indexOf(desc.toLowerCase()); if(at>=0){existing.splice(at,1);continue;}
  const r=await page.evaluate(({g,desc,price,qty,cmt})=>{const gp=document.getElementById('PADDGP');gp.setAttribute('KEY',g);gp.value=oest.PGrp[g];
    const ds=document.getElementById('PADDDS');ds.value=desc;const pt=document.getElementById('PADDPT');pt.value=price;
    try{PCloneRow(null,true);}catch(e){return 'ERR '+e.message;}
    const row=document.getElementById('PROWCNT').value;
    if(qty&&qty!=='1'){const q=document.getElementsByName('PBT'+row)[0];if(q){q.value=qty;if(typeof FormStoreUpdate==='function')FormStoreUpdate(q);q.dispatchEvent(new Event('change',{bubbles:true}));}}
    if(cmt){const c=document.getElementById('PCM'+row);if(c){c.value=cmt;if(c.onblur)c.onblur();}}
    return 'ok';},{g,desc,price,qty:qty||'1',cmt:cmt||''});
  if(r!=='ok'){console.log(desc,r);} else added++; await page.waitForTimeout(250);
  for(let i=0;i<2;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(500);}
}
console.log('added',added,'of',P.length,'(existing',existing.length+')');
if(MODE==='save'){await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});if(!(await pollUntil(page,()=>!![...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null),{timeout:6000}))) console.log(''+'WAIT TIMEOUT no OK after Save (6.0 s), checked on the reload below');
 await clickOks(page,{max:3,gap:1200}); // a second confirm dialog may follow the first (waitready.mjs)
 await page.waitForLoadState('networkidle',{timeout:1500}).catch(()=>{}); // the save round-trip may still be in flight after the OK dialog is gone
 // same reason as the goto above: element presence isn't proof the price field settled
 await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
 const v=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const d=document.getElementById('PDS'+i);const pt=document.querySelector('[name=PPT'+i+']');if(!d)continue;const tb=d.closest('tbody');let h=tb;while(h&&!(h.previousElementSibling&&/clsPartGroup|grp/i.test(h.previousElementSibling.className||'')))h=h.previousElementSibling;o.push(d.value+'='+(pt?pt.value:'?'));}return n+' rows: '+o.join(' | ');});
 console.log('VERIFY',v);}
await page.close();await b.close();
