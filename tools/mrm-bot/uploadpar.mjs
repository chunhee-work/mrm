import { chromium } from 'playwright-core';
const RUN_T0=Date.now();   // review r8: the start of this run (the popup drains share one budget)
import { readFileSync } from 'fs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const U=JSON.parse(readFileSync(process.argv[4],'utf8'));
// 2026-12-14 (web DBB1830: 2 PDFs "uploaded 2/2", only 1 in Merimen; the 4.0 MB one): a fixed 6 s wait after Start upload counted a
// file as done before it landed, and the next file's popup started on top of it. Now each file is done only when the PDF row count of
// the case's dsp_docview has gone up (popup left open while it uploads, up to UPLOAD_WAIT_S, default 90 s); else "unconfirmed".
const DOCVIEW=D=>`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${D.cid}&extid=${D.ext}&corole=4&${SESS}`;
async function pdfRows(pg,D,wait){
  await pg.goto(DOCVIEW(D),{waitUntil:'domcontentloaded'}).catch(()=>{});
  // review 2026-12-18: a list that has not loaded yet must read as -1 (unknown), never as 0 rows: with 0 the old rows of a put-back
  // case counted as "the new file landed". Loaded = a file row shows, or the page's own Upload Documents button (an empty list has it too)
  const loaded=await pg.waitForFunction(()=>/\d+\s[^]*Load (PDF|JPG)/.test(document.body.innerText)||/Upload Documents/i.test(document.body.innerText)||[...document.querySelectorAll('input')].some(e=>/Upload Documents/i.test(e.value||'')),null,{timeout:wait}).then(()=>true).catch(()=>false); await pg.waitForTimeout(800);
  if(!loaded) return -1;
  return pg.evaluate(()=>[...document.querySelectorAll('tr')].filter(tr=>(/^\s*\d+\s/.test(tr.innerText)&&/Load PDF/.test(tr.innerText))).length).catch(()=>-1);
}
async function uploadOne(ctx,PLATE){
  const D=U[PLATE]; let done=0; const unconf=[];
  const chk=await ctx.newPage(); let before=await pdfRows(chk,D,8000);
  for(const [fi,file] of D.files.entries()){
    // review r10: past the run's own limit no new upload is started (one closed after Start upload could still land): the rest are
    // left unconfirmed and RANOVER tells phase_a not to send any of them a second time
    if(Date.now()-RUN_T0>2200000){ for(const f of D.files.slice(fi)) unconf.push(f.fdesc); console.log(PLATE,'RANOVER: the upload run passed its 2200 s limit'); break; }
    if(before<0) before=await pdfRows(chk,D,8000);   // the first read did not load: read again before every file, never guess
    const page=await ctx.newPage();
    let pop=null; page.on('popup',p=>{pop=p;});
    try{
      await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${D.cid}&extid=${D.ext}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'});
      await page.waitForTimeout(2500);
      await page.getByRole('button',{name:/Upload Documents/i}).first().click({force:true,timeout:6000}).catch(()=>{});
      for(let i=0;i<24 && !pop;i++) await page.waitForTimeout(300);
      if(!pop){ await page.close(); unconf.push(file.fdesc); continue; }
      pop.on('dialog',async d=>{await d.accept().catch(()=>{});});
      await pop.waitForTimeout(2000);
      await pop.locator('input[type=file]').first().setInputFiles(file.path);
      await pop.waitForTimeout(2500);
      await pop.evaluate((fdesc)=>{var ft=document.querySelector('select[name=FTYPE]');if(ft)for(var i=0;i<ft.options.length;i++){if(/^Other$/i.test(ft.options[i].text.trim())){ft.value=ft.options[i].value;ft.dispatchEvent(new Event('change',{bubbles:true}));break;}}var fd=document.querySelector('[name=FDESC]');if(fd){fd.value=fdesc;fd.dispatchEvent(new Event('change',{bubbles:true}));}},file.fdesc);
      let st=false;
      try{ await pop.getByRole('button',{name:/Start upload/i}).first().click({force:true,timeout:3000}); st=true;}catch(e){}
      if(!st) await pop.evaluate(()=>{var b=[...document.querySelectorAll('button,a,input')].find(e=>/Start upload/i.test((e.innerText||e.value||'')));if(b)b.click();});
      await pop.waitForTimeout(3000);
      // r9: the confirm wait shares the run budget too (2200 s of phase_a's 2400 s), so the run ends itself and closes its popups
      let ok=false; const t0=Date.now(), lim=Math.min(1000*(Number(process.env.UPLOAD_WAIT_S)||90), RUN_T0+2200000-Date.now());
      // the list never read: this file cannot be confirmed here. Wait the old fixed time so the next popup does not start on top
      // of this upload (DBB1830, 2026-12-14), and report it unconfirmed: phase_a's verify after this script decides
      if(before<0){ await pop.waitForTimeout(12000); }
      while(!ok && before>=0 && Date.now()-t0<lim){ const n=await pdfRows(chk,D,6000); if(n>=0&&n>before){ before=n; ok=true; break; } await chk.waitForTimeout(3000); }
      if(ok) done++; else unconf.push(file.fdesc);
    }catch(e){ if(!unconf.includes(file.fdesc)) unconf.push(file.fdesc); }   // review r6: a file that threw is said, not only counted
    // review r7: an unconfirmed file may still be uploading (XHR in the popup): closing now would cut it off. Wait while the
    // popup still shows an upload in progress (as uploadphotos), at most UPLOAD_DRAIN_S (default 240 s), then close it.
    // r8: one budget for the whole run, so the drains of many slow files never push the run past phase_a's 2400 s limit
    if(pop&&!pop.isClosed()&&unconf.includes(file.fdesc)){ const t1=Date.now(), dl=Math.min(1000*(Number(process.env.UPLOAD_DRAIN_S)||240), RUN_T0+2200000-Date.now());
      while(Date.now()-t1<dl){ const left=await pop.evaluate(()=>document.querySelectorAll('.template-upload').length).catch(()=>0); if(!left) break; await pop.waitForTimeout(2000).catch(()=>{}); } }
    // review r11: an unconfirmed file closed at or past the run's limit (its wait was cut short) may still land: say RANOVER, so
    // phase_a never sends it a second time (also when it is the plate's last file)
    if(unconf.includes(file.fdesc)&&Date.now()-RUN_T0>2195000) console.log(PLATE,'RANOVER: the upload run reached its 2200 s limit');
    if(pop) await pop.close().catch(()=>{});   // review r6: the upload popup is never left in the shared Chrome
    await page.close().catch(()=>{});
    // r9: an unconfirmed file may have landed during the drain: count again, or the next file would be "confirmed" by its row
    if(unconf.includes(file.fdesc)) before=await pdfRows(chk,D,8000);
  }
  await chk.close().catch(()=>{});
  const page2=await ctx.newPage();
  await page2.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${D.cid}&extid=${D.ext}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'}).catch(()=>{});
  await page2.waitForTimeout(2500);
  const n=await page2.evaluate(()=>document.querySelectorAll('a[href*=SVCDOCAttView]').length).catch(()=>'?');
  await page2.close().catch(()=>{});
  return PLATE+': uploaded '+done+'/'+D.files.length+' docsInList='+n+(unconf.length?' UNCONFIRMED '+unconf.join(','):'');
}
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
const ctx=b.contexts()[0];
const r=await Promise.all(PLATES.map(p=>uploadOne(ctx,p)));
r.forEach(x=>console.log(x));
await b.close();
