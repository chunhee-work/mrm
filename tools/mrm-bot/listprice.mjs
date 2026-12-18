// listprice.mjs <session file> <cid> <ext> (owner 2026-12-11 "it should never change the price, when the car got price for those";
// web WUH1984 + 7 b16 cases had catalogue price boxes shifted down after manual rows inserted mid-table). every catalogue row whose price box differs from its catalogue (list) price gets the
// list price back, in ONE page load (row numbers cannot move between the read and the write), one Save, then a fresh read to verify.
// Rows with no list price (manual rows, N/A rows priced by us) are never touched. Prints {set, after_mismatch}.
import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
const SESS=readFileSync(process.argv[2],'utf8').trim(); const CID=process.argv[3], EXT=process.argv[4];
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
page.on('dialog',async d=>{await d.accept().catch(()=>{});});
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
const scan=()=>page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');if(!pt)continue;
  const td=document.getElementById('PTDS'+i)||document.getElementById('PDS'+i);const d=td?(td.value||((td.childNodes[0]||{}).textContent)||'').trim():'';
  const tr=pt.closest('tr');const list=tr?([...tr.querySelectorAll('td')].map(c=>c.innerText.trim()).find(t=>/^\d[\d,]*\.\d\d\s*F$/.test(t))||''):'';
  const lv=list?list.replace(/[^\d.]/g,''):'';const bv=String(pt.value).replace(/,/g,'');
  if(lv&&parseFloat(lv)>0&&Math.abs(parseFloat(lv)-parseFloat(bv||'0'))>0.005)o.push([i,d.slice(0,40),lv,bv]);}return o;});
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
const wrong=await scan();
if(!wrong.length){console.log(JSON.stringify({set:0,after_mismatch:[]}));await page.close();await b.close();process.exit(0);}
await page.evaluate((w)=>{for(const [i,,lv] of w){const e=document.querySelector('[name=PPT'+i+']');e.readOnly=false;e.value=lv;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));if(e.onblur)e.onblur();}},wrong);
await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});await page.waitForTimeout(6000);
for(let i=0;i<3;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(1200);}
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
const after=await scan();
console.log(JSON.stringify({set:wrong.length,before:wrong,after_mismatch:after}));
await page.close();await b.close();
