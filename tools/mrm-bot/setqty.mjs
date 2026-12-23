// setqty.mjs <cid> <ext> <session file> <json {key: quantity}>. Keys: `Name#n` = the n-th row of that name in page order (as applyall.mjs counts it);
// `Name` = every row of exactly that name, and only when no row has it every row that begins with it (Hinge never sets Hinge Cover, review r5). A key
// without #n never raises a row a person left at 0 (r31). Of two keys for one row the later one counts.
// Prints `set <row>=<quantity>, …` and one `NOT SET <key>` line each (a key may hold a comma, r25) for a key with no row or no quantity box (r24), and
// for a row that shows another quantity after the Save (review 2026-12-22: the save's answer was never looked at, so a lost one read as set):
// it is written and saved once more before that. The lines come last: without them the script broke on the way and may be started again.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { detailsReady, readyToSave, saveDetails } from './waitready.mjs';
const [,,CID,EXT,SESSF,JS]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const Q=JSON.parse(JS);
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// review r7: no Playwright call log (with the session in its URL) in the output
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
// the page against Q: {ok: rows that show their quantity, off: keys of rows that do not (write: it is put in the box now), none: keys without a row}
const look=(write)=>page.evaluate(({Q,write})=>{
  const n=+document.querySelector('[name=PROWCNT]').value,rows=[],seen={},num=v=>parseFloat(String(v).replace(/,/g,'')),hit=new Set(),off=new Set(),ok=[];
  for(let i=1;i<=n;i++){const td=document.getElementById('PTDS'+i)||document.getElementById('PDS'+i),box=document.querySelector('[name=PBT'+i+']');if(!td)continue;
    const d=(td.tagName==='INPUT'?td.value:((td.childNodes[0]||{}).textContent||'')).trim();seen[d]=(seen[d]||0)+1;rows.push({d,nth:seen[d],box});}
  const keys=Object.keys(Q).map(k=>{const m=k.match(/^(.*)#(\d+)$/),name=m?m[1]:k;return{k,name,nth:m?+m[2]:0,exact:rows.some(r=>r.d===name)};});
  for(const {d,nth,box} of rows){if(!box)continue;let key=null;
    for(const x of keys)if((x.exact?d===x.name:d.startsWith(x.name))&&(!x.nth||x.nth===nth)){hit.add(x.k);if(x.nth||num(box.value)!==0||num(Q[x.k])===0)key=x.k;}
    if(key===null)continue;
    if(num(box.value)===num(Q[key])){ok.push(d+'='+Q[key]);continue;}
    off.add(key);
    if(write){box.readOnly=false;box.value=Q[key];box.dispatchEvent(new Event('input',{bubbles:true}));box.dispatchEvent(new Event('change',{bubbles:true}));if(box.onchange)box.onchange();}}
  return{ok,off:[...off],none:Object.keys(Q).filter(k=>!hit.has(k))};},{Q,write});
try{
let r;for(let t=0;;t++){await page.goto(url,{waitUntil:'domcontentloaded'});await (t<2?readyToSave:detailsReady)(page);r=await look(t<2);if(t===2||!r.off.length)break;await saveDetails(page);}
console.log('set',r.ok.join(', '));for(const k of [...r.none,...r.off])console.log('NOT SET '+k);
}finally{await page.close().catch(()=>{});await b.close();}
