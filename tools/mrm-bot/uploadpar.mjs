import { chromium } from 'playwright-core';
const RUN_T0=Date.now();   // review r8: the start of this run (the popup drains share one budget)
import { readFileSync } from 'fs';
import { pollUntil, closeWindows, closeOnTerm } from './waitready.mjs';
const OPEN=new Set(); closeOnTerm(OPEN);   // the upload pages and their popups
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const U=JSON.parse(readFileSync(process.argv[4],'utf8'));
// 2026-12-14 (web DBB1830: 2 PDFs "uploaded 2/2", only 1 in Merimen; the 4.0 MB one): a fixed 6 s wait after Start upload counted a
// file as done before it landed, and the next file's popup started on top of it. Now each file is done only when the PDF row count of
// the case's dsp_docview has gone up (popup left open while it uploads, up to UPLOAD_WAIT_S, default 90 s); else "unconfirmed".
const DOCVIEW=D=>`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${D.cid}&extid=${D.ext}&corole=4&${SESS}`;
// 2026-12-22 speed job: every fixed wait below is a poll with the old wait as its ceiling; a ceiling that is hit says so on stderr.
// The list counts as loaded when its footer text, a document row or the login form is there (the old test needed a "Load PDF/JPG" row,
// so a case with no document waited the whole 8 s on the very first read).
const ceil=(what,ms)=>console.error('uploadpar: '+what+' not ready after '+ms+' ms, going on');
// hold: how long the row count must stand still. 1 s for the count BEFORE an upload (rows drawn in two steps: a short count would let an OLD document
// count as the new one); 0.3 s while waiting for the new row, where only a count ABOVE that one ends the wait (review 2026-12-22)
async function pdfRows(pg,D,wait,hold=300){
  await pg.goto(DOCVIEW(D),{waitUntil:'domcontentloaded'}).catch(()=>{});
  // review 2026-12-18: a list that has not loaded yet must read as -1 (unknown), never as 0 rows: with 0 the old rows of a put-back
  // case counted as "the new file landed". Loaded = a file row shows, or the page's own Upload Documents button (an empty list has it too).
  // the footer text may be there before the rows: the list is believed only when its row count holds for 1 s (a list read short as "before" would let an
  // OLD document count as the new one). A document row ends it at once, as before.
  // Only numbered rows count: the table's header row carries the words "Load PDF" too, and a list whose rows were not drawn yet was believed after 0.3 s.
  let last=-1,same=Date.now(),ok=false;
  for(const t0=Date.now();Date.now()-t0<wait;await pg.waitForTimeout(150)){
    const [n,drawn,login]=await pg.evaluate(()=>[[...document.querySelectorAll('tr')].filter(tr=>/^\s*\d+\s/.test(tr.innerText)&&/Load (PDF|JPG)/.test(tr.innerText)).length,/Documentation 1 per page|Upload Documents/i.test(document.body.innerText)||[...document.querySelectorAll('input')].some(e=>/Upload Documents/i.test(e.value||'')),!!document.querySelector('input[type=password]')]).catch(()=>[-1,false,false]);
    if(n!==last){last=n;same=Date.now();}
    if(login)return -1;   // the login form is no list: unknown
    if((n>0&&Date.now()-same>=hold)||(drawn&&n===0&&Date.now()-same>=1000)){ok=true;break;}
  }
  if(!ok){ceil('the document list',wait);return -1;}
  return pg.evaluate(()=>[...document.querySelectorAll('tr')].filter(tr=>(/^\s*\d+\s/.test(tr.innerText)&&/Load PDF/.test(tr.innerText))).length).catch(()=>-1);
}
async function uploadOne(ctx,PLATE){
  const D=U[PLATE]; let done=0; const unconf=[], lost=[];   // the names of the files not confirmed, and which files they are (two may share a name)
  const chk=await ctx.newPage(); let before=await pdfRows(chk,D,8000,1000);
  for(const [fi,file] of D.files.entries()){
    // review r10: past the run's own limit no new upload is started (one closed after Start upload could still land): the rest are
    // left unconfirmed and RANOVER tells phase_a not to send any of them a second time
    if(Date.now()-RUN_T0>2200000){ for(const f of D.files.slice(fi)){ unconf.push(f.fdesc); lost.push(f.path.split('/').pop()); } console.log(PLATE,'RANOVER: the upload run passed its 2200 s limit'); break; }
    if(before<0) before=await pdfRows(chk,D,8000,1000);   // the first read did not load: read again before every file, never guess
    const page=await ctx.newPage(); OPEN.add(page);
    let pop=null, counted=false, sent=false; page.on('popup',p=>{pop=p; OPEN.add(p);});   // sent: Start upload was pressed
    const note=()=>{counted=true; unconf.push(file.fdesc); lost.push(file.path.split('/').pop());};   // 2026-12-22: a file that was skipped is never silent (phase_a prints every line with "uploaded")
    try{
      await page.goto(DOCVIEW(D),{waitUntil:'domcontentloaded'});
      // the old 2.5 s + the click's own 6 s wait for the button: ends at once when the button is there or the login form shows
      const hasBtn=await pollUntil(page,()=>!!document.querySelector('input[type=password]')||[...document.querySelectorAll('input,button,a')].some(e=>/Upload Documents/i.test(e.value||e.innerText||'')),{timeout:8500,settle:200});
      if(!hasBtn) ceil('the Upload Documents button',8500);
      // no button (login page, or the page never drew it): the file is not sent, and it is said so (UNCONFIRMED), never skipped in silence
      if(!await page.evaluate(()=>[...document.querySelectorAll('input,button,a')].some(e=>/Upload Documents/i.test(e.value||e.innerText||''))).catch(()=>false)){ note(); await page.close().catch(()=>{}); continue; }
      await page.getByRole('button',{name:/Upload Documents/i}).first().click({force:true,timeout:6000}).catch(()=>{});
      for(let i=0;i<24 && !pop;i++) await page.waitForTimeout(300);
      if(!pop){ note(); await closeWindows(page); await page.close(); continue; }
      pop.on('dialog',async d=>{await d.accept().catch(()=>{});});
      // the old 2 s, then setInputFiles' own 30 s wait for the file box: ends at once when the box is there or the login form shows
      if(!await pollUntil(pop,()=>!!document.querySelector('input[type=password],input[type=file]'),{timeout:32000,settle:200}))ceil('the upload popup',32000);
      // the file box is in the page before the script that listens for the chosen file: a file set too early is never seen (no row; review 2026-12-22)
      if(!await pollUntil(pop,()=>document.readyState==='complete',{timeout:3000,settle:0}))ceil('the script of the upload popup',3000);
      await pop.locator('input[type=file]').first().setInputFiles(file.path,{timeout:2000});
      // 2026-12-22 (review round 2): the row of the file first, its boxes after it, Start last. The row comes some time after the file is chosen, and its
      // own Start button is disabled while the page still reads the file ("Start upload" skips such a row for good). The type and the name were filled
      // before the row was there: with a row later than 2.5 s the document went up under the list's first type and without a name.
      const canGo=()=>{const b=document.querySelector('.template-upload .start');return !!b&&!b.disabled&&!!document.querySelector('select[name=FTYPE]')&&!!document.querySelector('[name=FDESC]');};
      if(!await pollUntil(pop,canGo,{timeout:12500,settle:200})){ ceil('the row of the file',12500); throw new Error('no row'); }   // nothing was sent and nothing is on its way: said as UNCONFIRMED, phase_a reads the list
      const as=await pop.evaluate((fdesc)=>{const t=document.querySelector('select[name=FTYPE]'),d=document.querySelector('[name=FDESC]'),o=[...t.options].find(x=>/^Other$/i.test(x.text.trim()));
        if(o){t.value=o.value;t.dispatchEvent(new Event('change',{bubbles:true}));} d.value=fdesc;d.dispatchEvent(new Event('change',{bubbles:true}));
        return [(t.options[t.selectedIndex]||{text:''}).text.trim(),d.value];},file.fdesc);
      if(!/^Other$/i.test(as[0])||as[1]!==file.fdesc){ console.error('uploadpar: type and name of the file are not set, not sent'); throw new Error('no type'); }
      let st=false; sent=true;
      try{ await pop.getByRole('button',{name:/Start upload/i}).first().click({force:true,timeout:3000}); st=true;}catch(e){}
      if(!st) await pop.evaluate(()=>{var b=[...document.querySelectorAll('button,a,input')].find(e=>/Start upload/i.test((e.innerText||e.value||'')));if(b)b.click();});
      // r9: the confirm wait shares the run budget too (2200 s of phase_a's 2400 s), so the run ends itself and closes its popups
      let ok=false; const t0=Date.now(), lim=Math.min(1000*(Number(process.env.UPLOAD_WAIT_S)||90), RUN_T0+2200000-Date.now());
      // the list never read: this file cannot be confirmed here. Wait the old fixed time so the next popup does not start on top
      // of this upload (DBB1830, 2026-12-14), and report it unconfirmed: phase_a's verify after this script decides
      if(before<0){ await pop.waitForTimeout(15000); }
      while(!ok && before>=0 && Date.now()-t0<lim){ const n=await pdfRows(chk,D,6000); if(n>=0&&n>before){ before=n; ok=true; break; } await chk.waitForTimeout(1000); }
      if(ok){ done++; counted=true; } else note();
    }catch(e){ if(!counted) note(); }   // review r6: a file that threw is said, not only counted
    // review r7: an unconfirmed file may still be uploading (XHR in the popup): closing now would cut it off. Wait while the
    // popup still shows an upload in progress (as uploadphotos), at most UPLOAD_DRAIN_S (default 240 s), then close it.
    // r8: one budget for the whole run, so the drains of many slow files never push the run past phase_a's 2400 s limit
    const open=lost.includes(file.path.split('/').pop());   // this file is not confirmed (its name alone would also hold for an earlier file of the same name)
    if(pop&&!pop.isClosed()&&sent&&open){ const t1=Date.now(), dl=Math.min(1000*(Number(process.env.UPLOAD_DRAIN_S)||240), RUN_T0+2200000-Date.now());
      while(Date.now()-t1<dl){ const left=await pop.evaluate(()=>document.querySelectorAll('.template-upload').length).catch(()=>0); if(!left) break; await pop.waitForTimeout(2000).catch(()=>{}); } }
    // review r11: an unconfirmed file closed at or past the run's limit (its wait was cut short) may still land: say RANOVER, so
    // phase_a never sends it a second time (also when it is the plate's last file)
    if(open&&Date.now()-RUN_T0>2195000) console.log(PLATE,'RANOVER: the upload run reached its 2200 s limit');
    if(pop) await pop.close().catch(()=>{});   // review r6: the upload popup is never left in the shared Chrome
    await page.close().catch(()=>{});
    // r9: an unconfirmed file may have landed during the drain: count again, or the next file would be "confirmed" by its row
    if(open) before=await pdfRows(chk,D,8000,1000);
  }
  await chk.close().catch(()=>{});
  const page2=await ctx.newPage();
  await page2.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${D.cid}&extid=${D.ext}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'}).catch(()=>{});
  if(!await pollUntil(page2,()=>!!document.querySelector('input[type=password]')||/Documentation 1 per page/.test(document.body.innerText)||document.querySelectorAll('a[href*=SVCDOCAttView]').length>0,{timeout:2500,settle:300}))ceil('the document list',2500);
  const n=await page2.evaluate(()=>document.querySelectorAll('a[href*=SVCDOCAttView]').length).catch(()=>'?');
  await page2.close().catch(()=>{});
  return PLATE+': uploaded '+done+'/'+D.files.length+' docsInList='+n+(unconf.length?' UNCONFIRMED '+unconf.join(',')+'\n'+PLATE+' NOT CONFIRMED FILES '+lost.join(','):'');   // which files: two can carry one name (phase_a.py)
}
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
const ctx=b.contexts()[0];
const r=await Promise.all(PLATES.map(p=>uploadOne(ctx,p)));
r.forEach(x=>console.log(x));
await b.close();
