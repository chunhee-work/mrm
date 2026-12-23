import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'fs';
import { pollUntil, navWatch, closeWindows } from './waitready.mjs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const ALL=JSON.parse(readFileSync(process.argv[4],'utf8'));
// 6th word: nothing = fill only (dry run) | "submit" = fill and send, each plate for itself (website worker) | "go" + '{"PLATE":"workshop COID"}' (Mac, phase_a.py):
// one run fills every form, waits until ALL are filled and every workshop is the one asked for, then sends them. One wrong or missing workshop = nobody is sent.
// go prints each plate's lines at once: `<P> FILL …`, `<P> SENDING` (from here a case may exist), then `<P>: … => …`, `<P>: ERR …` or, when nothing of it was sent, `<P>: NOTSENT …`.
const MODE=process.argv[5]||'', GO=MODE==='go', DO=MODE==='submit'||GO;
const WANT=GO?JSON.parse(process.argv[6]||'{}'):{};
const tell={}, filled=PLATES.map(p=>new Promise(r=>{tell[p]=r;}));   // per plate: '' = filled, right workshop | 'rep=…' = wrong or no workshop | 'ERR' = not filled (left out)
function fmtIC(s){s=(''+(s||'')).replace(/[^0-9]/g,'');return s.length==12?s.slice(0,6)+'-'+s.slice(6,8)+'-'+s.slice(8):(s||'-');}
async function createOne(ctx,PLATE){
 const D=ALL[PLATE]; const page=await ctx.newPage();
 // failed: Merimen's answers that came to nothing (no connection, status 400 or more) since it was last set to 0, form and Lookup window together
 let pop=null,failed=0; const popWay=new Set(), asks=r=>own(r)&&/^(document|xhr|fetch)$/.test(r.resourceType());
 const watch=p=>{p.on('requestfailed',r=>{if(asks(r)&&!/ABORTED/.test((r.failure()||{}).errorText||''))failed++;});p.on('response',r=>{if(r.status()>=400&&asks(r.request()))failed++;});};
 watch(page); page.on('popup',p=>{pop=p;watch(p);const off=r=>popWay.delete(r);p.on('request',r=>{if(own(r))popWay.add(r);});p.on('requestfinished',off);p.on('requestfailed',off);});
 const dialogs=[]; page.on('dialog',async d=>{dialogs.push(d.message().slice(0,80));await d.accept().catch(()=>{});});
 const T=(n,v)=>page.evaluate(({n,v})=>{var e=document.querySelector('[name='+n+']');if(!e)return 0;e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 1;},{n,v});
 const SV=(n,rx)=>page.evaluate(({n,rx})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var o=[...s.options].find(x=>new RegExp(rx,'i').test(x.text.trim()));if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,rx});
