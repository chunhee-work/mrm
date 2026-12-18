// Remove duplicate DOCUMENT rows (PDF) through the UI, the same way revokephotos.mjs removes photos: dsp_docview -> click the
// "Relabel/Reorder" link of the DOCUMENT list (never a built manage/info URL: that logs the session out) -> row info icon -> Remove.
// node deldocs_ui.mjs <cid> <ext> <pos[,pos...]> [save]   positions = 1-based rows of the document list (as docrows.mjs prints them)
// Without "save" = dry run: lists the rows and opens each target's info window, prints its file line, removes nothing.
// Safety: a row is removed only if its info window is a PDF whose caption equals that row's caption. b18 2026-12-15 (user: "u can proceed to delete").
// pos "dups" (2026-12-16, user-approved auto dedup): reads every row's info line "(PDF file) <caption> (<bytes> bytes)" and removes
// every later copy of the same caption AND byte size (the first upload stays). Worked out live, so a re-run removes nothing new.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,POS,SAVE]=process.argv; const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
let want=POS==='dups'?[]:POS.split(',').map(Number).sort((a,b)=>b-a);   // highest first: lower rows do not move
const expect={};   // dups mode: pos -> the exact info line its first copy has
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const ctx=b.contexts()[0]; const page=await ctx.newPage(); page.on('dialog',d=>d.accept().catch(()=>{}));
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${CID}&extid=${EXT}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'}); await page.waitForTimeout(2500);
// the document list's manage page: the Relabel/Reorder page whose info windows say "(PDF file)"; try each link, fewest rows first
const links=page.locator('a:has-text("Relabel/Reorder")'); const n=await links.count(); let tp=null, names=[];
for(let i=0;i<n&&!tp;i++){let pop=null;const h=p=>{pop=p};page.on('popup',h);await links.nth(i).click();for(let k=0;k<20&&!pop;k++)await page.waitForTimeout(300);page.off('popup',h);
 const t=pop||page; await t.waitForTimeout(2500);
 const nm=await t.evaluate(()=>[...document.querySelectorAll('input[name^=ONM]')].map(e=>e.value.trim())).catch(()=>[]);
 const txt=await t.evaluate(()=>document.body.innerText).catch(()=>'');
 console.log('link',i,'rows',nm.length,'pdf words',(txt.match(/PDF/g)||[]).length);
 if(nm.length && nm.length<20 && /PDF/.test(txt)){tp=t;names=nm;} else if(pop) await pop.close();}
if(!tp){console.log('no document manage page found');await page.close();process.exit(1);}
console.log('rows',JSON.stringify(names)); let ok=0, skip=[];
const infoLine=async pos=>{let p2=null; const h=p=>{p2=p}; tp.on('popup',h);
 await tp.locator('img[onclick*="docinfo"]').nth(pos-1).click().catch(()=>{}); for(let k=0;k<30&&!p2;k++) await tp.waitForTimeout(250); tp.off('popup',h);
 if(!p2) return null; try{await p2.waitForLoadState('domcontentloaded'); await p2.waitForTimeout(800);
  return await p2.evaluate(()=>((document.body.innerText.match(/\(PDF file\)\s*(.+?) \(\d+ bytes\)/)||[])[0]||'').trim());}catch(e){return null}finally{try{await p2.close()}catch(e){}}};
if(POS==='dups'){const first={};
 for(let pos=1;pos<=names.length;pos++){const l=await infoLine(pos); console.log('info',pos,JSON.stringify(l));
  if(!l){if(names.slice(0,pos-1).includes(names[pos-1])){console.log('unreadable info for a repeated caption: stop, remove nothing');await tp.close().catch(()=>{});await page.close();process.exit(1);} continue;}
  if(first[l]){want.push(pos);expect[pos]=l;} else first[l]=pos;}
 if(!Object.keys(first).length){console.log('no PDF rows read: wrong page or logged out, remove nothing');await tp.close().catch(()=>{});await page.close();process.exit(1);}
 want.sort((a,b)=>b-a); console.log('dups',JSON.stringify(want));}
for(const pos of want){
 if(pos<1||pos>names.length){skip.push(pos+':out of range');continue;}
 let p2=null; const h=p=>{p2=p}; tp.on('popup',h);
 await tp.locator('img[onclick*="docinfo"]').nth(pos-1).click().catch(()=>{}); for(let k=0;k<30&&!p2;k++) await tp.waitForTimeout(250); tp.off('popup',h);
 if(!p2){skip.push(pos+':nopopup');continue;}
 let clicked=false,sent=false;
 try{ await p2.waitForLoadState('domcontentloaded'); await p2.waitForTimeout(800);
  const line=await p2.evaluate(()=>((document.body.innerText.match(/\(PDF file\)\s*(.+?) \(\d+ bytes\)/)||[])[0]||'').trim());
  const nm=((line.match(/\(PDF file\)\s*(.+?) \(\d+ bytes\)/)||[])[1]||'').trim();
  console.log('row',pos,'caption',JSON.stringify(names[pos-1]),'info',JSON.stringify(line));
  if(!line||nm!==names[pos-1]){skip.push(pos+':'+nm+'≠'+names[pos-1]);await p2.close();continue;}
  if(expect[pos]&&line!==expect[pos]){skip.push(pos+':changed');await p2.close();continue;}
  if(SAVE!=='save'){skip.push(pos+':dry');await p2.close();continue;}
  await p2.evaluate(()=>{window.confirm=()=>true});
  clicked=true; await p2.locator('input[value="Remove"]').first().click({timeout:10000}); sent=true; await p2.waitForTimeout(1500); ok++;
 }catch(e){ if(sent)ok++; else skip.push(pos+(clicked?':remove not clicked':':error')); }   // the popup closes itself after the submit: only an error AFTER the click counts as removed
 try{await p2.close()}catch(e){}
}
console.log('removed',ok,'skipped',JSON.stringify(skip)); try{await tp.close()}catch(e){}; await page.close(); process.exit(0);
