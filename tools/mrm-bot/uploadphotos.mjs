import { chromium } from 'playwright-core'; import { readFileSync, statSync } from 'fs'; import { pollUntil, closeAll, closeOnTerm } from './waitready.mjs';
// WHY = the ABORT line of a stop whose reason is known; without one the line below tells whether any Start upload was pressed.
const OPEN=new Set();let STARTED=false,WHY='',SAID=false;closeOnTerm(OPEN);
const stop=()=>{if(!SAID)console.log(WHY||(STARTED?'ABORT batch (crashed)':'ABORT batch (nothing sent)'));SAID=true;};
process.on('uncaughtException',async e=>{console.error('uploadphotos: '+String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));stop();/* review r11/r12: photos.py reads the list again and resumes; registered first so a CDP connect or photoplan failure is caught too, and "nothing sent" only before any Start upload */for(const p of OPEN)await p.close().catch(()=>{});process.exit(1);});// review r6: a throw never leaves an upload tab open
// WIN (2026-12-22, optional): photos per upload window. The run then sends the plan in windows of WIN, one after the other, and reads the list once before and
// once after (photos.py started this script anew for every 30 photos before). Without WIN: one window of up to 250, as before.
const [,,PLATE,CID,EXT,FROM,TO,WIN]=process.argv;const LIM=+WIN>0?Math.min(+WIN,250):250;const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
// MAX_S (photos.py, phase_b.py) = the run's own time limit, a minute before the one its caller would kill it at: it says how far it got and closes its page
let NOW=null,AT=0;   // the window that is sending: [page, first photo, photos], and how many photos of the plan are in before it
if(+process.env.MAX_S>0)setTimeout(async()=>{WHY='ABORT batch (time limit reached, page closed)';console.error(`uploadphotos: ${PLATE} not done after ${process.env.MAX_S} s, its page is closed and nothing more is sent`);
 if(NOW)await Promise.race([inOrder(...NOW),new Promise(r=>{setTimeout(r,3000);})]);else upTo(AT);await closeAll(OPEN,10000);stop();process.exit(1);},1000*process.env.MAX_S).unref();
