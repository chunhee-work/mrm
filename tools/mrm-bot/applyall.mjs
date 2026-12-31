// Step 2 + estimate details for ONE case in ONE tab (2026-12-06, replaces the chain tickall -> selstate -> gonext -> addparts ->
// estfill -> setqty -> setcmt -> fillempty -> delrow -> rows/cmtread/emptycond/adjtotal: 9+ tabs and 7 saves became 1 tab, 3 saves;
// Mac 2026-12-22: 1 selection save + 2 details saves, and it repairs itself once, see part 3).
// usage: node applyall.mjs <cid> <extid> session_base.txt <s2/applyall_<P>.json> <PLATE>
//   the JSON: {CP,N,R,CM, manual:[[group,desc,price,qty,cmt]], qty:{name:n}, cmt:{name:text}, delete:[row names]}
// Waits end on a condition (page loaded, button gone), not on fixed sleeps. The last line is `RESULT {json}`:
//   {ok, why:[...], sel:{CP,CL,CLR,CM,btns}, notTicked, notOnPage, keptOther, labourNotTicked, rows:[7 fields as rows.mjs], cmt:[[name,comment]],
//    empty:[...], noRow:[plan keys with no row], priceOff:[...], notDeleted:[...], total}
// ok=false or no RESULT line -> apply_plan.py runs the old chain for that case (every step of it skips what is already there).
// Website repo (chunhee-work/mrm, 2026-12-06): used only with APPLYALL=1 (apply_plan.py). STAGE=sel does steps 1-2 only (tick +
// read-back + Next), STAGE=det steps 3-5 only (details, read-back, total): apply_plan.py prices the manual rows by code
// (manual_prices.py, playbook 08) between the two, from the rows Next built. STAGE=all (default) = one run. T.codePrices=true:
// the manual prices are already the code's, so the copy row is NOT re-priced from its catalogue row here.
// The read-back rows are rows.mjs rows (7 fields: name45, qty, price, condition, full name, kind, comment), read with rows.mjs's own code.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
import { PRESS_AS } from './waitready.mjs';   // PR 251: Apply & Submit pressed once (marked), never again after 6 s
const [,,CID,EXT,SESSF,PF,PLATE]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const T=JSON.parse(readFileSync(PF,'utf8'));
const src=readFileSync(new URL('./estfill.mjs',import.meta.url),'utf8');
const fn=name=>{const s=src.indexOf('function '+name+'(');let i=s,dep=0;for(;i<src.length;i++){if(src[i]==='{')dep++;if(src[i]==='}'){dep--;if(dep===0)break;}}return src.slice(s,i+1);};
const COND=fn('cond'),MISC=fn('misc').replace('__LIFT__',String(process.env.LIFT==='1'?200:(+process.env.LIFT||0)));
// APPLYALL_FORCE_FAIL=1: the gate run's fallback check (design Rollout): a not-ok RESULT before any page opens
if(process.env.APPLYALL_FORCE_FAIL==='1'){console.log('RESULT '+JSON.stringify({ok:false,why:['APPLYALL_FORCE_FAIL=1']}));process.exit(0);}
const STAGE=process.env.STAGE||'all';const DO_SEL=STAGE!=='det',DO_DET=STAGE!=='sel';
// rows.mjs's page function, so the read-back gives exactly what rows.mjs gives (finish.py / hinge_cmt / manual_prices read fields 4-6)
const rsrc=readFileSync(new URL('./rows.mjs',import.meta.url),'utf8');const ra=rsrc.indexOf('page.evaluate(')+'page.evaluate('.length;const ROWS_FN=rsrc.slice(ra,rsrc.indexOf(')));',ra));
if(!ROWS_FN.startsWith('()=>')){console.log('RESULT '+JSON.stringify({ok:false,why:['rows.mjs page function not found']}));process.exit(0);}
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
let navs=0;page.on('framenavigated',f=>{if(f===page.mainFrame())navs++;});
const BASE='https://www.merimen.com.my/claims/index.cfm?';
const SEL=`${BASE}fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`;
const DET=`${BASE}fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
const HDR=`${BASE}fusebox=MTRroot&fuseaction=dsp_clmheader&caseid=${CID}&${SESS}`;
let selSaved=false,nextOk=false;const why=[];const t0=Date.now();const lap=s=>console.log(PLATE,s,((Date.now()-t0)/1000).toFixed(1)+'s');
const SLOW=process.env.SLOW==='1';   // SLOW=1: the old fixed waits everywhere
const open=async(url,sel)=>{await page.goto(url,{waitUntil:'domcontentloaded'});if(SLOW){await page.waitForTimeout(5000);return;}
  // a page that is fully loaded and still has no `sel` 4 s later will not get it; one that is still loading (Merimen slow) is waited for
  await page.waitForFunction(s=>{const n=performance.getEntriesByType('navigation')[0];return !!document.querySelector(s)||(document.readyState==='complete'&&n&&n.loadEventEnd>0&&performance.now()-n.loadEventEnd>4000);},sel,{timeout:30000}).catch(()=>{});
  await page.waitForLoadState('load',{timeout:10000}).catch(()=>{});await page.waitForTimeout(400);};
// after a Save / Next click: click Thatcham "Apply & Submit" and OK boxes as they show; done when the page that came back has been
// quiet for `quiet` ms. No navigation at all -> the old fixed time `nonav`.
// `land` = a selector of the page Merimen comes back to: when a NEW document (not the one the click was on) is complete and has it, `lq` ms of quiet are enough.
let onNew=false;const mark=()=>{onNew=false;return page.evaluate(()=>{window.__old=1;}).catch(()=>{});};
const settle=async(n0,{quiet=2500,nonav=7000,max=40000,land='',lq=600}={})=>{let seenNav=navs;if(SLOW){quiet=6000;nonav=11000;}
  const s0=Date.now();let last=Date.now(),lastApply=0,applied=0;
  while(Date.now()-s0<max){await page.waitForTimeout(350);let s;
    try{s=(applied<3&&await page.evaluate(PRESS_AS,applied+1))?'apply':await page.evaluate((land)=>{const vis=e=>e.offsetParent!==null;
      const ok=[...document.querySelectorAll('input,button')].find(e=>/^(OK|Ok)$/.test((e.value||e.innerText||'').trim())&&vis(e));if(ok){ok.click();return 'ok';}
      return document.readyState==='complete'&&land&&!window.__old&&!document.querySelector('[data-mrm-pressed]')&&document.querySelector(land)?'landed':document.readyState;},land);}catch(e){s='nav';}
    if(navs!==seenNav){seenNav=navs;last=Date.now();}onNew=s==='landed';if(onNew)s='complete';
    if(s==='apply'){lastApply=Date.now();applied++;}
    if(s!=='complete'){last=Date.now();continue;}
    if(Date.now()-lastApply<6000&&lastApply&&!onNew)continue;
    const idle=Date.now()-last;
    if(navs>n0?idle>=(onNew?Math.min(lq,quiet):quiet):(Date.now()-s0>=nonav&&idle>=quiet))break;}
  return applied;};
// PR 251: an Apply & Submit still showing after the settle = the Thatcham submit did not go through
const asShowing=()=>page.evaluate(()=>!![...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null)).catch(()=>false);
// 2026-12-06 (first live run, WYP5152): eval('const lab=…') keeps the const inside the eval -> "lab is not defined". LAB is now an
// expression and the caller binds it.
const LAB=`(c=>{let t='';let n=c.nextSibling;while(n&&!(n.tagName==='INPUT'||n.tagName==='BR')){t+=n.textContent||'';n=n.nextSibling;}if(!t.trim()){const s=c.closest('span,td');t=s?s.textContent:'';}return t.replace(/\\s+/g,' ').trim();})`;
const tick=(X=T)=>page.evaluate(({T,LAB})=>{const lab=eval(LAB);let p=0,n=0,r=0,m=0,seen={};
  document.querySelectorAll('input[type=checkbox][name=CP]').forEach(c=>{if(T.CP.includes(c.value)&&!seen[c.value]){seen[c.value]=1;if(!c.checked){c.click();p++;}}});
  document.querySelectorAll('input[type=checkbox][name=CL]').forEach(c=>{if(T.N.includes(lab(c))&&!c.checked){c.click();n++;}});
  document.querySelectorAll('input[type=checkbox][name=CLR]').forEach(c=>{if(T.R.includes(lab(c))&&!c.checked){c.click();r++;}});
  document.querySelectorAll('input[type=checkbox][name=CM]').forEach(c=>{if((T.CM||[]).includes(lab(c))&&!c.checked){c.click();m++;}});return p+'|'+n+'|'+r+'|'+m;},{T:X,LAB});
// what is ticked now + which planned items are on the page but not ticked
const state=()=>page.evaluate(({T,LAB})=>{const lab=eval(LAB);const o={};const all={};
  for(const nm of ['CP','CL','CLR','CM']){const cs=[...document.querySelectorAll('input[type=checkbox][name='+nm+']')];o[nm]=[...new Set(cs.filter(c=>c.checked).map(lab))];all[nm]=cs;}
  o.btns=[...document.querySelectorAll('td[onclick]')].map(e=>e.textContent.trim()).filter(t=>/Next|Save/.test(t));
  const miss=[];const cv=new Set(all.CP.filter(c=>c.checked).map(c=>c.value));const pv=new Set(all.CP.map(c=>c.value));
  for(const v of T.CP)if(pv.has(v)&&!cv.has(v))miss.push('CP '+v);
  for(const [k,nm] of [['N','CL'],['R','CLR'],['CM','CM']]){const on=new Set(o[nm]);const pg=new Set(all[nm].map(lab));for(const l of (T[k]||[]))if(pg.has(l)&&!on.has(l))miss.push(k+' '+l);}
  const gone=[];for(const v of T.CP)if(!pv.has(v))gone.push('CP '+v);
  for(const [k,nm] of [['N','CL'],['R','CLR'],['CM','CM']]){const pg=new Set(all[nm].map(lab));for(const l of (T[k]||[]))if(!pg.has(l))gone.push(k+' '+l);}
  return {sel:o,miss,gone,n:all.CP.length||(T.CP.length?0:all.CL.length)};},{T,LAB});
const clk=rx=>page.evaluate((rx)=>{const t=[...document.querySelectorAll('td[onclick]')].filter(e=>/MClk/.test(e.getAttribute('onclick'))).find(e=>new RegExp(rx).test((e.value||e.textContent||'').trim()));if(t){t.click();return 1}return 0},rx);
// one key for a manual row's name, on the page and in the plan: a double or trailing space in the plan looked like a lost row (it was added again)
const mkey=(s)=>String(s).replace(/\s+/g,' ').trim().toLowerCase();
const saveDetails=async()=>{const n0=navs;await mark();await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});
  await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});await settle(n0,{quiet:1500,nonav:6500,land:'[name=PROWCNT]'});};
let R={ok:false,why,sel:{},notTicked:[],rows:[],cmt:[],empty:[],noRow:[],priceOff:[],notDeleted:[],total:null};
try{
// 2026-12-31 (b23 VLE8399 Alphard): a car without a parts catalogue has no part checkboxes at all, only labour and misc (state().n counts the labour boxes then). When the plan has no
// catalogue part either, that is the right page: tick the labour, every part is a manual row (it went to the old chain, ~2.5 min, before).
const BOX=T.CP.length?'input[type=checkbox][name=CP]':'input[type=checkbox][name=CP],input[type=checkbox][name=CL]';
if(DO_SEL){
// ---------- 1 Select Parts: tick parts + labour + misc, Save, Thatcham ----------
// 2027-01-01 (WYP5152): the page came once without any box although the login was fine -> the slow old chain. It is opened once more first.
await open(SEL,BOX);
let st=await state();
if(!st.n){console.log('Select Parts without its boxes ('+await page.evaluate(()=>document.readyState+', '+document.title.slice(0,40)+', '+document.body.innerText.length+' letters').catch(()=>'no page')+') -> opened once more');await open(SEL,BOX);st=await state();}
if(!st.n){why.push('no CP checkboxes on dsp_selection (logged out / wrong case?)');throw new Error('nosel');}
R.before=(st.sel.CP||[]).slice();   // ticked before this run (a re-run after the owner added parts by hand): finish.py never deletes these as Thatcham's own adds
console.log('ticked',await tick());
// a click on a labour label can take the part of the same name off again (Door Mirror LH/RH: WSD6576, TBR2682): tick it again now, not with a second save (5 s)
{const off=(await state()).miss.filter(m=>m.startsWith('CP ')).map(m=>m.slice(3));if(off.length){await tick({CP:off,N:[],R:[],CM:[]});console.log('ticked again before the save:',off.join(' '));}}
await mark();// Thatcham's box is on the page 0.4 s after it is loaded (measured 2027-01-01): 1.2 s of quiet instead of 3
let n0=navs;selSaved=true;   // set before the click: an error during it may follow a Save that landed
const sv=await clk('^Save$');console.log('save',sv);if(!sv){selSaved=false;why.push('no Save button on Select Parts');throw new Error('nosave');}
// from here until Next is confirmed, any failure is a stop (no fallback Saves, PR 251)
const ta=await settle(n0,{quiet:3000,nonav:5500,land:BOX,lq:1200});console.log('thatcham',ta);if(await asShowing()){why.push('Thatcham Apply & Submit still showing after Save ('+ta+' presses)');throw new Error('selfail');}   // PR 251: no more Saves
if(process.env.APPLYALL_FORCE_FAIL==='sel'){why.push('APPLYALL_FORCE_FAIL=sel (after the Select Parts Save, for the gate run)');throw new Error('selfail');}
if(!onNew||SLOW)await open(SEL,BOX);st=await state();
// review round 16: the lost-Save rule on the first read-back, before the re-tick (a re-tick that lands would hide a lost Save)
{const on=(k,a)=>(a||[]).filter(v=>!st.gone.includes(k+' '+v)).length;
 if(st.n&&!['CP','CL','CLR','CM'].some(k=>(st.sel[k]||[]).length)&&(on('CP',T.CP)+on('N',T.N)+on('R',T.R)+on('CM',T.CM))){why.push('nothing ticked after Save, before any re-tick (Save did not land)');throw new Error('selfail');}}
if(st.n&&st.miss.some(m=>/^(CP|CM) /.test(m))){   // review round 17: no re-tick Save on a page with no part box   // only parts / misc are ticked again (labour Merimen takes off comes off again)
    // 2026-12-05 b14 review (Door Mirror planned, never ticked): read back, tick what is missing, save again with the old slow waits
  console.log('not ticked after save 1:',JSON.stringify(st.miss));
  // the retry ticks only the missing parts / misc: a second click on labour could swap the N/R column Merimen kept
  const mv=k=>st.miss.filter(m=>m.startsWith(k+' ')).map(m=>m.slice(k.length+1));await tick({CP:mv('CP'),N:[],R:[],CM:mv('CM')});
  // Mac 2026-12-22: saved again only when a missing part / misc could be ticked now (a Save with nothing new cost 17 s)
  const s2=await state();if(st.miss.some(m=>/^(CP|CM) /.test(m)&&!s2.miss.includes(m))){n0=navs;await mark();if(!await clk('^Save$'))why.push('no Save button for the re-tick');await settle(n0,{quiet:6000,nonav:11000,land:BOX,lq:1200});if(await asShowing())why.push('Thatcham Apply & Submit still showing after the second Save');}
  if(!onNew||SLOW)await open(SEL,BOX);st=await state();}
if(!st.n){why.push('Select Parts did not load after the Save (logged out?)');st.gone=[];st.miss=[];}   // a blank page is not "everything gone"
R.sel=st.sel;R.notTicked=st.miss;R.notOnPage=st.gone;
// PR 251 lost-Save rule: planned boxes on the page but nothing at all ticked now = that Save did not land
// review round 10: the old chain's rule: count only the part boxes that are on the page (a plan whose parts are all missing from
// Select Parts, with nothing else, is no lost Save: those parts become manual rows)
{const on=(k,a)=>(a||[]).filter(v=>!st.gone.includes(k+' '+v)).length;
 if(st.n&&!['CP','CL','CLR','CM'].some(k=>(st.sel[k]||[]).length)&&(on('CP',T.CP)+on('N',T.N)+on('R',T.R)+on('CM',T.CM)))why.push('nothing ticked after Save (Save did not land)');}
// 2026-12-06 (WYP5152 test): planned 'R Bodyside Section Front RH' never sticks while 'N Bodyside Section Front RH' is ticked (one of the two per label).
// Ticking only adds (playbook 07), so the tick already there stays: report it, do not fall back to the old chain for it.
{const other={N:'CLR',R:'CL'};const kept=st.miss.filter(m=>{const [k,...l]=m.split(' ');return other[k]&&(st.sel[other[k]]||[]).includes(l.join(' '));});
 if(kept.length)console.log('kept the other column already ticked:',JSON.stringify(kept));const rest=st.miss.filter(m=>!kept.includes(m));
// a labour tick Merimen takes off again (LSel: N Front Pillar Outer RH while N Bodyside Section Front RH, which covers it, is ticked) cannot
 // be done better by the old chain (same click) -> reported as LABOUR NOT TICKED, no fallback.
 const lab2=rest.filter(m=>!/^(CP|CM) /.test(m));if(lab2.length)console.log('LABOUR NOT TICKED (Merimen took it off, check):',JSON.stringify(lab2));
 // owner 2026-12-06 ("all automated"): a part still off is no stop: apply_plan.py adds it as a manual row before the det stage;
 // a misc still off is left out (playbook 08: only misc lines Merimen lists) and printed, never a stop
 const cp2=rest.filter(m=>/^CP /.test(m));if(cp2.length){console.log('not kept after 2 Saves (manual rows):',JSON.stringify(cp2));R.cpStill=cp2;}
 const cm2=rest.filter(m=>/^CM /.test(m));if(cm2.length)console.log('MISC NOT TICKED (Merimen does not keep / list it, left out):',JSON.stringify(cm2));
 R.keptOther=kept;R.labourNotTicked=lab2;R.miscNotTicked=cm2;}
if(st.gone.length)console.log('planned but not on the page:',JSON.stringify(st.gone));
// a planned part not on the page: no stop (Try again cannot add it); apply_plan.py adds it as a manual row too (a misc: a printed line)
// owner 2026-12-06: the N labour Thatcham ticked for a door / windscreen no photo asks for (T.unNames, from side_guard.thatcham_labour)
// is unticked here, one more Save, before Next (the old chain: tick_readback's untick tickall run)
{const un=new Set((T.unNames||[]).map(x=>x.toLowerCase()));const nn=new Set(T.N||[]);
 const bad=(st.sel.CL||[]).filter(l=>!nn.has(l)&&un.has(l.replace(/\s*\[.*$/,'').trim().toLowerCase()));
 if(bad.length&&!why.length){
  const u=await page.evaluate(({bad,LAB})=>{const lab=eval(LAB);let u=0;document.querySelectorAll('input[type=checkbox][name=CL]').forEach(c=>{if(c.checked&&bad.includes(lab(c))){c.click();u++;}});return u;},{bad,LAB});
  n0=navs;if(!await clk('^Save$'))why.push('no Save button for the untick');   // review round 20: as the re-tick
  await settle(n0,{quiet:6000,nonav:11000});if(await asShowing())why.push('Thatcham Apply & Submit still showing after the untick Save');
  await open(SEL,BOX);st=await state();
  if(!st.n)why.push('Select Parts did not load after the untick Save (logged out?)');   // a blank page is not "unticked"
  else if(!['CP','CL','CLR','CM'].some(k=>(st.sel[k]||[]).length))why.push('nothing ticked after the untick Save (Save did not land)');
  const left=st.n?bad.filter(l=>(st.sel.CL||[]).includes(l)):bad;if(st.n)R.sel=st.sel;
  // round 20: an unread page reports no untick result (the why stops it); an empty UNTICKED list is not printed
  const rd=st.n&&!why.length;   // round 22: a page that did not load or a lost Save reports no untick result (the why stops it)
  const off=bad.filter(l=>!left.includes(l));
  if(rd&&off.length)console.log('THATCHAM LABOUR UNTICKED:',JSON.stringify(off),'('+u+' clicks)');
  if(rd&&left.length)console.log('THATCHAM LABOUR STILL TICKED (Merimen kept it):',JSON.stringify(left));
  R.untick=rd?bad:[];R.untickLeft=rd?left:[];
  // review round 15: a planned part the untick Save dropped becomes a manual row too (apply_plan reads cpStill), never a silent drop
  if(st.n){const add=(st.miss||[]).filter(m=>/^CP /.test(m)&&!(R.cpStill||[]).includes(m));if(add.length){R.cpStill=(R.cpStill||[]).concat(add);console.log('not ticked after the untick Save:',JSON.stringify(add));}}}}
lap('selection saved');
// PR 251 rule: Select Parts not confirmed -> no Next and no details writes (the old chain's STOP lines then stay true)
if(why.length)throw new Error('selfail');
// ---------- 2 Next (builds the detail rows) ----------
await mark();n0=navs;const nx=await clk('^Next');if(!nx)why.push('no Next button');
await settle(n0,{quiet:2000,nonav:9000,land:'[name=PROWCNT]'});
const at=(page.url().match(/fuseaction=([a-z_]+)/)||[])[1];console.log('at',at);
if(nx&&at!=='dsp_details')why.push('Next did not reach the estimate details (at '+at+')');else if(nx)nextOk=true;
if(await asShowing())why.push('Thatcham Apply & Submit still showing after Next');
if(why.length)throw new Error('selfail');
}
if(DO_SEL&&!DO_DET){R.ok=!why.length;lap('done (sel)');}
if(DO_DET){
// ---------- 3 details ----------
// 2026-12-22 (b19 QCL288: new manual rows lost condition and comment, the case went to the old chain). Save 1 = new manual rows + paint popup;
// save 2 = conditions, comments, qty, prices, misc, set on rows the server already knows. Then the same rules read everything back; what did not
// stick is set once more in ONE repair save. Only what is still wrong after that goes to `why`.
// after a save Merimen shows the page again as the server has it now: no need to open it a second time (3 s each, five times a case)
const ready=async()=>{if(SLOW)return;const rd=()=>page.evaluate(()=>{const n=+(document.querySelector('[name=PROWCNT]')||{}).value||0;const v=[];let late=0;
    for(let i=1;i<=n;i++){const p=document.querySelector('[name=PPT'+i+']');if(!p)continue;v.push(p.value);if(!p.value&&[...p.closest('tr').querySelectorAll('td')].some(c=>/^\d[\d,]*\.\d\d\s*F$/.test(c.innerText.trim())))late++;}
    return {v:v.join('|'),ok:!late&&(!v.length||v.some(Boolean))};}).catch(()=>null);
  let a=await rd();for(let k=0;k<10;k++){await page.waitForTimeout(500);const z=await rd();if(a&&z&&z.ok&&z.v===a.v)return;a=z;}console.log('details: prices still filling after 5 s');};
const openDet=async(fresh)=>{if(!(fresh===false&&onNew&&!SLOW))await open(DET,'[name=PROWCNT]');onNew=false;await ready();};
const readRows=()=>page.evaluate(()=>{const n=+(document.querySelector('[name=PROWCNT]')||{}).value||0;const o=[],x=[];   // row format of rows.mjs
  const parseArgs=s=>{const o=[];let i=0;while(i<s.length){while(s[i]===','||s[i]===' ')i++;if(s[i]==='"'){let j=i+1,v='';while(j<s.length&&s[j]!=='"'){if(s[j]==='\\'){v+=s[j+1];j+=2;continue}v+=s[j++];}o.push(v);i=j+1;}else{let j=i;while(j<s.length&&s[j]!==',')j++;o.push(s.slice(i,j).trim());i=j;}}return o;};
  const tx=document.createElement('textarea');const dec=t=>{tx.innerHTML=t;return tx.value.replace(/\s+/g,' ').trim();};
  const pg={};for(const sc of document.querySelectorAll('script'))for(const m of (sc.textContent||'').matchAll(/\bPG\(((?:"(?:[^"\\]|\\.)*"|[^;"])*)\);/g)){const a=parseArgs(m[1]);if(a.length<14)continue;(pg[dec(a[4])]=pg[dec(a[4])]||[]).push(!String(a[7]||'').trim());}
  const seenK={};for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');if(!pt)continue;const tr=pt.closest('tr');
    const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);const full=(e?(e.tagName==='INPUT'?e.value:e.textContent):tr.cells[1].textContent).replace(/\s+/g,' ').trim();
    const d0=(e?(e.tagName==='INPUT'?e.value:((e.childNodes[0]||{}).textContent||'')):full).replace(/\s+/g,' ').trim();const sk=(seenK[d0]=(seenK[d0]||0)+1)-1;
    const kind=(e&&e.tagName==='INPUT')||((pg[d0]||[])[sk])?'manual':(Object.keys(pg).length?'catalogue':null);
    const td=(e&&e.closest('td'))||tr.cells[1];const cm=(td&&td.querySelector('input.clsCmmt'))||tr.querySelector('input.clsCmmt');
    o.push([full.slice(0,45),(document.querySelector('[name=PBT'+i+']')||{}).value,pt.value,(document.querySelector('[name=PDC'+i+']')||{}).value,full,kind,cm?cm.value:'']);
    x.push({key:d0,man:(e&&e.tagName==='INPUT')||!!document.querySelector('[name=PPN'+i+']'),list:[...tr.querySelectorAll('td')].map(c=>c.innerText.trim()).find(t=>/^\d[\d,]*\.\d\d\s*F$/.test(t))||'',cmt:cm?cm.value:''});}
  return {rows:o,x,cmt:[...document.querySelectorAll('input.clsCmmt')].map(c=>{const td=c.closest('td');return [(((td&&td.childNodes[0])||{}).textContent||'').trim(),c.value];}),paint:((window.gPWM||{})[0]||{}).manCustom||''};});
const paintPopup=async()=>{const pre=await page.evaluate(()=>({f:typeof PWEdit==='function',c:((window.gPWM||{})[0]||{}).manCustom||''}));
  if(!pre.f)return 'noPWEdit';if(pre.c==='anything')return 'already';
  await page.evaluate(()=>PWEdit(0,0));await page.waitForSelector('#slePNTMAN',{state:'attached',timeout:8000}).catch(()=>{});await page.waitForTimeout(300);
  const s=await page.evaluate(()=>{const m=document.getElementById('slePNTMAN');if(!m)return 'noPopup';m.value='-1';m.dispatchEvent(new Event('change',{bubbles:true}));
    const c=document.getElementById('sleMANCUSTOM');c.style.display='';c.value='anything';c.dispatchEvent(new Event('change',{bubbles:true}));c.dispatchEvent(new Event('blur',{bubbles:true}));
    const k=document.getElementById('slePNTCONSUM');if(k&&k.checked)k.click();
    const sb=[...document.querySelectorAll('input[type=button]')].find(e=>e.value==='Submit'&&/PWSubmitConfirm/.test(e.getAttribute('onclick')||''));if(!sb)return 'noSubmit';sb.click();return 'submitted';});
  if(s!=='submitted')return s;
  // Submit -> confirm box -> retrieval -> "Retrieval completed!" box. 2026-12-22: go on as soon as the row reads "anything", nothing is left to press and
  // that has held for 1 s (was 3.5 s every time). When the row never says so, the old limit (3.5 s, the last 1.5 s of them quiet) ends the wait.
  // A page without that row (TBD5045) gets 6 s, the time estfill.mjs gives it.
  {const t0=Date.now();let n=navs,last=t0,since=0;const row=await page.evaluate(()=>!!document.getElementById('pwm_man0')).catch(()=>true);
   while(Date.now()-t0<40000){await page.waitForTimeout(200);
     const st=await page.evaluate(()=>{const ok=[...document.querySelectorAll('input,button')].find(e=>/^(OK|Ok)$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(ok){ok.click();return 'ok';}
       return document.readyState!=='complete'?'load':/anything/.test((document.getElementById('pwm_man0')||{}).innerText||'')?'set':'idle';}).catch(()=>'load');
     if(navs!==n||st==='ok'||st==='load'){n=navs;last=Date.now();since=0;continue;}
     if(st==='set'){since=since||Date.now();if(Date.now()-since>=(SLOW?3000:1000))break;continue;}
     since=0;if(Date.now()-t0>=(SLOW||!row?6000:3500)&&Date.now()-last>=1500){console.log('paint: the row does not read "anything" after',((Date.now()-t0)/1000).toFixed(1)+' s');break;}}}
  const man=await page.evaluate(()=>(document.getElementById('pwm_man0')||{}).innerText||'?');
  return 'man='+man;};
await openDet(false);const d0=await readRows();
// manual rows (skip the ones already there; two planned copies of one name = two rows)
// 2026-12-06 (WYP5152 test): a SAVED manual row is plain text (td PTDS<i>) + a part-number input PPN<i>, no PDS<i> input ->
// it was not seen and a second run added the row again. Manual row = PDS<i> input (not saved yet) or PPN<i> (saved): readRows' `man`.
// playbook 07 "Same catalogue item needed twice": the manual copy takes the catalogue row's price
// (2026-12-06 WYP5152 test: the planner priced the Door Striker copy 8.80, the catalogue row is 384.20); not with T.codePrices
const grp=(a,b)=>(parseInt(a[0])||0)-(parseInt(b[0])||0);const MP={},todo=[];
{const cat={},ex={},pl={};d0.x.forEach((r,i)=>{const pr=d0.rows[i][2];if(r.man){const k=mkey(r.key);(ex[k]=ex[k]||[]).push({cmt:r.cmt,price:pr});}
   else{const k=r.key.replace(/\s*\[.*$/,'').toLowerCase(),v=(r.list||pr||'').replace(/[^\d.]/g,'');if(parseFloat(v)>0)(cat[k]=cat[k]||[]).push([v,(String(d0.rows[i][4]).match(/\[([^\]]*)\]/)||[])[1]||'']);}});
 // two catalogue rows of one name with different places in the bracket ([RH Lower,LH Upper] / [LH Lower,RH Upper]): the copy takes the price of ITS place
 const place=t=>String(t).toUpperCase().replace(/\b([LR]H)([FR])\b/g,'$1 $2').split(/[,&\/]/).map(x=>[/\bLH\b/.test(x)?'LH':'',/\bRH\b/.test(x)?'RH':'',/\bUPPER\b/.test(x)?'U':/\bLOWER\b/.test(x)?'L':'',/\b(FRONT|FRT|F)\b/.test(x)?'F':/\b(REAR|RR|R)\b/.test(x)?'R':''].filter(Boolean));
 const priceOf=(k,cmt)=>{const l=cat[k];if(!l)return null;const w=place(cmt||'')[0];return ((w.length>1&&l.find(([,b])=>place(b).some(x=>w.every(y=>x.includes(y)))))||l[0])[0];};
 for(const m of (T.manual||[]).slice().sort(grp)){const k=mkey(m[1]);(pl[k]=pl[k]||[]).push(m);}
 for(const k in pl){const e=(ex[k]||[]).slice(),slot=pl[k].map(m=>{const j=e.findIndex(y=>m[4]&&y.cmt===String(m[4]));return j<0?null:e.splice(j,1)[0];});
  MP[k]=pl[k].map((m,j)=>{const s=slot[j]||e.shift();if(s)return s.price;const cp=T.codePrices?undefined:priceOf(k,m[4])||undefined,p=cp||m[2];if(cp&&parseFloat(cp)!==parseFloat(m[2]))console.log('manual copy price',m[1],m[2],'->',cp);todo.push([m[0],m[1],p,m[3],m[4]]);return String(p==null?'':p);});}
 if(!todo.length)for(const k in MP)delete MP[k];}
todo.sort(grp);let added=0;
// 2027-01-01: NOTHING typed on a page after the popup's Submit is saved: no manual row (19 of 19 new cases of b21-b23: waited for 5 s, added and saved again,
// 11 s a case), and no condition, quantity, comment or misc price either (live test WYP5152). The popup stores the paint by itself. So: popup, a fresh page, then
// everything else. Only when the fresh page does not show the paint: the popup again, with a save.
let paint=await paintPopup();console.log('paint',paint);
const paintSet=()=>page.evaluate(()=>((window.gPWM||{})[0]||{}).manCustom||'').then(v=>v==='anything');
if(paint.startsWith('man=')){await openDet();lap('paint');
 if(!(await paintSet())){console.log('paint is not stored without a save -> once more, with a save');paint=await paintPopup();if(paint.startsWith('man=')){await saveDetails();await openDet();lap('paint saved');}}}
const addRows=async list=>{for(const [g,desc,price,qty,cmt] of list){
  const r=await page.evaluate(({g,desc,price,qty,cmt})=>{const gp=document.getElementById('PADDGP');gp.setAttribute('KEY',g);gp.value=oest.PGrp[g];
    document.getElementById('PADDDS').value=desc;document.getElementById('PADDPT').value=price;
    try{PCloneRow(null,true);}catch(e){return 'ERR '+e.message;}
    const row=document.getElementById('PROWCNT').value;
    if(qty&&qty!=='1'){const q=document.getElementsByName('PBT'+row)[0];if(q){q.value=qty;if(typeof FormStoreUpdate==='function')FormStoreUpdate(q);q.dispatchEvent(new Event('change',{bubbles:true}));}}
    return 'ok';},{g:String(g),desc,price:String(price==null?'':price),qty:String(qty||'1'),cmt:cmt||''});
  if(r!=='ok'){console.log(desc,r);why.push('manual row failed: '+desc+' '+r);}else added++;await page.waitForTimeout(200);
  for(let i=0;i<2;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(400);}}};
await addRows(todo);
console.log('added',added,'of',(T.manual||[]).length,'(already there',(T.manual||[]).length-todo.length+')');
if(added){await saveDetails();lap('manual rows saved');await openDet(false);}
// Read back: what the save lost is added once more on this fresh page; still missing after that = reported below.
if(added){const missing=async()=>{const have={},want={},lost=[];for(const x of (await readRows()).x)if(x.man){const k=mkey(x.key);have[k]=(have[k]||0)+1;}
  for(const m of (T.manual||[])){const k=mkey(m[1]);want[k]=(want[k]||0)+1;}
  for(const m of todo.slice().reverse()){const k=mkey(m[1]);if((want[k]||0)>(have[k]||0)){lost.unshift(m);want[k]--;}}return lost;};
 let lost=await missing();
 for(const w of [0,5000])if(lost.length){await page.waitForTimeout(w);await openDet();lost=await missing();}   // two fresh pages before a row is added again: a late page must not give it twice
 if(lost.length){console.log('manual rows not saved, once more:',lost.map(m=>m[1]).join(' | '));await addRows(lost);await saveDetails();await openDet(false);}}
// one function sets (write=true) and checks (write=false) every row by the same rules
const pass=write=>page.evaluate(({COND,MISC,T,MP,write})=>{eval(COND);eval(MISC);const norm=s=>(s||'').replace(/\s+/g,' ').trim(),num=s=>parseFloat(String(s==null?'':s).replace(/,/g,''))||0;
  const box=(a,i)=>document.querySelector('[name='+a+i+']'),put=(e,v)=>{e.readOnly=false;e.value=v;for(const t of ['input','change'])e.dispatchEvent(new Event(t,{bubbles:true}));};
  const C=T.cmt||{},Q=T.qty||{},D=(T.delete||[]).map(norm),o={pdc:0,misc:[],qtySet:[],cmtSet:[],alt:{},noRow:[],empty:[],qty:[],cmt:[],mcmt:[],price:[],del:[],miscOff:[]};
  const man={};for(const m of (T.manual||[]).slice().sort((a,b)=>(parseInt(a[0])||0)-(parseInt(b[0])||0))){const k=String(m[1]).replace(/\s+/g,' ').trim().toLowerCase();(man[k]=man[k]||[]).push(m);}// WUH1984 (2026-12-11): two manual copies of one name (Door Striker 50 Rear LH + 90 Rear RH) -> a list in group order; the map kept only the last, both rows got "Rear RH"
  // 2026-12-06 (WYP5152 test: the planner guessed 'Door Rear Hinge#1' = Lower RH from the catalogue order; the page order is the other way round):
  // the row's OWN bracket decides Upper/Lower (door hinge) and Front/Rear (regulator motor); the plan's comment only gives the side.
  const fixc=(full,c)=>{c=String(c);if(/&/.test(c))return c;const sd=(c.match(/\b(LH|RH)\b/)||[])[1],br=(full.match(/\[([^\]]*)\]/)||[])[1]||'';if(!sd||!br)return c;
    // door hinge comments: finish.py's hinge rule / door_hinge_cmts only, as on the old chain (one rule for both paths)
    if(/Door Hinge/i.test(full)){// the Axia's shared "Door Hinge [Upr. RHF/RHR & Lwr. LHF/LHR]" (CED1828 2026-12-31): no Front / Rear in the name
      for(const seg of br.split('&')){const m=seg.match(/\b(Upr|Lwr)\b/i);if(m&&new RegExp('\\b'+sd+'[FR]\\b').test(seg))return (/^u/i.test(m[1])?'Upper ':'Lower ')+sd;}}
    if(/Door Regulator Motor/i.test(full)){const m=br.match(new RegExp('\\b'+sd+'([FR])\\b'));if(m)return (m[1]==='F'?'Front ':'Rear ')+sd;}
    return c;};
  // delrow's rule (§3): a wanted name with an exact row deletes only that row; the bracket-free name counts only when no row has it exactly
  const nameEl=i=>{const inp=document.getElementById('PDS'+i),td=document.getElementById('PTDS'+i);return inp&&inp.tagName==='INPUT'?inp:td||inp;};
  const exactW=new Set();if(D.length)for(let i=1;i<=(+(document.querySelector('[name=PROWCNT]')||{}).value||0);i++){const e=nameEl(i);if(!e||!box('PPT',i))continue;const f=norm(e.tagName==='INPUT'?e.value:e.textContent);if(D.includes(f))exactW.add(f);}
  const rows=[],cn={},mn={},n=+(document.querySelector('[name=PROWCNT]')||{}).value||0;
  for(let i=1;i<=n;i++){const pt=box('PPT',i),e=nameEl(i);if(!pt||!e)continue;
    const isIn=e.tagName==='INPUT',full=norm(isIn?e.value:e.textContent),key=norm(isIn?e.value:(e.childNodes[0]||{}).textContent),lk=key.toLowerCase();
    if(D.includes(full)||(D.includes(key)&&!exactW.has(key))){if(write)try{PQty(String(i),0);}catch(x){o.del.push('ERR '+full);continue;}o.del.push(full);continue;}
    const r={i,pt,full,key,isMan:isIn||!!box('PPN',i),n:cn[key]=(cn[key]||0)+1};if(r.isMan){r.mn=mn[lk]=(mn[lk]||0)+1;const ml=man[lk];if(ml)r.m=ml[Math.min(r.mn,ml.length)-1];}rows.push(r);}
  const wq=new Map();for(const r of rows)if(r.m&&r.m[3])wq.set(r,[r.m[3],r.key]);
  // 2026-12-11 web WUH1984: qty keys 'Bumper Clips#1' / '#2' = the n-th row of that name in page order; review r5: exact name first, the prefix only when no row has that exact name
  for(const k of Object.keys(Q).sort((a,b)=>/#\d+$/.test(a)-/#\d+$/.test(b))){const h=k.match(/^(.*)#(\d+)$/),b=h?h[1]:k;let l=rows.filter(r=>r.key===b);if(!l.length)l=rows.filter(r=>r.key.startsWith(b));if(h)l=l.filter(r=>r.n===+h[2]);if(!l.length)o.noRow.push('qty '+k);for(const r of l)wq.set(r,[Q[k],k]);}
  const cat=new Set(rows.filter(r=>!r.isMan).map(r=>r.key));
  // comment: catalogue row -> plan cmt[name]; manual row -> its own manual[4] (3rd field true), else cmt[name]. A planner's explicit 'Name#n' key still counts rows in page order.
  const wc=r=>{const k=r.key+'#'+r.n;if(k in C)return [C[k],k];if(r.m&&r.m[4])return [r.m[4],r.key,true];if(!(r.key in C)||(r.m&&cat.has(r.key)&&Object.keys(C).some(x=>x.startsWith(r.key+'#'))))return null;return [C[r.key],r.key];};
  for(const k in C){const h=k.match(/^(.*)#(\d+)$/);if(rows.filter(r=>r.key===(h?h[1]:k)).length<(h?+h[2]:1))o.noRow.push('cmt '+k);}
  for(const r of rows){const p=box('PDC',r.i);if(p&&!p.readOnly&&r.full&&write){put(p,cond(r.full));o.pdc++;}if(p&&!norm(p.value))o.empty.push(r.key+(p.readOnly?' (readonly)':''));
    const q=box('PBT',r.i),w=wq.get(r);if(q&&w){o.qtySet.push(r.key+'='+w[0]);if(num(q.value)!==num(w[0])){if(write){put(q,w[0]);if(q.onchange)q.onchange();}else o.qty.push(w[1]);}}
    const tr=r.pt.closest('tr'),li=[...tr.querySelectorAll('td')].map(c=>c.innerText.trim()).find(t=>/^\d[\d,]*\.\d\d\s*F$/.test(t));const lp=li?li.replace(/[^\d.]/g,''):'';const wp=parseFloat(lp)>0?lp:r.isMan?(MP[r.key.toLowerCase()]||[])[r.mn-1]:'';
    if(wp&&Math.abs(num(wp)-num(r.pt.value))>0.005){if(write){put(r.pt,wp);if(r.pt.onblur)r.pt.onblur();}else o.price.push(r.full);}
    const c0=wc(r);if(!c0||c0[0]==null)continue;const c=fixc(r.full,c0[0]);if(c!==String(c0[0]))o.alt[c0[1]]=c;let cm=document.getElementById('PCM'+r.i)||tr.querySelector('input.clsCmmt');
    if(!write){if(norm(cm?cm.value:'')!==norm(c)){if(c0[2])o.mcmt.push([c0[1],c]);else o.cmt.push(c0[1]);}continue;}
    // Mac b19 2026-12-16 (BHX8151/CCJ5558: every manual copy came out blank): AddCmmt on a row that has a comment box may clear it -> the existing box, AddCmmt only when there is none
    if(!cm&&c!==''){try{cm=AddCmmt('P',String(r.i));}catch(x){}cm=cm||document.getElementById('PCM'+r.i);}
    if(cm){cm.value=c;if(typeof FormStoreUpdate==='function')FormStoreUpdate(cm);if(cm.onblur)cm.onblur();o.cmtSet.push(r.key+(r.isMan?' (manual)':''));}}
  {
  const rowName=el=>{const tr=el.closest('tr');if(!tr)return'';const tds=tr.querySelectorAll('td');for(let j=0;j<tds.length;j++){const t=(tds[j].innerText||'').trim();if(t&&!/^[<>=*]$/.test(t))return t;}return'';};
  const mn=+(document.querySelector('[name=MROWCNT]')||{}).value||0;let hasSolvent=false;
  for(let k=1;k<=mn;k++){const m0=document.querySelector('[name=MMI'+k+']');if(m0&&/paintwork material.*solvent/i.test(rowName(m0)))hasSolvent=true;}
  for(let k=1;k<=mn;k++){const m=document.querySelector('[name=MMI'+k+']');if(!m)continue;const nm=rowName(m);const isPW=/paintwork/i.test(nm);if(m.readOnly&&!isPW)continue;if(isPW&&!/solvent|water/i.test(nm)&&hasSolvent)continue;
    const p=misc(nm);if(p==null)continue;if(!write){if(num(m.value)!==num(p))o.miscOff.push(nm.slice(0,28));continue;}if(isPW)m.readOnly=false;m.value=p;m.dispatchEvent(new Event('input',{bubbles:true}));m.dispatchEvent(new Event('change',{bubbles:true}));o.misc.push(nm.slice(0,28)+'='+p);}
  }
  return o;},{COND,MISC,T,MP,write});
const set=await pass(true);if(Object.keys(set.alt).length)console.log('comment from the row bracket',JSON.stringify(set.alt));
console.log('set PDC='+set.pdc,'MISC='+set.misc.length,'qty',JSON.stringify(set.qtySet),'cmt',JSON.stringify(set.cmtSet),'deleted',JSON.stringify(set.del));if(set.noRow.length)console.log('no row for:',JSON.stringify(set.noRow));
await saveDetails();lap('details saved');await openDet(false);let chk=await pass(false);
const real=c=>c.empty.filter(x=>!/\(readonly\)$/.test(x)),off=c=>[...real(c).map(x=>'condition '+x),...c.qty.map(x=>'qty '+x),...c.cmt.map(x=>'comment '+x),...c.mcmt.map(x=>'manual comment '+x[0]),...c.price.map(x=>'price '+x),...c.del.map(x=>'delete '+x),...c.miscOff.map(x=>'misc '+x)];
if(off(chk).length){console.log('repair pass:',JSON.stringify(off(chk)));await pass(true);await saveDetails();lap('repair saved');await openDet(false);chk=await pass(false);}
// ---------- 4 what the page says now ----------
const rd=await readRows();R.rows=await page.evaluate('('+ROWS_FN+')()').catch(()=>[]);R.cmt=rd.cmt;R.empty=chk.empty;R.noRow=set.noRow;R.priceOff=chk.price;if(chk.miscOff.length)console.log('MISC PRICE NOT KEPT (check):',JSON.stringify(chk.miscOff));R.notDeleted=chk.del;
if(!rd.rows.length)why.push('no rows after save');
// the rows finish.py / checkall.py reuse must be the page's rows: rows.mjs's function read nothing or a different count -> old chain
else if(!Array.isArray(R.rows)||R.rows.length!==rd.rows.length)why.push('rows read-back '+(Array.isArray(R.rows)?R.rows.length:'none')+' of '+rd.rows.length);
// Mac b19 2026-12-16: a manual row's own comment (manual[4]) must be on the page too, once per copy (a warning only: never sends the case to the old chain)
for(const [k,w] of chk.mcmt)console.log('MANUAL COMMENT MISSING '+k+' "'+w+'" (checkall COPY NO CMT; fix with setcmt #n)');
{const cnt={},pl={};for(const x of rd.x)if(x.man){const k=mkey(x.key);cnt[k]=(cnt[k]||0)+1;}for(const m of (T.manual||[])){const k=mkey(m[1]);pl[k]=(pl[k]||0)+1;if(pl[k]>(cnt[k]||0))why.push('manual row not saved: '+m[1]);}
 for(const k in pl)if(cnt[k]>pl[k])why.push('manual row there twice: '+T.manual.find(m=>mkey(m[1])===k)[1]);}
if(real(chk).length)why.push('empty conditions: '+chk.empty.join(', '));for(const k of new Set(chk.qty))why.push('qty not saved: '+k);for(const k of new Set(chk.cmt))why.push('comment not saved: '+k);
if(paint!=='already'&&paint!=='noPWEdit'&&rd.paint!=='anything')why.push('paint popup not saved ('+paint+')');
// ---------- 5 the Adj Rpt total ----------
await page.goto(HDR,{waitUntil:'domcontentloaded'});await page.waitForLoadState('load',{timeout:10000}).catch(()=>{});await page.waitForTimeout(SLOW?3500:600);
const tx=await page.evaluate(()=>document.body.innerText);const tm=[...tx.matchAll(/RM\s?([\d,]+\.\d\d)/g)].map(x=>x[1]);R.total=tm.length?tm[0]:null;if(!tm.length&&tx.includes('Not Logged'))why.push('Adj Rpt total page logged out');
if(process.env.APPLYALL_FORCE_FAIL==='det')why.push('APPLYALL_FORCE_FAIL=det (after the details Save, for the gate run)');
R.ok=!why.length;lap('done');
}
}catch(e){
// a failed page.goto carries the whole address, with the live session in it: never printed (CLAUDE.md), first line only
const emsg=(x)=>String(x&&x.message||x).split('\n')[0].replace(/https?:\S+/g,'<url>');
// a Select Parts Save happened and was not confirmed: the case stops here like the old chain's nostop (no fallback = no more Saves);
// a part not kept is no stop (cpStill: apply_plan.py makes it a manual row)
if(selSaved&&!nextOk&&e.message!=='selfail')why.push('error: '+emsg(e).slice(0,200));
const asw=why.find(w=>/Apply & Submit still showing/.test(w));
if(e.message==='selfail'||(selSaved&&!nextOk))R.stop='STOP: applyall Select Parts not confirmed: '+(asw||why.join('; ').slice(0,200));
if(!['nosel','nosave','selfail'].includes(e.message)&&!(selSaved&&!nextOk))why.push('error: '+emsg(e).slice(0,200));console.log('ERROR',emsg(e).slice(0,300));}
finally{console.log('RESULT '+JSON.stringify(R));await page.close().catch(()=>{});await b.close();}
