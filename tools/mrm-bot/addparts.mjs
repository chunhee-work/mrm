import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
import { pollUntil, clickOks, detailsReady, saveDetails } from './waitready.mjs';
const [,,CID,EXT,SESSF,PARTSF,MODE]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const P=JSON.parse(readFileSync(PARTSF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
// RC confirmed (10/10 vs 2/7-4/7 reproduction): the row's price field can
// still be unpopulated right after PDC/row elements exist, so the
// element-presence poll isn't a safe stand-in here — keep the original
// fixed wait for this specific goto.
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
// A row added in the middle moves the price boxes of the rows below it (playbook 08; WUH1984 + 7 b16 cases). finish.py's listprice.mjs puts back only
// rows with a catalogue price: a row without one (N/A) kept its neighbour's price, and so did a manual row that stood there (review 2026-12-22).
// So every row's price is noted before anything is added, and put back after the Save.
// One entry per row, in page order: [row number, kind + text, text, catalogue price or '', what the price box shows]
const read=()=>page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value,o=[],sp=s=>(s||'').replace(/\s+/g,' ').trim();
  for(const pt of document.querySelectorAll('[name^=PPT]')){const i=+pt.name.slice(3);if(!(i>0&&i<=n))continue;
    const d=document.getElementById('PDS'+i),td=document.getElementById('PTDS'+i)||d,tr=pt.closest('tr'),inp=!!d&&d.tagName==='INPUT',man=inp||!!document.querySelector('[name=PPN'+i+']');
    const t=sp(inp?d.value:man?((td&&td.childNodes[0])||{}).textContent:(td||tr.cells[1]||{}).textContent);
    const f=man?'':[...tr.querySelectorAll('td')].map(c=>c.innerText.trim()).find(x=>/^\d[\d,]*\.\d\d\s*F$/.test(x))||'';
    o.push([i,(man?'manual ':'catalogue ')+t.toLowerCase(),t,f.replace(/[^\d.]/g,''),pt.value]);}
  return o;});
const num=s=>parseFloat(String(s==null?'':s).replace(/,/g,''))||0;
await detailsReady(page);const was=await read(),filled=was.every(r=>!num(r[3])||num(r[4])),made={},want={};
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
    return +row;},{g,desc,price,qty:qty||'1',cmt:cmt||''});
  if(typeof r!=='number'){console.log(desc,r);} else {added++;made[r]=price;} await page.waitForTimeout(250);
  for(let i=0;i<2;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(500);}
}
console.log('added',added,'of',P.length,'(existing',existing.length+')');
// What each row must show after the Save, by its text in page order: a catalogue price, else what it showed before, a new row its own price. null = not known (the page had not filled its boxes)
if(MODE==='save')for(const r of await read()){const w=was.find(x=>x[0]===r[0]);(want[r[1]]=want[r[1]]||[]).push(r[0] in made?made[r[0]]:!w?null:num(w[3])?w[3]:num(w[4])||filled?w[4]:null);}
// The rows that show another price than they must: [row number, text, the price it must show, the price it shows, its catalogue price]. Rows of one name:
// each at its own place, then any price of that name, what is left takes what is left. Row number 0 and null = the price it must show is not known
// (one of the copies is missing or there twice): nothing is written, the row is named. No price at all on the page = its boxes are not filled: this run
// ends without its VERIFY line, apply_plan.py says so
const off=async()=>{const now={},o=[],is=(x,r)=>x!=null&&num(x)===num(r[4]),l0=await read();
  if(!l0.some(r=>num(r[4]))&&Object.values(want).flat().some(x=>num(x)))throw new Error('the price boxes did not fill');
  for(const r of l0)(now[r[1]]=now[r[1]]||[]).push(r);
  for(const k in now){const w=want[k],l=now[k];if(!w)continue;
    const same=l.length===w.length,one=w.every(x=>x!=null&&num(x)===num(w[0]));let to=w.slice();const hit=(r,j)=>is(to[j],r)&&(to[j]=undefined,true);
    const rest=l.filter((r,j)=>!(same&&hit(r,j))).filter(r=>!hit(r,to.findIndex(x=>is(x,r))));to=to.filter(x=>x!==undefined);
    rest.forEach((r,j)=>{const x=one?w[0]:same?to[j]:null;if(x!=null?!is(x,r):num(r[4])&&to.length)o.push([x==null?0:r[0],r[2],x,r[4],r[3]]);});}
  return o;};
const say=l=>JSON.stringify(l.map(r=>r[1]+(num(r[2])?' '+r[2]:'')+' (page '+(r[3]||'empty')+')'));
if(MODE==='save'){await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});if(!(await pollUntil(page,()=>!![...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null),{timeout:6000}))) console.log(''+'WAIT TIMEOUT no OK after Save (6.0 s), checked on the reload below');
 await clickOks(page,{max:3,gap:1200}); // a second confirm dialog may follow the first (waitready.mjs)
 await page.waitForLoadState('networkidle',{timeout:1500}).catch(()=>{}); // the save round-trip may still be in flight after the OK dialog is gone
 // same reason as the goto above: element presence isn't proof the price field settled
 await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);await detailsReady(page);
 let o=await off();const w=o.filter(r=>r[0]);
 if(w.length){console.log('prices put back',say(w));
  await page.evaluate(w=>{for(const [i,,v] of w){const e=document.querySelector('[name=PPT'+i+']');e.readOnly=false;e.value=parseFloat(v)?v:'0.00';for(const t of ['input','change'])e.dispatchEvent(new Event(t,{bubbles:true}));if(e.onblur)e.onblur();}},w);
  await saveDetails(page);await page.goto(url,{waitUntil:'domcontentloaded'});await detailsReady(page);o=await off();}
 // left: a row with a catalogue price is finish.py's (listprice.mjs), a name with new rows only is apply_plan.py's (price_note)
 o=o.filter(r=>!num(r[4])&&was.some(x=>x[2].toLowerCase()===r[1].toLowerCase()));if(o.length)console.log('PRICE NOT PUT BACK',say(o));
 const v=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const d=document.getElementById('PDS'+i);const pt=document.querySelector('[name=PPT'+i+']');if(!d)continue;const tb=d.closest('tbody');let h=tb;while(h&&!(h.previousElementSibling&&/clsPartGroup|grp/i.test(h.previousElementSibling.className||'')))h=h.previousElementSibling;o.push(d.value+'='+(pt?pt.value:'?'));}return n+' rows: '+o.join(' | ');});
 console.log('VERIFY',v);}
await page.close();await b.close();