const ALL=JSON.parse(readFileSync('photoplan.json','utf8'))[PLATE].slice(+FROM,+TO);
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const DV=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${CID}&extid=${EXT}&corole=4&${SESS}`;
// 2026-12-22 speed job: the fixed waits (3 s, 3 s + 80 ms/photo, 2 s, 3 s) are polls with the same ceilings. A ceiling that is hit says so on stderr
// (stdout keeps its old lines: photos.py and the worker read them).
const ceil=(what,ms)=>console.error('uploadphotos: '+what+' not ready after '+ms+' ms, going on');
// photos already in the case's list BEFORE this window: the list after the upload is read until it holds before + what the page reported stored
let n0=null;
{const p0=await ctx.newPage();await p0.goto(DV,{waitUntil:'domcontentloaded'}).catch(()=>{});
 // the page's footer text can be there before its rows: a count is believed when it held for 0.3 s (some rows) or 1 s (none), 3 s in all
 for(let last=-1,same=Date.now(),t=Date.now();Date.now()-t<3000;await p0.waitForTimeout(100)){
  const [n,foot]=await p0.evaluate(()=>[document.querySelector('input[type=password]')?-2:document.querySelectorAll('a[href*=SVCDOCAttView]').length,/Documentation 1 per page/.test(document.body.innerText)]).catch(()=>[-1,false]);
  if(n===-2)break;
  if(n!==last){last=n;same=Date.now();}
  if((n>0&&Date.now()-same>=300)||(n===0&&foot&&Date.now()-same>=1000)){n0=n;break;}
 }
 await p0.close().catch(()=>{});}
let stored=0;
// 2026-11-30 (WYP5152 test): Playwright refuses setInputFiles over 50 MB on a CDP browser. Fix: give Chrome the file PATHS via
// CDP DOM.setFileInputFiles (Chrome reads the disk itself, no size limit) -> one batch of up to 250 files. SIZE_SPLIT=1 = old 45 MB batches.
const GROUPS=[];{let g=[],sz=0,st=0;ALL.forEach((x,i)=>{const f=statSync(x[0]).size;if(g.length&&(g.length>=LIM||(process.env.SIZE_SPLIT==='1'&&sz+f>45*1048576))){GROUPS.push([st,g]);g=[];sz=0;st=i;}g.push(x);sz+=f;});if(g.length)GROUPS.push([st,g]);}
// The photos in Merimen must stay a clean start of the plan (photos.py resumes from Merimen's count): a window that did not go through ends the run with an
// ABORT batch line and WITHOUT "docs now", nothing is sent behind the gap (review r13). That holds for a window whose rows or photo types do not fit too,
// and for photos refused at the END of a window (25 of 30 in: photos.py goes on from 25). One photo refused in the middle is no clean start to go on
// from: the rest is sent, and photos.py sends that one once more at the end, as for a photo Merimen dropped (review 2026-12-22).
const STALL=(+process.env.UPLOAD_STALL_S||900)*1000;
const IDLE=(+process.env.UPLOAD_IDLE_S||10)*1000;
const gone=(p)=>p.evaluate(()=>!!document.querySelector('input[type=password]')||/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body.innerText)).catch(()=>false);
// open the upload page, give it the files, set type and name in every row; nothing is sent yet, so photos.py's run may do this twice for one window
const prepare=async(pop,s,B)=>{
 pop.on('dialog',d=>d.accept().catch(()=>{}));
 await pop.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=SVCdoc&fuseaction=dsp_docupload&domainid=1&objid=${CID}&corole=4&docclassid=2&maxno=250&picwidth=&picheight=&picfixort=&BCO_FLAGMODE=ADD&BCOREAD=&BCOCONTROL=&SHOWLABEL=0&DEFAULTSEL=&nolayout=1&${SESS}`,{waitUntil:'domcontentloaded'});
 if(!await pollUntil(pop,()=>!!document.querySelector('input[type=password],input[type=file]'),{timeout:3000,settle:200}))ceil('the upload page',3000);
 // the file box is in the page before the script that listens for the chosen files: files set too early are never seen (no row; review 2026-12-22)
 if(!await pollUntil(pop,()=>document.readyState==='complete',{timeout:3000,settle:0}))ceil('the script of the upload page',3000);
 // 2026-12-02: a lapsed session shows the login page: say so (photos.py logs in again and resumes from Merimen's count), never wait on it
 if(await gone(pop))return null;
 try{const cdp=await ctx.newCDPSession(pop);const {root}=await cdp.send('DOM.getDocument',{depth:-1,pierce:true});const {nodeId}=await cdp.send('DOM.querySelector',{nodeId:root.nodeId,selector:'input[type=file]'});await cdp.send('DOM.setFileInputFiles',{files:B.map(x=>x[0]),nodeId});}
 catch(e){console.log('CDP file set failed, fallback',String(e).slice(0,80));await pop.locator('input[type=file]').first().setInputFiles(B.map(x=>x[0]));}
 // the page draws one row (type box + name box) per file after the files are chosen: wait until every row is there and the count holds
 if(!await pollUntil(pop,(w)=>document.querySelectorAll('select[name=FTYPE]').length===w&&document.querySelectorAll('input[name=FDESC]').length===w,{timeout:3000+B.length*80,settle:300,arg:B.length}))ceil('the rows of '+B.length+' files',3000+B.length*80);
 // 2026-12-22 (TBD5045: 9 of 30 sent, then nothing for 15 min): a row's own Start button stays disabled while the page still reads that photo,
 // and "Start upload" skips such a row for good: wait until every row can be sent
 const every=3000+B.length*1000;
 if(!await pollUntil(pop,(w)=>{const b=[...document.querySelectorAll('.template-upload .start')];return b.length===w&&b.every(x=>!x.disabled);},{timeout:every,settle:300,arg:B.length}))
  throw new Error('the Start buttons of '+B.length+' photos not ready after '+every+' ms, nothing sent');   // starting now would leave photos unsent; the caller opens the page once more
 return pop.evaluate((B)=>{const T=[...document.querySelectorAll('select[name=FTYPE]')],D=[...document.querySelectorAll('input[name=FDESC]')];const bad=[];
  B.forEach((x,i)=>{const s=T[i],d=D[i];if(!s||!d){bad.push(i);return;}const o=[...s.options].find(o=>o.text.trim()===x[1]);if(!o){bad.push('type'+i);return;}s.value=o.value;if(window.jQuery)jQuery(s).val(o.value).trigger('change');else s.dispatchEvent(new Event('change',{bubbles:true}));d.value=x[2];d.dispatchEvent(new Event('change',{bubbles:true}));d.dispatchEvent(new Event('input',{bubbles:true}));});
  return {rows:T.length,bad};},B);
};
// a run that stops halfway says how many photos the page itself finished, in the plan's order and without a gap: with that photos.py may go on
// although the names repeat (12 x Tailgate). A gap = nothing is said, and the photos are looked at by hand. -> true when it was said.
let order=true;
const inOrder=async(page,s,B)=>{
 const d=order?await page.evaluate(()=>[...document.querySelectorAll('.template-download')].map(e=>[!/error|fail/i.test(e.className)&&!/^\s*(error|fail)/i.test(e.innerText||''),e.innerText||''])).catch(()=>null):null;
 const k=d?d.filter(x=>x[0]).length:0,base=(x)=>String(x[0]).split('/').pop();
 if(!d||!B.slice(0,k).every((x,i)=>d[i]&&d[i][0]&&new RegExp('(^|\\s)'+base(x).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'(\\s|$)').test(d[i][1]))){order=false;return false;}
 if(k===B.length)return false;
 upTo(FROM*1+s+k);return true;
};
// said once: every photo before `at` is in, in the plan's order. FROM itself is such a count: photos.py starts only behind photos Merimen holds
const upTo=(at)=>{if(order&&at)console.error(`uploadphotos: ${PLATE} finished in order: ${at}`);order=false;};
for(const [s,B] of GROUPS){
 const at=FROM*1+s,tw=Date.now();let page,r;AT=at;
 for(let first=true;;first=false){
  page=await ctx.newPage();OPEN.add(page);
  try{r=await prepare(page,s,B);break;}
  catch(e){await page.close().catch(()=>{});console.error(`uploadphotos: window ${at}: the upload page failed before anything was sent, ${first?'once more':'the run ends here'}: `+String(e).split('\n')[0].slice(0,160));if(!first){upTo(at);throw e;}}
 }
 if(!r){upTo(at);   // every window before this one went in whole
  console.log(PLATE,'LOGGEDOUT: the upload page shows the Merimen login');await page.close().catch(()=>{});await b.close();process.exit(0);}
 console.log(PLATE,'batch',at,JSON.stringify(r));
 // review r12: only a form closed before any Start upload of this call sent nothing
 if(r.rows!==B.length||r.bad.length){upTo(at);console.log(STARTED?'ABORT batch (form short)':'ABORT batch (nothing sent)');await page.close().catch(()=>{});await b.close();process.exit(0);}
 try{
  STARTED=true;NOW=[page,s,B];
  await page.locator('button.start,button:has-text("Start upload")').first().click({force:true});
  // 900 s without one more finished photo (before: 900 s per window, then the run went on as if every photo were in)
  for(let left=-1,t=Date.now(),idle=0;;await page.waitForTimeout(300)){
   const st=await page.evaluate(()=>{const w=[...document.querySelectorAll('.template-upload')];return [w.length,w.filter(x=>{const b=x.querySelector('.start');return b&&!b.disabled;}).length];}).catch(()=>null);
   if(!st){WHY||='ABORT batch (upload state not read)';throw new Error(`window ${at}: the upload page could not be read`);}   // review r13: never taken for finished
   const [n,unsent]=st;if(!n)break;
   // every row still here has a working Start button = none of them is being sent: end the run, photos.py goes on from Merimen's count
   if(unsent<n)idle=0;else if(!idle)idle=Date.now();else if(Date.now()-idle>=IDLE){WHY='ABORT batch (upload not finished)';throw new Error(`window ${at}: ${n} of ${B.length} photos were never sent (nothing under way for ${IDLE/1000} s)`);}
   if(n!==left){left=n;t=Date.now();}
   // review r13: a cut upload (photos.py reads the list again and resumes), never a done chunk
   else if(Date.now()-t>=STALL){WHY='ABORT batch (upload not finished)';throw new Error(`window ${at}: ${n} of ${B.length} photos are still waiting, none finished for ${STALL/1000} s`);}
  }
  // the old fixed 2 s: the page has finished when no row waits any more and, if it shows finished rows, all of them are there
  if(!await pollUntil(page,(w)=>{const dn=document.querySelectorAll('.template-download').length;return document.querySelectorAll('.template-upload').length===0&&(dn===0||dn>=w);},{timeout:2000,settle:300,arg:B.length}))ceil('the finished rows',2000);
  const ok=await page.evaluate(()=>{const d=[...document.querySelectorAll('.template-download')];return d.length?d.filter(e=>!/error|fail/i.test(e.className)&&!/^\s*(error|fail)/i.test(e.innerText||'')).length:-1;}).catch(()=>-1);
  stored+=ok>=0?ok:B.length;
  // refused at the end of the window: stop here (above). One photo sent on its own (photos.py's second try) ends as before, and a lapsed session is no
  // refusal: the next upload page or the list below says LOGGEDOUT
  if(ok>=0&&ok<B.length&&await inOrder(page,s,B)&&ALL.length>1){
   await page.goto(DV,{waitUntil:'domcontentloaded'}).catch(()=>{});
   if(!await gone(page)){WHY='ABORT batch (upload not finished)';throw new Error(`window ${at}: ${B.length-ok} of ${B.length} photos were refused`);}
  }
 }catch(e){await inOrder(page,s,B);throw e;}
 finally{NOW=null;AT=at+B.length;await page.close().catch(()=>{});}
 console.error(`uploadphotos: ${PLATE} window ${at}: ${B.length} photos in ${((Date.now()-tw)/1000).toFixed(1)} s`);
}
const p2=await ctx.newPage();OPEN.add(p2);
// the old fixed 2 s + 3 s: until the list holds before + stored. The list is drawn once per load, so one that is drawn and still short after 1 s is
// loaded again (reading only, nothing is sent again) until 5 s are over; a photo Merimen dropped costs those 5 s, then the count says 29
let full=false;const want=n0===null?null:n0+stored,t0=Date.now();
while(!full&&Date.now()-t0<5000){
 await p2.goto(DV,{waitUntil:'domcontentloaded'});
 for(let last=-1,same=Date.now();Date.now()-t0<5000;await p2.waitForTimeout(150)){
  const [n,drawn]=await p2.evaluate(()=>[document.querySelector('input[type=password]')?-2:document.querySelectorAll('a[href*=SVCDOCAttView]').length,/Documentation 1 per page/.test(document.body.innerText)]).catch(()=>[-1,false]);
  if(n===-2||(want!==null&&n>=want)){full=true;break;}
  if(n!==last){last=n;same=Date.now();}
  else if(drawn&&Date.now()-same>=1000){full=want===null;break;}
 }
}
if(!full)ceil('the photo list',5000);
if(await gone(p2)){console.log(PLATE,'LOGGEDOUT: the photo list shows the Merimen login after the upload');await p2.close();await b.close();process.exit(0);}
console.log('docs now',await p2.evaluate(()=>document.querySelectorAll('a[href*=SVCDOCAttView]').length));
const t=await p2.evaluate(()=>document.body.innerText.replace(/\s+/g,' '));console.log(t.slice(t.indexOf('Thumbnail'),t.indexOf('Thumbnail')+900));
await p2.close();await b.close();
