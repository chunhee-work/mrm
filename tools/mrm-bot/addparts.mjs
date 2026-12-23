// addparts.mjs <cid> <ext> <session file> <parts file> <save|heal>: adds the manual rows of the parts file ([[group, name, price, quantity, comment], …])
// the estimate does not have yet, and puts back the prices that moved. save: add, Save, put back. heal: adds nothing, only looks whether an earlier
// run of this case was cut off after its Save (MOVED below) and puts its prices back. Anything else: a try, nothing is saved.
// Prints `added n of m (existing k)` before the Save and `VERIFY …` as its last line: `added` without `VERIFY` = cut off in between.
import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync, renameSync, rmSync } from 'fs';
import { pollUntil, clickOks, detailsReady, readyToSave, saveDetails } from './waitready.mjs';
const [,,CID,EXT,SESSF,PARTSF,MODE]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const HEAL=MODE==='heal',SAVE=HEAL||MODE==='save',P=HEAL?[]:JSON.parse(readFileSync(PARTSF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
// RC confirmed (10/10 vs 2/7-4/7 reproduction): the row's price field can
// still be unpopulated right after PDC/row elements exist, so the
// element-presence poll isn't a safe stand-in here — keep the original
// fixed wait for this specific goto.
const open=async ready=>{await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);await ready(page);};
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
const num=s=>parseFloat(String(s==null?'':s).replace(/,/g,''))||0,is=(x,r)=>x!=null&&num(x)===num(r[4]);
// The rows that show another price than they must: [row number, text, the price it must show, the price it shows, its catalogue price]. want: kind +
// text -> what its rows must show, in page order; null = not known. As many rows of a name as before: the same prices as before = nothing moved, else
// each row gets the price of its own place (review 2026-12-23: 12.00 and 14.00 side by side came out as 14.00 and 12.00). More or fewer: any price of
// that name counts, and which row must show what is left is not known. Row number 0 and null = not known: nothing is written, the row is named.
// No price at all on the page = its boxes are not filled: this run ends without its VERIFY line.
const off=async want=>{const now={},o=[],l0=await read();
  if(!l0.some(r=>num(r[4]))&&Object.values(want).flat().some(x=>num(x)))throw new Error('the price boxes did not fill');
  for(const r of l0)(now[r[1]]=now[r[1]]||[]).push(r);
  for(const k in now){const w=want[k],l=now[k];if(!w)continue;
    const put=(r,x)=>{if(x==null?num(r[4]):!is(x,r))o.push([x==null?0:r[0],r[2],x==null?null:x,r[4],r[3]]);};
    const to=w.slice(),rest=l.filter(r=>{const j=to.findIndex(x=>is(x,r));if(j<0)return true;to.splice(j,1);return false;});   // to: the prices no row shows
    if(l.length===w.length){if(rest.length)l.forEach((r,j)=>put(r,w[j]));}
    else if(w.every(x=>x!=null&&num(x)===num(w[0])))rest.forEach(r=>put(r,w[0]));
    else if(to.length)rest.forEach(r=>put(r,null));}
  return o;};
const say=l=>JSON.stringify(l.map(r=>r[1]+(num(r[2])?' '+r[2]:'')+' (page '+(r[3]||'empty')+')'));
// M: {cid, want, seen: the prices the boxes showed right before the Save, old: the texts of the rows that stood there before the new ones}. later: the
// Save was an earlier run's. A price on a row without a catalogue price that no row showed then was typed by a person since: it stays (playbook 07).
const putBack=async(M,later)=>{const wrong=async()=>(await off(M.want)).filter(r=>!(later&&!num(r[4])&&num(r[3])&&!M.seen.includes(num(r[3]))));
  let o=await wrong();const w=o.filter(r=>r[0]);
  if(w.length){console.log('prices put back',say(w));
   await page.evaluate(w=>{for(const [i,,v] of w){const e=document.querySelector('[name=PPT'+i+']');e.readOnly=false;e.value=parseFloat(v)?v:'0.00';for(const t of ['input','change'])e.dispatchEvent(new Event(t,{bubbles:true}));if(e.onblur)e.onblur();}},w);
   await saveDetails(page);await page.goto(url,{waitUntil:'domcontentloaded'});await detailsReady(page);o=await wrong();}
  // left: a row with a catalogue price is finish.py's (listprice.mjs), a name with new rows only is apply_plan.py's (price_note)
  o=o.filter(r=>!num(r[4])&&M.old.includes(r[1].toLowerCase()));if(o.length)console.log('PRICE NOT PUT BACK',say(o));};
// Cut off between the two Saves (logout, Chrome gone, a page that does not come), Merimen holds the moved prices, and the next run took them for right:
// what every row must show is written down before the first Save, one file per plate beside the parts file, and the next run of the case begins with it
// (review 2026-12-23). Another case's file is thrown away.
const MOVED=/man_[^/]*$/.test(PARTSF)?PARTSF.replace(/(?:add)?man_([^/]*)$/,'moved_$1'):PARTSF+'.moved';
await open(SAVE?readyToSave:detailsReady);
if(SAVE){let M=null;try{M=JSON.parse(readFileSync(MOVED,'utf8'));}catch{}
  if(M&&M.cid===CID)await putBack(M,true);
  rmSync(MOVED,{force:true});}
if(!HEAL){
const was=await read(),filled=was.every(r=>!num(r[3])||num(r[4])),made={},want={};
// 2026-12-06 (WYP5152 test): a SAVED manual row is plain text (td PTDS<i>) + a part-number input PPN<i>, no PDS<i> input ->
// it was not seen and a second run added the row again. Manual row = PDS<i> input (not saved yet) or PPN<i> (saved).
const existing=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const d=document.getElementById('PDS'+i),td=document.getElementById('PTDS'+i);if(d&&d.value)o.push(d.value.trim().toLowerCase());else if(td&&document.querySelector('[name=PPN'+i+']'))o.push(((td.childNodes[0]||{}).textContent||'').replace(/\s+/g,' ').trim().toLowerCase());}return o;});
let added=0;
// review r20 (WUH1984: Door Striker Rear LH + Rear RH): counted per name, so a second manual copy of one name is still added
for(const [g,desc,price,qty,cmt] of P){ const at=existing.indexOf(desc.toLowerCase()); if(at>=0){existing.splice(at,1);continue;}
  // review 2026-12-23: a group Merimen does not have, or no new row and no error either: the last standing row got this row's quantity, comment and price
  const r=await page.evaluate(({g,desc,price,qty,cmt})=>{const gp=document.getElementById('PADDGP'),n0=+document.getElementById('PROWCNT').value;if(oest.PGrp[g]==null)return 'ERR no such group '+g;
    gp.setAttribute('KEY',g);gp.value=oest.PGrp[g];
    const ds=document.getElementById('PADDDS');ds.value=desc;const pt=document.getElementById('PADDPT');pt.value=price;
    try{PCloneRow(null,true);}catch(e){return 'ERR '+e.message;}
    const row=document.getElementById('PROWCNT').value;if(!(+row>n0))return 'ERR the row was not added';
    if(qty&&qty!=='1'){const q=document.getElementsByName('PBT'+row)[0];if(q){q.value=qty;if(typeof FormStoreUpdate==='function')FormStoreUpdate(q);q.dispatchEvent(new Event('change',{bubbles:true}));}}
    if(cmt){const c=document.getElementById('PCM'+row);if(c){c.value=cmt;if(c.onblur)c.onblur();}}
    return +row;},{g,desc,price,qty:qty||'1',cmt:cmt||''});
  if(typeof r!=='number'){console.log(desc,r);} else {added++;made[r]=price;} await page.waitForTimeout(250);
  for(let i=0;i<2;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(500);}
}
const M={cid:CID,want,seen:[],old:was.map(x=>x[2].toLowerCase())};
if(SAVE&&added){
 // What each row must show after the Save: a catalogue price, else what it showed before, a new row its own price. null = not known (the page had not filled its boxes)
 for(const r of await read()){const w=was.find(x=>x[0]===r[0]);(want[r[1]]=want[r[1]]||[]).push(r[0] in made?made[r[0]]:!w?null:num(w[3])?w[3]:num(w[4])||filled?w[4]:null);M.seen.push(num(r[4]));}
 writeFileSync(MOVED+'.new',JSON.stringify(M));renameSync(MOVED+'.new',MOVED);}
