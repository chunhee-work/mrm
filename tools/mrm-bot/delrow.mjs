import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,SESSF,DESC]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(5000);
const r=await page.evaluate((DESC)=>{const n=+document.querySelector('[name=PROWCNT]').value;let seen=0,del=[];const rows=[];for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');if(!pt)continue;const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);const d=e?(e.tagName==='INPUT'?e.value:e.textContent).replace(/\s+/g,' ').trim():pt.closest('tr').cells[1].textContent.replace(/\s+/g,' ').trim();rows.push([i,d]);}
  // 2026-12-06 (WYP5152 test): "Windscreen Front" did not match the row "Windscreen Front [Tinted Glass]" -> nothing was deleted.
  // A wanted name with no exact row also matches the row name without its [bracket].
  const W=DESC.split("|").map(s=>s.replace(/\s+/g,' ').trim()).filter(Boolean),key=d=>d.replace(/\s*\[.*$/,'').trim();
  for(const w of W){let hit=rows.filter(r=>r[1]===w);if(!hit.length)hit=rows.filter(r=>key(r[1])===w);for(const [i,d] of hit)if(!del.includes(i+":"+d)){PQty(String(i),0);del.push(i+":"+d);}}
  return del;},DESC);
console.log('deleted rows',r);
await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});await page.waitForTimeout(6000);
for(let k=0;k<3;k++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(1200);}
await page.close();await b.close();
