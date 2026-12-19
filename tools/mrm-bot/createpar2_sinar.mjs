import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'fs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const ALL=JSON.parse(readFileSync(process.argv[4],'utf8'));
const DO=process.argv[5]==='submit';
function fmtIC(s){s=(''+(s||'')).replace(/[^0-9]/g,'');return s.length==12?s.slice(0,6)+'-'+s.slice(6,8)+'-'+s.slice(8):(s||'-');}
async function createOne(ctx,PLATE){
 const D=ALL[PLATE]; const page=await ctx.newPage();
 let pop=null; page.on('popup',p=>{pop=p;});
 const dialogs=[]; page.on('dialog',async d=>{dialogs.push(d.message().slice(0,80));await d.accept().catch(()=>{});});
 const T=(n,v)=>page.evaluate(({n,v})=>{var e=document.querySelector('[name='+n+']');if(!e)return 0;e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 1;},{n,v});
 const SV=(n,rx)=>page.evaluate(({n,rx})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var o=[...s.options].find(x=>new RegExp(rx,'i').test(x.text.trim()));if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,rx});
// Manager / Adjuster by name (playbook 02: exact text, first match; the plain name, not the alternate spelling). 1 = set, 0 = no such name.
// A name typed on the website is plain text, never a pattern. The Mac (no MRM_WORKER) falls back to the old loose match.
 const SVname=(n,name)=>page.evaluate(({n,name,loose})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var norm=x=>(''+x).replace(/\s+/g,' ').trim().toLowerCase();var bare=x=>norm(x).replace(/^(\([^)]*\)\s*)+/,'');var os=[...s.options].filter(x=>x.value!=='');var o=os.find(x=>norm(x.text)===norm(name))||(norm(name)===bare(name)?os.find(x=>bare(x.text)===bare(name)):null);if(!o&&loose){try{o=os.find(x=>new RegExp(name,'i').test(x.text.trim()));}catch(e){}}if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,name,loose:process.env.MRM_WORKER!=='1'});
 // review r20: a list filled by AJAX (the model list after the make) may still be loading: wait up to 20 s for the option; 0 = not there
 const SVval=async(n,v)=>{for(let i=0;i<40;i++){const r=await page.evaluate(({n,v})=>{var s=document.querySelector('select[name='+n+']');if(!s)return -1;if(![...s.options].some(x=>x.value===String(v)))return 0;s.value=String(v);s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return s.value===String(v)?1:0;},{n,v});if(r===1)return 1;if(r===-1)return 0;await page.waitForTimeout(500);}return 0;};
 const SVhour=(n,hh)=>page.evaluate(({n,hh})=>{var s=document.querySelector('select[name='+n+']');if(!s){var t=document.querySelector('input[name='+n+']');if(!t)return 0;t.value=(hh.length>2?hh:hh+':00');t.dispatchEvent(new Event('change',{bubbles:true}));if(t.onblur)t.onblur();return 'txt';}var o=[...s.options].find(x=>new RegExp('^'+hh+':').test(x.text.trim()));if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,hh});
 const log=[];
 try{
  // REUSE="PLATE=cid:ext": fill an EXISTING case's create form instead of a new one (spare Lonpac case, playbook 02; user 2026-11-12)
  const RU=(process.env.REUSE||'').split(',').map(x=>x.split('=')).find(x=>x[0]===PLATE);
  const RUQ=RU?`&caseid=${RU[1].split(':')[0]}&extid=${RU[1].split(':')[1]}`:'';
  if(RU) log.push('reuse='+RU[1]);
  await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRclaim&fuseaction=dsp_clmreg${RUQ}&${SESS}`,{waitUntil:'domcontentloaded'});
  await page.waitForTimeout(3000);
  const insOk=await SVval('ddlbInsurer',D.insCOID); await page.waitForTimeout(2800);
  let brOk=0;{let b=0;for(let i=0;i<8&&!b;i++){b=await SV('ddlbINSCOID',D.branchMatch||'HQ|Head');if(!b)await page.waitForTimeout(1500);}log.push('branch='+b);brOk=b;} await page.waitForTimeout(1500); // review r20: the branch list loads after the insurer
  const ctOk=await SVval('ddlbCLAIMTYPE','TP'); await page.waitForTimeout(2800);
  if(D.insCOID==='64') await SV('ddlbVehClass_TMI','Private');
  await T('sleCURINSCOID',D.insCOID);
  await T('sleACCDATE',D.acc.date); log.push('time='+await SVhour('sleACCTIME',(await page.evaluate(()=>!!document.querySelector('input[name=sleACCTIME]')))?D.acc.time:D.acc.time.slice(0,2)));
  if(D.client.isCompany){await page.evaluate(()=>{var r=document.querySelector('input[name=sleCLMnmsel][value="1"]');if(r)r.click();var c=document.querySelector('input[name=sleCLMID1cel][value="1"]');if(c){c.checked=true;c.click();c.dispatchEvent(new Event('change',{bubbles:true}));}});await page.waitForTimeout(500);await T('sleCLMnm',D.client.name);await T('sleCLMID1',D.client.nric);}
  else{await page.evaluate(()=>{var r=document.querySelector('input[name=sleCLMnmsel][value="2"]');if(r)r.click();});await T('sleCLMnm',D.client.name);await T('sleCLMID1',fmtIC(D.client.nric));}
  await T('sleREGNO',PLATE); await T('sleCHANO',D.veh.chassis);
  // WORKSHOP via Lookup popup
  await page.locator('#MTRworkshopbtn').click({force:true,timeout:6000}).catch(()=>{});
  for(let i=0;i<20 && !pop;i++) await page.waitForTimeout(350);
  if(pop){
    await pop.waitForTimeout(1500);
    await pop.evaluate((kw)=>{var t=document.querySelector('input[name=MTRworkshopslcFilter],input[type=text]');t.value=kw;t.dispatchEvent(new Event('input',{bubbles:true}));t.dispatchEvent(new Event('change',{bubbles:true}));},D.workshopKeyword);
    await pop.evaluate(()=>{var b=[...document.querySelectorAll('input[type=button],button')].find(x=>/^\s*Search\s*$/i.test(x.value||x.innerText||''));if(b)b.click();});
    await pop.waitForTimeout(2500);
    // 2026-12-11 (WUH1984 "Workshop not found"): the result list can still be empty 2.5 s after Search (slow Lookup). Try the click once more
    // after a longer wait (owner rule: retry once), and on a miss log the rows the Lookup did show (names only) so a real name mismatch is visible.
    // The Lookup row reads "Motor Repairer - <name> - <town>" (playbook 04), so the match is looked for in the LEAF rows first (a row with no
    // table inside it: an outer table's text holds every row), then in links and cells; the click goes to the row's link, else the row.
    const pick=()=>pop.evaluate((mt)=>{var rx=new RegExp(mt.replace(/[-]/g,'.'),'i'),tx=e=>(e.innerText||'').replace(/\s+/g,' ').trim();var t=[...document.querySelectorAll('tr')].filter(r=>!r.querySelector('tr')).find(e=>rx.test(tx(e)))||[...document.querySelectorAll('a,td')].find(e=>rx.test(tx(e)));if(!t)return'no';var c=t.closest('a')||t.querySelector('a')||t;c.click();return'clicked';},D.workshopMatch);
    let sel=await pick();
    if(sel==='no'){
      await pop.evaluate(()=>{var b=[...document.querySelectorAll('input[type=button],button')].find(x=>/^\s*Search\s*$/i.test(x.value||x.innerText||''));if(b)b.click();}).catch(()=>{});
      await pop.waitForTimeout(5000);
      sel=await pick(); if(sel==='clicked') log.push('ws_retry=1');
    }
    if(sel==='no'){
      const rows=await pop.evaluate(()=>[...document.querySelectorAll('tr')].map(r=>(r.innerText||'').replace(/\s+/g,' ').trim()).filter(t=>t&&t.length<120).slice(0,12)).catch(()=>[]);
      log.push('ws_rows='+JSON.stringify(rows));
    }
    log.push('ws='+sel); await page.waitForTimeout(2500); if(sel!=='clicked'&&!pop.isClosed()) await pop.close().catch(()=>{}); pop=null;   // review r7: a Lookup with no match is not left open in the shared Chrome
  } else log.push('ws=NOPOPUP');
  log.push('rep='+await page.evaluate(()=>(document.querySelector('[name=ddlbREPCOID]')||{}).value));
  await T('slePOLNO',D.atfault.policy);
  if(D.atfault.isCoverNote){await page.evaluate(()=>{var c=document.querySelector('input[name=siISCOVERNOTE]');if(c&&!c.checked)c.click();});}
  await T('slePOLFROM',D.atfault.from); await T('slePOLTO',D.atfault.to); const npOk=await SVval('ddlbNEWPOL','1');
  var insId=D.atfault.ownerNric||D.atfault.driverNric, insName=D.atfault.ownerNric?D.atfault.ownerName:D.atfault.driverName;
  if(D.atfault.ownerIsCompany){await page.evaluate(()=>{var r=document.querySelector('input[name=sleInmsel][value="1"]');if(r)r.click();var c=document.querySelector('input[name=sleIID1cel][value="1"]');if(c){c.checked=true;c.click();c.dispatchEvent(new Event('change',{bubbles:true}));}});await page.waitForTimeout(400);await T('sleInm',insName);await T('sleIID1',insId);}else{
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
  await SV('ddlbDAMTYPE','Collision');
  var lp=/rear/i.test(D.acc.impact)?'REAR':/^front$|front(?!.*side)/i.test(D.acc.impact)?'ON':'SIDE';
  await T('mleLossDesc','COLLISION- HEAD TO '+lp+' (INSURED HIT TP)');
  const SVw=async(n,rx)=>{for(let i=0;i<20;i++){if(await SV(n,rx))return 1;await page.waitForTimeout(500);}return 0;}; // review r26: the lists can redraw late
  const ieOk=await SVw('sleINITIALEST_DD','10,000 - 12,500'); const pcOk=await SVw('ddlbPOLCOVER',D.polcover||'Comprehensive');
  await SV('ddlbMan','^'+D.veh.make+'$'); await page.waitForTimeout(2800);
  log.push('model='+await SVval('ddlbModel',D.veh.modelValue));
  // review r25: the model and cover pick re-draw that part of the form, so the claimant insurance is set again after them
  if(D.client.insCOID){await TPOWN();if(D.client.policy)await T('sleTPPOLNO',D.client.policy);await SVval('ddlb3INSCOID',D.client.insCOID);}
  log.push('set='+[insOk,brOk,ctOk,ieOk,pcOk].map(Number).join(''));
  await T('sleCURINSCOID',D.insCOID);
  const chk=await page.evaluate(()=>{function g(n){var e=document.querySelector('[name='+n+']');return e?e.value:'?';}return {repName:g('ddlbREPCOIDTEXT'),rep:g('ddlbREPCOID'),man:g('ddlbMan'),model:g('ddlbModel'),cur:g('sleCURINSCOID'),ins3:g('ddlb3INSCOID'),tppol:g('sleTPPOLNO'),ins3off:!!(document.querySelector('[name=ddlb3INSCOID]')||{}).disabled,tppoloff:!!(document.querySelector('[name=sleTPPOLNO]')||{}).disabled};});
  if(!DO){ await page.close(); return PLATE+' FILL v=next2 '+log.join(' ')+' '+JSON.stringify({...chk,tppol:undefined}); } // review r26: no policy number in the log // v=next2: this copy writes create_next_<PLATE> and reports only Merimen's ANSWER in MSG (phase_a.py asks for it)
  // review r17: the submit run looks the workshop up again; a Lookup that found nothing this time never presses Next with no repairer
  if(!/^\d+$/.test(String(chk.rep||'').trim())){await page.close();return PLATE+': ERR workshop not selected on the submit form, Next not pressed';}
  // review r20: the car model list loads after the make; a model that did not take is never submitted blank or wrong
  if(D.veh.modelValue&&String(chk.model)!==String(D.veh.modelValue)){await page.close();return PLATE+': ERR car model not set on the submit form (the model list did not load), Next not pressed';}
  // review r25 (playbook 02: the branch is locked after save, the initial estimate cannot change after notification): a field the
  // script could not set is never submitted with Merimen's default in it
  {const miss=[['insurer',insOk],['branch',brOk],['claim type',ctOk],['initial estimate',ieOk],['policy cover',pcOk],['new policy',npOk]].filter(x=>!x[1]).map(x=>x[0]);
   if(D.client.insCOID&&(String(chk.ins3)!==String(D.client.insCOID)||chk.ins3off))miss.push("claimant's insurer");
   if(D.client.insCOID&&D.client.policy&&(String(chk.tppol).trim()!==String(D.client.policy).trim()||chk.tppoloff))miss.push("claimant's policy");
   if(miss.length){await page.close();return PLATE+': ERR '+miss.join(', ')+' not set on the submit form, Next not pressed';}}
  // website worker: the form's own hints as they stand before Next, so MSG below holds only what Merimen ANSWERED (a page still
  // loading after Next shows the same hints and must not read as a rejection: phase_a.py retries only on a real message)
  const MSGS=()=>page.evaluate(()=>{var o=[];document.querySelectorAll('*').forEach(e=>{var t=(e.childNodes[0]&&e.childNodes[0].nodeValue||'').trim();if(t&&/should|required|must|invalid|specified|cannot|please|exist|duplicate/i.test(t)&&e.offsetParent!==null&&t.length<160)o.push(t);});return [...new Set(o)];});
  let before=[];
  if(process.env.MRM_WORKER==='1'){try{before=await MSGS();await page.evaluate(()=>{window.__mrm_form=1;});}catch(e){await page.close();return PLATE+': ERR form hints not read, Next not pressed';}}
  // website worker: from here a case may exist in Merimen. phase_a.py reads this file on a re-run and never submits twice blind.
  // The mark not written = Next is not pressed (a submit nobody could tell from a cut-off one).
  if(process.env.MRM_WORKER==='1'&&process.env.BATCH_DIR){try{writeFileSync(process.env.BATCH_DIR+'/create_next_'+PLATE,new Date().toISOString());}catch(e){await page.close();return PLATE+': ERR create_next mark not written, Next not pressed';}}
  let clicked=false;
  try{ await page.locator('input[value*="Next"],button:has-text("Next")').first().click({force:true,timeout:4000}); clicked=true; }catch(e){}
  if(!clicked) await page.evaluate(()=>{try{SubmitEntry();}catch(e){}});
  await page.waitForTimeout(4500);
  for(let i=0;i<6;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(1500);}
  await page.waitForTimeout(2500);
  // DUPLICATE-WARNING confirmation page ("already an active claim within 1 day"): REAL-click the
  // "Next (Enter Details) >>" anchor (MAClk) to proceed, keeping CHKCONFIRM=CONFIRM. (user 2026-08-10 VPP4068)
  if(/act_clmreg|dsp_clmreg/.test(page.url())){
    const dup=await page.evaluate(()=>/already an active claim|CONFIRM that this is NOT/i.test(document.body.innerText||''));
    if(dup){log.push('DUPCONFIRM');
      await page.locator('a:has-text("Next (Enter Details)")').first().click({force:true,timeout:5000}).catch(async()=>{await page.evaluate(()=>{var a=[...document.querySelectorAll('a')].find(e=>/Next \(Enter Details\)/.test(e.innerText||''));if(a)a.click();});});
      await page.waitForTimeout(4000);
      for(let i=0;i<8;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(1500);}
      await page.waitForTimeout(2500);
    }
  }
  let url=page.url(), cid='?';
  if(/adjclmref/.test(url)){
    await page.waitForTimeout(1200);
    log.push('mgr='+await SVname('ddlbMGRNAME',(process.env.MGR||'VINCENT KANG'))); log.push('adj='+await SVname('ddlbADJNAME',(process.env.ADJ||'Terrence Chia')));
    await page.evaluate(()=>{try{SaveReport(2);}catch(e){}});
    await page.waitForTimeout(4000);
    for(let i=0;i<4;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(1500);}
    cid=await page.evaluate(()=>{var m=location.href.match(/caseid=(\d+)/i)||document.body.innerHTML.match(/caseid=(\d+)/i);return m?m[1]:'?';});
  }
  if(/clmreg/.test(page.url())){await page.screenshot({path:process.env.HOME+'/mrm-bot/creg_'+PLATE+'.png',fullPage:true}).catch(()=>{});// website worker: an answer only when the page is a NEW document (the mark set before Next is gone). The same document still
  // showing = Merimen has not answered yet (or the page stopped the submit itself): MSG=[] and the marks stay, a person looks.
  const same=process.env.MRM_WORKER==='1'&&await page.evaluate(()=>window.__mrm_form===1).catch(()=>true);
  const fresh=(await MSGS().catch(()=>[])).filter(t=>!before.includes(t)).slice(0,6);
  log.push('MSG='+JSON.stringify(same?[]:fresh)); if(same&&fresh.length) log.push('HINT='+JSON.stringify(fresh));} // HINT: what the page itself wrote, for the person who looks (never read as an answer)
  const res=PLATE+': '+log.join(' ')+' => '+((page.url().match(/fuseaction=([a-z_]+)/i)||[])[1])+' caseid='+cid+(dialogs.length?' D='+JSON.stringify(dialogs.slice(0,3)):'');
  await page.close(); return res;
 }catch(e){if(pop&&!pop.isClosed())await pop.close().catch(()=>{});await page.close().catch(()=>{});return PLATE+': ERR '+e.message.slice(0,50);}   // r8: the Lookup popup too
}
const b=await chromium.connectOverCDP(process.env.CDP||'http://127.0.0.1:9222');
const ctx=b.contexts()[0];
const res=await Promise.all(PLATES.map(p=>createOne(ctx,p)));
res.forEach(r=>console.log(r));
await b.close();