console.log('added',added,'of',P.length,'(existing',existing.length+')');   // from here on this run may have saved: apply_plan.py never starts it again with its list
if(SAVE&&added){await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});if(!(await pollUntil(page,()=>!![...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null),{timeout:6000}))) console.log(''+'WAIT TIMEOUT no OK after Save (6.0 s), checked on the reload below');
 await clickOks(page,{max:3,gap:1200}); // a second confirm dialog may follow the first (waitready.mjs)
 await page.waitForLoadState('networkidle',{timeout:1500}).catch(()=>{}); // the save round-trip may still be in flight after the OK dialog is gone
 // same reason as the goto above: element presence isn't proof the price field settled
 await open(detailsReady);await putBack(M,false);rmSync(MOVED,{force:true});}
}
if(SAVE){const v=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const d=document.getElementById('PDS'+i);const pt=document.querySelector('[name=PPT'+i+']');if(!d)continue;const tb=d.closest('tbody');let h=tb;while(h&&!(h.previousElementSibling&&/clsPartGroup|grp/i.test(h.previousElementSibling.className||'')))h=h.previousElementSibling;o.push(d.value+'='+(pt?pt.value:'?'));}return n+' rows: '+o.join(' | ');});
 console.log('VERIFY',v);}
await page.close();await b.close();