// Manager / Adjuster by name (playbook 02: exact text, first match; the plain name, not the alternate spelling). 1 = set, 0 = no such name,
// ? = the list is not there or still empty.
// A name typed on the website is plain text, never a pattern. The Mac (no MRM_WORKER) falls back to the old loose match.
 const SVname=(n,name)=>page.evaluate(({n,name,loose})=>{var s=document.querySelector('select[name='+n+']');if(!s||![...s.options].some(x=>x.value!==''))return '?';var norm=x=>(''+x).replace(/\s+/g,' ').trim().toLowerCase();var bare=x=>norm(x).replace(/^(\([^)]*\)\s*)+/,'');var os=[...s.options].filter(x=>x.value!=='');var o=os.find(x=>norm(x.text)===norm(name))||(norm(name)===bare(name)?os.find(x=>bare(x.text)===bare(name)):null);if(!o&&loose){try{o=os.find(x=>new RegExp(name,'i').test(x.text.trim()));}catch(e){}}if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,name,loose:process.env.MRM_WORKER!=='1'});
 // review r20: a list filled by AJAX (the model list after the make) may still be loading: wait up to 20 s for the option; 0 = not there
 const SVval=async(n,v)=>{for(let i=0;i<40;i++){const r=await page.evaluate(({n,v})=>{var s=document.querySelector('select[name='+n+']');if(!s)return -1;if(![...s.options].some(x=>x.value===String(v)))return 0;s.value=String(v);s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return s.value===String(v)?1:0;},{n,v});if(r===1)return 1;if(r===-1)return 0;await page.waitForTimeout(500);}return 0;};
 const SVhour=(n,hh)=>page.evaluate(({n,hh})=>{var s=document.querySelector('select[name='+n+']');if(!s){var t=document.querySelector('input[name='+n+']');if(!t)return 0;t.value=(hh.length>2?hh:hh+':00');t.dispatchEvent(new Event('change',{bubbles:true}));if(t.onblur)t.onblur();return 'txt';}var o=[...s.options].find(x=>new RegExp('^'+hh+':').test(x.text.trim()));if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,hh});
 const log=[]; let out=false;   // out: the press of Next has begun, a case may exist
 // Merimen's login form instead of its page: said as LOGGEDOUT in every mode, as long as Next was not pressed (the caller logs in and starts again)
 const loggedOut=()=>page.evaluate(()=>!document.querySelector('[name=ddlbInsurer]')&&(!!document.querySelector('input[type=password]')||/Not Logged|Please login|Session Timeout|Session not matched/i.test((document.body||{}).innerText||''))).catch(()=>false);
 // Waits (speed job 2026-12-22): every fixed wait is a wait for what the next line needs. Each ceiling is at least the old fixed wait;
 // a ceiling that is hit prints one "<PLATE>: WAIT ceiling <what>" line (no "=>", so the caller ignores it) and the script goes on as before.
 // On the way = Merimen's own pages, scripts and lists. Pictures, fonts and other hosts do not count: one that hangs must not hold the form up.
 const own=r=>/(^|\.)merimen\.com\.my$/i.test((()=>{try{return new URL(r.url()).hostname;}catch(e){return '';}})())&&/^(document|script|xhr|fetch|other)$/.test(r.resourceType());
 let lastNet=Date.now(),actReq=0,sentReq=0; const way=new Set(); const done=r=>{if(way.delete(r))lastNet=Date.now();};
 page.on('request',r=>{if(/fuseaction=act_/i.test(r.url()))actReq++;if(r.method()!=='GET')sentReq++;if(own(r)){way.add(r);lastNet=Date.now();}}); page.on('requestfinished',done); page.on('requestfailed',done);
 const sleep=ms=>page.waitForTimeout(ms);
 const hit=(ok,what)=>{if(!ok)console.log(PLATE+': WAIT ceiling '+what);return ok;};
 const poll=async(fn,arg,ceil,what,settle=250)=>hit(await pollUntil(page,fn,{timeout:ceil,interval:80,settle,arg}),what);
 // the page asked its server for something (a list) and nothing is on the way any more, for `ms`
 const quiet=async(ms,ceil,what)=>{const t=Date.now();while(Date.now()-t<ceil){if(Date.now()-t>=ms&&!way.size&&Date.now()-lastNet>=ms)return true;await sleep(60);}return hit(false,what);};
 const tagOld=n=>page.evaluate(n=>{var s=document.querySelector('select[name='+n+']');if(s)[...s.options].forEach(o=>{o._old=1;});},n);
 const LISTED=a=>{var s=document.querySelector('select[name='+a.n+']');if(!s)return false;return [...s.options].some(o=>o.value!==''&&(!a.strict||!o._old)&&(a.val!=null?o.value===a.val:new RegExp(a.rx,'i').test(o.text.trim())));};
 // a list that depends on the field above: wait for the wanted entry in a list that is NEW since tagOld(); if the page keeps its option
 // elements (nothing new shows), accept the old entry once nothing is on the way any more
 const waitList=async(n,rx,val,what,ceil=9000)=>{const a={n,rx,val,strict:true};
  // SV / SVval run the field's change handler twice, so the page asks for the list twice and the second answer empties the choice: both must be in
  if(await pollUntil(page,LISTED,{timeout:3000,interval:80,settle:250,arg:a})){await quiet(200,ceil-3000,what+' quiet');if(await page.evaluate(LISTED,a).catch(()=>false))return true;}
  a.strict=false; await quiet(600,ceil-3000,what+' quiet'); return poll(LISTED,a,3000,what);};
 // a fill that must still stand: the page may empty a field when it re-asks its list
 const stands=(n,rx)=>page.evaluate(({n,rx})=>{var s=document.querySelector('select[name='+n+']');if(!s||s.value==='')return false;var o=s.options[s.selectedIndex];return !rx||new RegExp(rx,'i').test(o.text.trim());},{n,rx});
 // After Next / after an OK-page / after Save: wait for Merimen's answer. OK boxes are pressed ONCE each (the mark data-mrm-ok): an OK that is
 // still on screen is waited for, never pressed again (a second press of the box that sends the form sends it twice). A button that went off
 // the screen loses its mark: shown again it is the next message in the same box (Zurich: "Policy not found!", then "charged 14 pts"). So does one whose box
 // says something else by now, once nothing was on the way for 0.6 s (a box that says "please wait" is no message). Done when a NEW document
 // (the one marked by navWatch is gone) stands still: no OK, no "Contacting ...", nothing on the way. A page that never navigates ends after
 // `idle` ms with no sign of life (the old fixed 4500 + 2500), the whole wait after `ceil`.
 const answer=async(what,{idle=4500,ceil=45000}={})=>{
  const t0=Date.now(); let last=Date.now(),nd=dialogs.length,rest=0,oks=0,okAt=0;
  while(Date.now()-t0<ceil){
   const calm=way.size===0&&Date.now()-Math.max(lastNet,okAt)>600;
   const s=await page.evaluate((calm)=>{const v=e=>(e.value||e.innerText||'').trim()==='OK'&&e.offsetParent!==null;const all=[...document.querySelectorAll('input,button')].filter(v);
    const says=e=>((e.closest('div,table,form')||e.parentElement).innerText||'').replace(/\s+/g,' ').trim().slice(0,300);
    document.querySelectorAll('[data-mrm-ok]').forEach(e=>{if(e.offsetParent===null||calm&&says(e)!==e.getAttribute('data-mrm-ok')&&!/wait|contacting|saving|processing|loading/i.test(says(e)))e.removeAttribute('data-mrm-ok');});
    const t=all.find(e=>!e.hasAttribute('data-mrm-ok'));if(t){t.setAttribute('data-mrm-ok',says(t));t.click();window.__mrmOld=1;}
    return {fresh:!window.__mrmOld,ready:document.readyState==='complete',pressed:!!t,okAny:all.length>0,contact:/Contacting .*for policy|please wait/i.test(document.body.innerText||'')};},calm).catch(()=>null);
   if(!s){last=Date.now();rest=0;await sleep(100);continue;}   // the page is changing under us
   if(dialogs.length!==nd){nd=dialogs.length;last=Date.now();}
   if(s.pressed){oks++;last=okAt=Date.now();rest=0;await sleep(100);continue;}
   if(s.contact||s.okAny||way.size>0){last=Date.now();rest=0;}
   else if(s.fresh&&s.ready){if(!rest)rest=Date.now();if(Date.now()-rest>=300)return 'new';}
   else rest=0;
   if(!s.fresh&&Date.now()-last>idle)return 'same';
   await sleep(100);}
  hit(false,what+' answer'); return 'ceil';};
 try{
  // REUSE="PLATE=cid:ext": fill an EXISTING case's create form instead of a new one (spare Lonpac case, playbook 02; user 2026-11-12)
  const RU=(process.env.REUSE||'').split(',').map(x=>x.split('=')).find(x=>x[0]===PLATE);
  const RUQ=RU?`&caseid=${RU[1].split(':')[0]}&extid=${RU[1].split(':')[1]}`:'';
  if(RU) log.push('reuse='+RU[1]);
  await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRclaim&fuseaction=dsp_clmreg${RUQ}&${SESS}`,{waitUntil:'domcontentloaded'});
  if(await loggedOut())throw new Error('LOGGEDOUT');
  // the page's own script is ready when the insurer list holds the wanted insurer (and stays so); nothing is on the way
  if(!await poll(LISTED,{n:'ddlbInsurer',val:String(D.insCOID)},8000,'insurer list')){
    if(await loggedOut())throw new Error('LOGGEDOUT');
    if(!await page.evaluate(()=>!!document.querySelector('[name=ddlbInsurer]')))throw new Error('the create form did not load');}
  await quiet(300,3000,'form load');
  const BR=D.branchMatch||'HQ|Head';
  await tagOld('ddlbINSCOID'); const insOk=await SVval('ddlbInsurer',D.insCOID); await waitList('ddlbINSCOID',BR,null,'branch list');
  let brOk=0;for(let i=0;i<8&&!brOk;i++){brOk=await SV('ddlbINSCOID',BR);if(!brOk)await sleep(1500);} // review r20: the branch list loads after the insurer
  log.push('branch='+brOk); await quiet(350,4000,'after branch');
  const ctOk=await SVval('ddlbCLAIMTYPE','TP'); await quiet(350,8000,'after claim type');
  if(D.insCOID==='64') await SV('ddlbVehClass_TMI','Private');
  await T('sleCURINSCOID',D.insCOID);
  await T('sleACCDATE',D.acc.date); log.push('time='+await SVhour('sleACCTIME',(await page.evaluate(()=>!!document.querySelector('input[name=sleACCTIME]')))?D.acc.time:D.acc.time.slice(0,2)));
  if(D.client.isCompany){await page.evaluate(()=>{var r=document.querySelector('input[name=sleCLMnmsel][value="1"]');if(r)r.click();var c=document.querySelector('input[name=sleCLMID1cel][value="1"]');if(c){c.checked=true;c.click();c.dispatchEvent(new Event('change',{bubbles:true}));}});await quiet(250,2000,'claimant radio');await T('sleCLMnm',D.client.name);await T('sleCLMID1',D.client.nric);}
  else{await page.evaluate(()=>{var r=document.querySelector('input[name=sleCLMnmsel][value="2"]');if(r)r.click();});await T('sleCLMnm',D.client.name);await T('sleCLMID1',fmtIC(D.client.nric));}
  await T('sleREGNO',PLATE); await T('sleCHANO',D.veh.chassis);
  // WORKSHOP via Lookup popup. rep= empty in the FILL line = the Lookup ANSWERED and has no such workshop (the caller asks the firm's user for the
  // right name). A Lookup that did not answer (no window, still loading, a Search that failed, a row pressed that never reached the form) ends
  // the plate here instead: nothing was sent, and nobody's name is wrong.
  const silent=(what)=>{throw new Error('the workshop Lookup did not answer ('+what+')');};
  await page.locator('#MTRworkshopbtn').click({force:true,timeout:6000}).catch(()=>{});
  for(let i=0;i<400 && !pop;i++) await page.waitForTimeout(50);
  if(!pop) silent('its window did not open');
  {
    await pop.waitForLoadState('domcontentloaded').catch(()=>{});
    if(!hit(await pollUntil(pop,()=>!!document.querySelector('input[name=MTRworkshopslcFilter],input[type=text]'),{timeout:15000,interval:80,settle:200}),'workshop popup')) silent('no search box');
    if(await pop.evaluate(()=>!!document.querySelector('input[type=password]'))) throw new Error('LOGGEDOUT');
    await pop.evaluate((kw)=>{var t=document.querySelector('input[name=MTRworkshopslcFilter],input[type=text]');t.value=kw;t.dispatchEvent(new Event('input',{bubbles:true}));t.dispatchEvent(new Event('change',{bubbles:true}));},D.workshopKeyword);
    const search=()=>{failed=0;return pop.evaluate(()=>{var b=[...document.querySelectorAll('input[type=button],button')].find(x=>/^\s*Search\s*$/i.test(x.value||x.innerText||''));if(b)b.click();}).catch(()=>{});};
    await search();
    // the answer to Search = a row that the click below will find (same text as the click looks for)
    const rowsIn=(ms)=>pollUntil(pop,(mt)=>{const rx=new RegExp(mt.replace(/[-]/g,'.'),'i');return [...document.querySelectorAll('tr,a,td')].some(e=>rx.test((e.innerText||'').replace(/\s+/g,' ').trim()));},{timeout:ms,interval:80,settle:250,arg:D.workshopMatch});
    // the Lookup is still at work: its page is not complete or its answer is on the way. Then the rows get 12 s more
    const busy=async()=>popWay.size>0||await pop.evaluate(()=>document.readyState!=='complete').catch(()=>true);
    const rows=async(ms,what)=>{if(!hit(await rowsIn(ms)||await busy()&&await rowsIn(12000),what)&&await busy())silent('still loading');};
    await rows(8000,'workshop rows');
    // 2026-12-11 (WUH1984 "Workshop not found"): the result list can still be empty 2.5 s after Search (slow Lookup). Try the click once more
    // after a longer wait (owner rule: retry once), and on a miss log the rows the Lookup did show (names only) so a real name mismatch is visible.
    // The Lookup row reads "Motor Repairer - <name> - <town>" (playbook 04), so the match is looked for in the LEAF rows first (a row with no
    // table inside it: an outer table's text holds every row), then in links and cells; the click goes to the row's link, else the row.
    const pick=()=>pop.evaluate((mt)=>{var rx=new RegExp(mt.replace(/[-]/g,'.'),'i'),tx=e=>(e.innerText||'').replace(/\s+/g,' ').trim();var t=[...document.querySelectorAll('tr')].filter(r=>!r.querySelector('tr')).find(e=>rx.test(tx(e)))||[...document.querySelectorAll('a,td')].find(e=>rx.test(tx(e)));if(!t)return'no';var c=t.closest('a')||t.querySelector('a')||t;c.click();return'clicked';},D.workshopMatch);
    let sel=await pick();
    if(sel==='no'){
      await search();
      await rows(5000,'workshop rows, second Search');
      sel=await pick(); if(sel==='clicked') log.push('ws_retry=1');
    }
    if(sel==='no'){
      // believed only when that Search was answered: no request of it failed, and the window still shows its search box or a list (an error page has neither)
      const at=await pop.evaluate(()=>{const t=(document.body||{}).innerText||'';return document.querySelector('input[type=password]')?'login':/error occurred/i.test(t)?'':document.querySelector('input[type=text]')||[...document.querySelectorAll('tr')].some(r=>(r.innerText||'').trim())?'list':'';}).catch(()=>'');
      if(at==='login') throw new Error('LOGGEDOUT');
      if(failed||!at) silent('its Search failed');
      const shown=await pop.evaluate(()=>[...document.querySelectorAll('tr')].map(r=>(r.innerText||'').replace(/\s+/g,' ').trim()).filter(t=>t&&t.length<120).slice(0,12)).catch(()=>[]);
      log.push('ws_rows='+JSON.stringify(shown));
    }
    log.push('ws='+sel);
    if(sel==='clicked'){if(!await poll(()=>{var e=document.querySelector('[name=ddlbREPCOID]');return !!(e&&e.value);},undefined,12000,'workshop filled in',300)) silent('its row was pressed, the form got no workshop');}
    else if(!pop.isClosed()) await pop.close().catch(()=>{});   // review r7: a Lookup with no match is not left open in the shared Chrome
    pop=null;
  }
  log.push('rep='+await page.evaluate(()=>(document.querySelector('[name=ddlbREPCOID]')||{}).value));
  await quiet(350,4000,'after workshop');   // the choice draws part of the form again, the Damage Type list with it (playbook 02)
  await T('slePOLNO',D.atfault.policy);
  if(D.atfault.isCoverNote){await page.evaluate(()=>{var c=document.querySelector('input[name=siISCOVERNOTE]');if(c&&!c.checked)c.click();});}
  await T('slePOLFROM',D.atfault.from); await T('slePOLTO',D.atfault.to); const npOk=await SVval('ddlbNEWPOL','1');
  var insId=D.atfault.ownerNric||D.atfault.driverNric, insName=D.atfault.ownerNric?D.atfault.ownerName:D.atfault.driverName;
  if(D.atfault.ownerIsCompany){await page.evaluate(()=>{var r=document.querySelector('input[name=sleInmsel][value="1"]');if(r)r.click();var c=document.querySelector('input[name=sleIID1cel][value="1"]');if(c){c.checked=true;c.click();c.dispatchEvent(new Event('change',{bubbles:true}));}});await quiet(250,2000,'insured radio');await T('sleInm',insName);await T('sleIID1',insId);}else{
  await T('sleInm',insName); var isPass=/[A-Za-z]/.test(insId); await T('sleIID1',isPass?insId:fmtIC(insId));
  if(isPass){await page.evaluate(()=>{var r=document.querySelector('input[name=sleIID1sel][value="3"]');if(r){r.checked=true;r.click();r.dispatchEvent(new Event('change',{bubbles:true}));}});}}
  await T('sleIPhone1',(D.client.phone||'').replace(/[^0-9]/g,''));
  if(D.client.isCompany){await page.evaluate(()=>{var r=document.querySelector('input[name=sleTPnmsel][value="1"]');if(r)r.click();var c=document.querySelector('input[name=sleTPID1cel][value="1"]');if(c){c.checked=true;c.click();c.dispatchEvent(new Event('change',{bubbles:true}));}});await T('sleTPnm',D.client.name);await T('sleTPID1',D.client.nric);}
  else{await T('sleTPnm',D.client.name);await T('sleTPID1',fmtIC(D.client.nric));}
  // review r25 (playbook 02): the two claimant-insurance fields ship DISABLED and a disabled field is not sent: tick TPOWN first
  const TPOWN=()=>page.evaluate(()=>{var c=document.getElementById('TPOWN');if(c&&!c.checked)c.click();return !!(c&&c.checked);});
  if(D.client.insCOID) log.push('tpown='+Number(await TPOWN()));
  await T('sleTPREGNO',D.atfault.plate); if(D.client.policy) await T('sleTPPOLNO',D.client.policy);
  if(D.client.insCOID) log.push('3ins='+await SVval('ddlb3INSCOID',D.client.insCOID));
  else { log.push('3ins=SKIP'); // user rule 2026-08-18: Claimant's Insurance Co NOT required when claimant has none — don't tick TPOWN, strip the chkrequired so create proceeds
    await page.evaluate(()=>{['ddlb3INSCOID','sleTPPOLNO','sleTRAILERREGNO','sleTRAILERTPREGNO'].forEach(n=>{var e=document.querySelector('[name='+n+']');if(e)e.removeAttribute('chkrequired');});}); }
  {const vc=D.insVehClass||'Private/Company'; const set=await page.evaluate((vc)=>{var sels=[...document.querySelectorAll('select')].filter(s=>{var tr=s.closest('tr');var l=tr?(tr.innerText||''):'';return (/insured vehicle class|vehicle class/i.test(l)||/VEHCLASS/i.test(s.name))&&!/_TMI/i.test(s.name);});for(const s of sels){var o=[...s.options].find(x=>new RegExp(vc.replace(/[\/]/g,'.'),'i').test(x.text));if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return s.name+'='+o.text.trim();}}return 'none';},vc); if(set!=='none') log.push('insVC='+set);}
  // the Damage Type row (when this form has one) is filled from a list the page asked for at Claim Type
  if(await page.evaluate(()=>!!document.querySelector('select[name=ddlbDAMTYPE]'))) await poll(LISTED,{n:'ddlbDAMTYPE',rx:'Collision'},6000,'damage type list');
  await SV('ddlbDAMTYPE','Collision');
  var lp=/rear/i.test(D.acc.impact)?'REAR':/^front$|front(?!.*side)/i.test(D.acc.impact)?'ON':'SIDE';
  await T('mleLossDesc','COLLISION- HEAD TO '+lp+' (INSURED HIT TP)');
  const SVw=async(n,rx)=>{for(let i=0;i<20;i++){if(await SV(n,rx))return 1;await page.waitForTimeout(500);}return 0;}; // review r26: the lists can redraw late
  const ieOk=await SVw('sleINITIALEST_DD','10,000 - 12,500'); const pcOk=await SVw('ddlbPOLCOVER',D.polcover||'Comprehensive');
  await tagOld('ddlbModel');
  if(!await SV('ddlbMan','^'+D.veh.make+'$')){await poll(LISTED,{n:'ddlbMan',rx:'^'+D.veh.make+'$'},3000,'make list'); await SV('ddlbMan','^'+D.veh.make+'$');}
  const MV=D.veh.modelValue?String(D.veh.modelValue):''; let mdOk=0;
  if(MV){await waitList('ddlbModel',null,MV,'model list'); mdOk=await SVval('ddlbModel',MV);}
  log.push('model='+mdOk);
  // review r25: the model and cover pick re-draw that part of the form, so the claimant insurance is set again after them
  const claimIns=async()=>{if(!D.client.insCOID)return;await quiet(250,3000,'after model');await TPOWN();if(D.client.policy)await T('sleTPPOLNO',D.client.policy);await SVval('ddlb3INSCOID',D.client.insCOID);};
  await claimIns();
  await T('sleCURINSCOID',D.insCOID);
  // go: nobody presses Next before every plate is filled and every workshop is right. Branch and model are looked at again after this wait (below).
  const REP=()=>page.evaluate(()=>(document.querySelector('[name=ddlbREPCOID]')||{}).value||'');
  if(GO){
    const rep=await REP(); tell[PLATE](/^\d+$/.test(rep)&&(!WANT[PLATE]||rep===String(WANT[PLATE]))?'':'rep='+rep);
    const bad=(await Promise.all(filled)).map((x,i)=>x.startsWith('rep=')?PLATES[i]+' '+x:'').filter(Boolean);
    if(bad.length){await page.close();return PLATE+': NOTSENT workshop not matched: '+bad.join(', ');}
    if(await REP()!==rep)throw new Error('the workshop changed while the other plates were filled');
  }
  // a list the page sent again after our choice empties it: the choices must still stand when Next is pressed
  if(!await stands('ddlbINSCOID',BR)){await waitList('ddlbINSCOID',BR,null,'branch list again'); brOk=await SV('ddlbINSCOID',BR); log.push('branch=again');}
  if(await page.evaluate(()=>!!document.querySelector('select[name=ddlbDAMTYPE]'))&&!await stands('ddlbDAMTYPE','Collision')){await poll(LISTED,{n:'ddlbDAMTYPE',rx:'Collision'},6000,'damage type list again'); log.push('damage='+(await SV('ddlbDAMTYPE','Collision')?'again':0));}
  if(MV&&!await page.evaluate(mv=>(document.querySelector('[name=ddlbModel]')||{}).value===mv,MV)){await waitList('ddlbModel',null,MV,'model list again'); await SVval('ddlbModel',MV); await claimIns(); log.push('model=again');}
  log.push('set='+[insOk,brOk,ctOk,ieOk,pcOk].map(Number).join(''));
  const chk=await page.evaluate(()=>{function g(n){var e=document.querySelector('[name='+n+']');return e?e.value:'?';}return {repName:g('ddlbREPCOIDTEXT'),rep:g('ddlbREPCOID'),man:g('ddlbMan'),model:g('ddlbModel'),cur:g('sleCURINSCOID'),ins3:g('ddlb3INSCOID'),tppol:g('sleTPPOLNO'),ins3off:!!(document.querySelector('[name=ddlb3INSCOID]')||{}).disabled,tppoloff:!!(document.querySelector('[name=sleTPPOLNO]')||{}).disabled};});
  const FILL=PLATE+' FILL v=next2 '+log.join(' ')+' '+JSON.stringify({...chk,tppol:undefined}); if(GO)console.log(FILL); // review r26: no policy number in the log
  if(!DO){ await page.close(); return FILL; } // v=next2: this copy writes create_next_<PLATE> and reports only Merimen's ANSWER in MSG (phase_a.py asks for it)
  const NO=GO?': NOTSENT ':': ERR ';   // the guards below stop before Next: in a go run that is NOTSENT (nothing of this plate went out)
  // review r17: the submit run looks the workshop up again; a Lookup that found nothing this time never presses Next with no repairer
  if(!/^\d+$/.test(String(chk.rep||'').trim())){await page.close();return PLATE+NO+'workshop not selected on the submit form, Next not pressed';}
  // review r20: the car model list loads after the make; a model that did not take is never submitted blank or wrong
  if(D.veh.modelValue&&String(chk.model)!==String(D.veh.modelValue)){await page.close();return PLATE+NO+'car model not set on the submit form (the model list did not load), Next not pressed';}
  // review r25 (playbook 02: the branch is locked after save, the initial estimate cannot change after notification): a field the
  // script could not set is never submitted with Merimen's default in it
  {const miss=[['insurer',insOk],['branch',brOk],['claim type',ctOk],['initial estimate',ieOk],['policy cover',pcOk],['new policy',npOk]].filter(x=>!x[1]).map(x=>x[0]);
   if(D.client.insCOID&&(String(chk.ins3)!==String(D.client.insCOID)||chk.ins3off))miss.push("claimant's insurer");
   if(D.client.insCOID&&D.client.policy&&(String(chk.tppol).trim()!==String(D.client.policy).trim()||chk.tppoloff))miss.push("claimant's policy");
   if(miss.length){await page.close();return PLATE+NO+miss.join(', ')+' not set on the submit form, Next not pressed';}}
  // website worker: the form's own hints as they stand before Next, so MSG below holds only what Merimen ANSWERED (a page still
  // loading after Next shows the same hints and must not read as a rejection: phase_a.py retries only on a real message)
  const MSGS=()=>page.evaluate(()=>{var o=[];document.querySelectorAll('*').forEach(e=>{var t=(e.childNodes[0]&&e.childNodes[0].nodeValue||'').trim();if(t&&/should|required|must|invalid|specified|cannot|please|exist|duplicate/i.test(t)&&e.offsetParent!==null&&t.length<160)o.push(t);});return [...new Set(o)];});
  let before=[]; const WK=process.env.MRM_WORKER==='1';
  if(WK||GO){try{if(WK)before=await MSGS();await page.evaluate(()=>{window.__mrm_form=1;});}catch(e){await page.close();return PLATE+NO+'form hints not read, Next not pressed';}}
  // website worker: from here a case may exist in Merimen. phase_a.py reads this file on a re-run and never submits twice blind.
  // The mark not written = Next is not pressed (a submit nobody could tell from a cut-off one).
  if(process.env.MRM_WORKER==='1'&&process.env.BATCH_DIR){try{writeFileSync(process.env.BATCH_DIR+'/create_next_'+PLATE,new Date().toISOString());}catch(e){await page.close();return PLATE+NO+'create_next mark not written, Next not pressed';}}
  // ONE press of Next. navWatch marks this document and sees the navigation request. Next is pressed by a real click when a button exists
  // (no 4 s wait for one that does not: the live Next is a link, the page's SubmitEntry() sends the form). SubmitEntry() is the fallback only
  // when the click did not happen AND nothing shows that the form went out (no navigation, no act_ request, no dialog, no box).
  const w=await navWatch(page); const NEXT='input[value*="Next"],button:has-text("Next")';
  const wentOut=async()=>w.started||actReq>0||dialogs.length>0||way.size>0||await page.evaluate(()=>!window.__mrmOld||[...document.querySelectorAll('input,button')].some(e=>(e.value||e.innerText||'').trim()==='OK'&&e.offsetParent!==null)||/Contacting .*for policy/i.test(document.body.innerText||'')).catch(()=>true);
  // The click failed but something shows that the form may be on its way (the page hung while it asked the insurer): not pressed again, the
  // answer is waited for as always, so a case made this way still gets its Manager / Adjuster (without them the worklist never shows it).
  out=true; if(GO)console.log(PLATE+' SENDING'); const act0=actReq, sent0=sentReq;
  let pressed=false;
  if(await page.locator(NEXT).count()>0){
    try{ await page.locator(NEXT).first().click({force:true,timeout:4000,noWaitAfter:true}); pressed=true; }
    catch(e){ await sleep(500); if(await wentOut()){ pressed=true; log.push('NEXTUNSURE'); } } }
  if(!pressed) await page.evaluate(()=>{try{SubmitEntry();}catch(e){}});
  // A page that is none of those known to follow (Manager page, the form again, the duplicate warning) may still move on by itself: it is
  // believed only after 6 more seconds (the old script looked no earlier than 7 s after Next).
  const landed=async()=>{if(!await pollUntil(page,()=>document.readyState==='complete'&&(/adjclmref|dsp_clmreg/i.test(location.href)||/already an active claim|CONFIRM that this is NOT/i.test(document.body.innerText||'')),{timeout:6000,interval:100,settle:0}))hit(false,'page after Next');};
  await answer('Next'); await landed();
  // DUPLICATE-WARNING confirmation page ("already an active claim within 1 day"): REAL-click the
  // "Next (Enter Details) >>" anchor (MAClk) to proceed, keeping CHKCONFIRM=CONFIRM. (user 2026-08-10 VPP4068) Pressed ONCE.
  if(/act_clmreg|dsp_clmreg/.test(page.url())){
    const dup=await page.evaluate(()=>/already an active claim|CONFIRM that this is NOT/i.test(document.body.innerText||''));
    if(dup){log.push('DUPCONFIRM');
      const a0=actReq, w2=await navWatch(page);
      await page.locator('a:has-text("Next (Enter Details)")').first().click({force:true,timeout:5000,noWaitAfter:true}).catch(async()=>{ if(actReq===a0&&!w2.started) await page.evaluate(()=>{var a=[...document.querySelectorAll('a')].find(e=>/Next \(Enter Details\)/.test(e.innerText||''));if(a)a.click();}); });
      await answer('duplicate confirm'); w2.off(); await landed();
    }
  }
  w.off();
  let url=page.url(), cid='?', ext='';
  if(/adjclmref/.test(url)){
    // Manager / Adjuster lists are filled by the page's own script: wait until both hold names (and stay so), up to 20 s as reportpar.mjs does
    await poll(()=>['ddlbMGRNAME','ddlbADJNAME'].every(n=>{var s=document.querySelector('select[name='+n+']');return s&&[...s.options].filter(o=>o.value!=='').length>0;}),undefined,20000,'manager / adjuster lists',300);
    log.push('mgr='+await SVname('ddlbMGRNAME',(process.env.MGR||'VINCENT KANG'))); log.push('adj='+await SVname('ddlbADJNAME',(process.env.ADJ||'Terrence Chia')));
    const w3=await navWatch(page);
    await page.evaluate(()=>{try{SaveReport(2);}catch(e){}});   // once
    await answer('save'); w3.off();
    const readCid=()=>page.evaluate(()=>{var m=location.href.match(/caseid=(\d+)/i)||document.body.innerHTML.match(/caseid=(\d+)/i);return m?m[1]:'?';});
    cid=await readCid(); if(cid==='?'){await poll(()=>/caseid=\d+/i.test(location.href+document.body.innerHTML),undefined,2500,'case number',150); cid=await readCid();}
    // the case's second number, from the same links: a case whose Adjuster is not in Merimen's list never shows in the worklist (phase_a.py step 4)
    if(cid!=='?')ext=await page.evaluate((cid)=>((location.href+' '+document.body.innerHTML).match(new RegExp('caseid='+cid+'&(?:amp;)?extid=(\\d+)','i'))||[])[1]||'',cid).catch(()=>'');
  }
  if(/clmreg/.test(page.url())){await page.screenshot({path:process.env.HOME+'/mrm-bot/creg_'+PLATE+'.png',fullPage:true}).catch(()=>{});
  // An answer only when the page is a NEW document (the mark set before Next is gone). The same document still showing = Merimen has not
  // answered yet (or the page stopped the submit itself): MSG=[] and, for the website worker, the marks stay: a person looks.
  // go (Mac, review 2026-12-22): its phase_a.py sends a form again when MSG holds a message, and the form's own fixed hints read as one. So
  // MSG=[] there too once anything went out since Next (a navigation, an act_ request, a POST, a window): a case may exist. With nothing
  // sent the form is still here unsent, its hints stay the reason, and sending it again is safe.
  const same=await page.evaluate(()=>window.__mrm_form===1).catch(()=>true)&&(WK||GO&&(w.started||actReq>act0||sentReq>sent0||!!pop));
  const fresh=(await MSGS().catch(()=>[])).filter(t=>!before.includes(t)).slice(0,6);
  log.push('MSG='+JSON.stringify(same?[]:fresh)); if(same&&fresh.length) log.push('HINT='+JSON.stringify(fresh));} // HINT: what the page itself wrote, for the person who looks (never read as an answer)
  const res=PLATE+': '+log.join(' ')+' => '+((page.url().match(/fuseaction=([a-z_]+)/i)||[])[1])+' caseid='+cid+(ext?' extid='+ext:'')+(dialogs.length?' D='+JSON.stringify(dialogs.slice(0,3)):'');
  await page.close(); return res;
 }catch(e){
  if(pop&&!pop.isClosed())await pop.close().catch(()=>{});   // r8: the Lookup popup too
  await closeWindows(page);   // also a Lookup window Merimen has not answered yet
  const lo=!out&&await loggedOut(), why=lo?'LOGGEDOUT':e.message.replace(/\s+/g,' ').slice(0,out?50:120); await page.close().catch(()=>{});
  // out: a case may exist. Before Next nothing of the plate was sent, and the line says so
  return PLATE+(GO&&!out?': NOTSENT ':': ERR ')+why+(DO&&!GO&&!out?', Next not pressed':'');}
}
const b=await chromium.connectOverCDP(process.env.CDP||'http://127.0.0.1:9222');
const ctx=b.contexts()[0];
const res=await Promise.all(PLATES.map(async p=>{
  let r; try{r=await createOne(ctx,p);}catch(e){if(!GO)throw e;r=p+': NOTSENT '+e.message.replace(/\s+/g,' ').slice(0,120);}   // outside createOne's own try stands only the opening of the tab
  if(GO){tell[p]('ERR');console.log(r);}   // 'ERR' counts only when the plate has not told yet: a plate that ended early never holds the others
  return r;}));
if(!GO)res.forEach(r=>console.log(r));
await b.close();
