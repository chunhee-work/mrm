import { chromium } from 'playwright-core'; import { readFileSync, statSync } from 'fs';
const OPEN=new Set();let STARTED=false;process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));console.log(STARTED?'ABORT batch (crashed)':'ABORT batch (nothing sent)');/* review r11/r12: photos.py reads the list again and resumes; registered first so a CDP connect or photoplan failure is caught too, and "nothing sent" only before any Start upload */for(const p of OPEN)await p.close().catch(()=>{});process.exit(1);});// review r6: a throw never leaves an upload tab open
const [,,PLATE,CID,EXT,FROM,TO]=process.argv;const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const ALL=JSON.parse(readFileSync('photoplan.json','utf8'))[PLATE].slice(+FROM,+TO);
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const DV=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${CID}&extid=${EXT}&corole=4&${SESS}`;
// 2026-11-30 (WYP5152 test): Playwright refuses setInputFiles over 50 MB on a CDP browser. Fix: give Chrome the file PATHS via
// CDP DOM.setFileInputFiles (Chrome reads the disk itself, no size limit) -> one batch of up to 250 files. SIZE_SPLIT=1 = old 45 MB batches.
const GROUPS=[];{let g=[],sz=0,st=0;ALL.forEach((x,i)=>{const f=statSync(x[0]).size;if(g.length&&(g.length>=250||(process.env.SIZE_SPLIT==='1'&&sz+f>45*1048576))){GROUPS.push([st,g]);g=[];sz=0;st=i;}g.push(x);sz+=f;});if(g.length)GROUPS.push([st,g]);}
for(const [s,B] of GROUPS){
 const page=await ctx.newPage();OPEN.add(page);const pop=page;
 pop.on('dialog',d=>d.accept().catch(()=>{}));
 await pop.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=SVCdoc&fuseaction=dsp_docupload&domainid=1&objid=${CID}&corole=4&docclassid=2&maxno=250&picwidth=&picheight=&picfixort=&BCO_FLAGMODE=ADD&BCOREAD=&BCOCONTROL=&SHOWLABEL=0&DEFAULTSEL=&nolayout=1&${SESS}`,{waitUntil:'domcontentloaded'});await pop.waitForTimeout(3000);
 // 2026-12-02: a lapsed session shows the login page: say so (photos.py logs in again and resumes from Merimen's count), never wait on it
 if(await pop.evaluate(()=>!!document.querySelector('input[type=password]')||/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body.innerText)).catch(()=>false)){console.log(PLATE,'LOGGEDOUT: the upload page shows the Merimen login');await page.close().catch(()=>{});await b.close();process.exit(0);}
 try{const cdp=await ctx.newCDPSession(pop);const {root}=await cdp.send('DOM.getDocument',{depth:-1,pierce:true});const {nodeId}=await cdp.send('DOM.querySelector',{nodeId:root.nodeId,selector:'input[type=file]'});await cdp.send('DOM.setFileInputFiles',{files:B.map(x=>x[0]),nodeId});}
 catch(e){console.log('CDP file set failed, fallback',String(e).slice(0,80));await pop.locator('input[type=file]').first().setInputFiles(B.map(x=>x[0]));}await pop.waitForTimeout(3000+B.length*80);
 const r=await pop.evaluate((B)=>{const T=[...document.querySelectorAll('select[name=FTYPE]')],D=[...document.querySelectorAll('input[name=FDESC]')];const bad=[];
  B.forEach((x,i)=>{const s=T[i],d=D[i];if(!s||!d){bad.push(i);return;}const o=[...s.options].find(o=>o.text.trim()===x[1]);if(!o){bad.push('type'+i);return;}s.value=o.value;if(window.jQuery)jQuery(s).val(o.value).trigger('change');else s.dispatchEvent(new Event('change',{bubbles:true}));d.value=x[2];d.dispatchEvent(new Event('change',{bubbles:true}));d.dispatchEvent(new Event('input',{bubbles:true}));});
  return {rows:T.length,bad};},B);
 console.log(PLATE,'batch',FROM*1+s,JSON.stringify(r));
 if(r.rows!==B.length||r.bad.length){console.log(STARTED?'ABORT batch (form short)':'ABORT batch (nothing sent)');await page.close();break;}// review r12: only a form closed before any Start upload of this call sent nothing
 STARTED=true;await pop.locator('button.start,button:has-text("Start upload")').first().click({force:true});
 let left=-1;for(let i=0;i<900;i++){await pop.waitForTimeout(1000);left=await pop.evaluate(()=>document.querySelectorAll('.template-upload').length).catch(()=>-1);if(left<0){console.log('ABORT batch (upload state not read)');break;}if(!left)break;}
 // review r13: still uploading after 900 s is a cut upload too (photos.py reads the list again and resumes), never a done chunk
 if(left>0)console.log('ABORT batch (upload not finished)');
 await pop.waitForTimeout(2000);await page.close().catch(()=>{});if(left!==0)break;// review r13: no next group behind an unconfirmed one
}
const p2=await ctx.newPage();OPEN.add(p2);await p2.goto(DV,{waitUntil:'domcontentloaded'});await p2.waitForTimeout(3000);
if(await p2.evaluate(()=>!!document.querySelector('input[type=password]')||/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body.innerText)).catch(()=>false)){console.log(PLATE,'LOGGEDOUT: the photo list shows the Merimen login after the upload');await p2.close();await b.close();process.exit(0);}
console.log('docs now',await p2.evaluate(()=>document.querySelectorAll('a[href*=SVCDOCAttView]').length));
const t=await p2.evaluate(()=>document.body.innerText.replace(/\s+/g,' '));console.log(t.slice(t.indexOf('Thumbnail'),t.indexOf('Thumbnail')+900));
await p2.close();await b.close();
