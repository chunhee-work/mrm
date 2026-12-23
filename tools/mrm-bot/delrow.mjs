import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { readyToSave, saveDetails } from './waitready.mjs';
const [,,CID,EXT,SESSF,DESC]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
await page.goto(url,{waitUntil:'domcontentloaded'});await readyToSave(page);
const r=await page.evaluate((DESC)=>{const n=+document.querySelector('[name=PROWCNT]').value;let seen=0,del=[];const rows=[];for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');if(!pt)continue;const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);const d=e?(e.tagName==='INPUT'?e.value:e.textContent).replace(/\s+/g,' ').trim():pt.closest('tr').cells[1].textContent.replace(/\s+/g,' ').trim();rows.push([i,d]);}
  // 2026-12-06 (WYP5152 test): "Windscreen Front" did not match the row "Windscreen Front [Tinted Glass]" -> nothing was deleted.
  // A wanted name with no exact row also matches the row name without its [bracket].
  // 2026-12-22: "=<name>#<n>" = only the n-th row of exactly that text (apply_plan.py: a row of an earlier plan; another row of the name stays).
  const W=DESC.split("|").map(s=>s.replace(/\s+/g,' ').trim()).filter(Boolean),key=d=>d.replace(/\s*\[.*$/,'').trim();
  for(const w of W){const nth=w.match(/^=(.*)#(\d+)$/);let hit=rows.filter(r=>r[1]===(nth?nth[1]:w));if(nth)hit=hit.slice(+nth[2]-1,+nth[2]);else if(!hit.length)hit=rows.filter(r=>key(r[1])===w);for(const [i,d] of hit)if(!del.includes(i+":"+d)){PQty(String(i),0);del.push(i+":"+d);}}
  return del;},DESC);
console.log('deleted rows',JSON.stringify(r));   // one line whatever its length: finish.py reads it (review 2026-12-22)
if(r.length)await saveDetails(page);   // no such row = no Save (review 2026-12-23)
await page.close();await b.close();
