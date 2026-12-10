// 2026-12-10 (b16): applyall added the manual rows, then "not clean -> the old chain" ran addparts again and added every manual row a
// second time (it did not see the saved rows). delrow.mjs zeroes EVERY row of a name, so this one keeps the FIRST row of each given
// name and sets qty 0 on the later ones (same description), then saves. Only for names passed in; never touches anything else.
// usage: node dedup_rows.mjs <cid> <ext> <session file> "Name|Name"
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,SESSF,DESC]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
try{
await page.goto(url,{waitUntil:'domcontentloaded'});
await page.waitForFunction(()=>document.querySelector('[name=PROWCNT]')||/Not Logged|Session Timeout|Please login/i.test(document.body?.innerText||''),null,{timeout:15000}).catch(()=>{});
const r=await page.evaluate((DESC)=>{const want=DESC.split('|');const n=+(document.querySelector('[name=PROWCNT]')||{}).value||0;const seen={},del=[];
 for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');if(!pt)continue;const qty=document.querySelector('[name=PBT'+i+']');
  const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i)||document.querySelector('[name=PPN'+i+']');
  const d=e?(e.tagName==='INPUT'?e.value:e.textContent).replace(/\s+/g,' ').trim():pt.closest('tr').cells[1].textContent.replace(/\s+/g,' ').trim();
  if(!want.includes(d))continue;if(qty&&String(qty.value).trim()==='0')continue;
  if(seen[d]){PQty(String(i),0);del.push(i+':'+d);}else seen[d]=i;}
 return {n,del,kept:seen};},DESC);
console.log('dedup',CID,JSON.stringify(r));
if(r.del.length){await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});await page.waitForTimeout(6000);
 for(let k=0;k<3;k++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(2500);}}
}catch(x){console.log('dedup',CID,'ERROR',String(x.message||x).split('\n')[0].replace(/https?:\/\/\S+/g,'<url>'));}
finally{await page.close().catch(()=>{});await b.close();}
