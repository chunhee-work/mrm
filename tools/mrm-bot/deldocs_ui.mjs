// Remove duplicate DOCUMENT rows (PDF) through the UI, the same way revokephotos.mjs removes photos: dsp_docview -> click the
// "Relabel/Reorder" link of the DOCUMENT list (never a built manage/info URL: that logs the session out) -> row info icon -> Remove.
// node deldocs_ui.mjs <cid> <ext> <pos[,pos...]> [save]   positions = 1-based rows of the document list (as docrows.mjs prints them)
// Without "save" = dry run: lists the rows and opens each target's info window, prints its file line, removes nothing.
// Safety: a row is removed only if its info window is a PDF whose caption equals that row's caption. b18 2026-12-15 (user: "u can proceed to delete").
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,POS,SAVE]=process.argv; const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const want=POS.split(',').map(Number).sort((a,b)=>b-a);   // highest first: lower rows do not move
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
for(const pos of want){
 if(pos<1||pos>names.length){skip.push(pos+':out of range');continue;}
 let p2=null; const h=p=>{p2=p}; tp.on('popup',h);
 await tp.locator('img[onclick*="docinfo"]').nth(pos-1).click().catch(()=>{}); for(let k=0;k<30&&!p2;k++) await tp.waitForTimeout(250); tp.off('popup',h);
 if(!p2){skip.push(pos+':nopopup');continue;}
 try{ await p2.waitForLoadState('domcontentloaded'); await p2.waitForTimeout(800);
  const line=await p2.evaluate(()=>((document.body.innerText.match(/\(PDF file\)\s*(.+?) \(\d+ bytes\)/)||[])[0]||'').trim());
  const nm=((line.match(/\(PDF file\)\s*(.+?) \(\d+ bytes\)/)||[])[1]||'').trim();
  console.log('row',pos,'caption',JSON.stringify(names[pos-1]),'info',JSON.stringify(line));
  if(!line||nm!==names[pos-1]){skip.push(pos+':'+nm+'≠'+names[pos-1]);await p2.close();continue;}
  if(SAVE!=='save'){skip.push(pos+':dry');await p2.close();continue;}
  await p2.evaluate(()=>{window.confirm=()=>true});
  await p2.locator('input[value="Remove"]').first().click(); await p2.waitForTimeout(1500); ok++;
 }catch(e){ ok++; }   // the popup closes itself after the submit
 try{await p2.close()}catch(e){}
}
console.log('removed',ok,'skipped',JSON.stringify(skip)); try{await tp.close()}catch(e){}; await page.close(); process.exit(0);
