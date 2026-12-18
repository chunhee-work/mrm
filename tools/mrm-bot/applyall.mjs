// Step 2 + estimate details for ONE case in ONE tab (2026-12-06, replaces the chain tickall -> selstate -> gonext -> addparts ->
// estfill -> setqty -> setcmt -> fillempty -> delrow -> rows/cmtread/emptycond/adjtotal: 9+ tabs and 7 saves became 1 tab, 3 saves).
// usage: node applyall.mjs <cid> <extid> session_base.txt <s2/applyall_<P>.json> <PLATE>
//   the JSON: {CP,N,R,CM, manual:[[group,desc,price,qty,cmt]], qty:{name:n}, cmt:{name:text}, delete:[row names]}
// Waits end on a condition (page loaded, button gone), not on fixed sleeps. The last line is `RESULT {json}`:
//   {ok, why:[...], sel:{CP,CL,CLR,CM,btns}, notTicked, notOnPage, keptOther, labourNotTicked, rows:[7 fields as rows.mjs], cmt:[[name,comment]],
//    empty:[...], total}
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
const COND=fn('cond'),MISC=fn('misc').replace('__LIFT__',process.env.LIFT==='1'?'true':'false');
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
  await page.waitForSelector(sel,{state:'attached',timeout:20000}).catch(()=>{});await page.waitForLoadState('load',{timeout:10000}).catch(()=>{});await page.waitForTimeout(400);};
// after a Save / Next click: click Thatcham "Apply & Submit" and OK boxes as they show; done when the page that came back has been
// quiet for `quiet` ms. No navigation at all -> the old fixed time `nonav`.
const settle=async(n0,{quiet=2500,nonav=7000,max=40000}={})=>{if(SLOW){quiet=6000;nonav=11000;}
  const s0=Date.now();let last=Date.now(),lastApply=0,applied=0;
  while(Date.now()-s0<max){await page.waitForTimeout(350);let s;
    try{s=(applied<3&&await page.evaluate(PRESS_AS,applied+1))?'apply':await page.evaluate(()=>{const vis=e=>e.offsetParent!==null;
      const ok=[...document.querySelectorAll('input,button')].find(e=>/^(OK|Ok)$/.test((e.value||e.innerText||'').trim())&&vis(e));if(ok){ok.click();return 'ok';}
      return document.readyState;});}catch(e){s='nav';}
    if(s==='apply'){lastApply=Date.now();applied++;}
    if(s!=='complete'){last=Date.now();continue;}
    if(Date.now()-lastApply<6000&&lastApply)continue;
    const idle=Date.now()-last;
    if(navs>n0?idle>=quiet:(Date.now()-s0>=nonav&&idle>=quiet))break;}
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
  return {sel:o,miss,gone,n:all.CP.length};},{T,LAB});
const clk=rx=>page.evaluate((rx)=>{const t=[...document.querySelectorAll('td[onclick]')].filter(e=>/MClk/.test(e.getAttribute('onclick'))).find(e=>new RegExp(rx).test((e.value||e.textContent||'').trim()));if(t){t.click();return 1}return 0},rx);
const saveDetails=async()=>{const n0=navs;await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});
  await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});await settle(n0,{quiet:1500,nonav:6500});};
let R={ok:false,why,sel:{},notTicked:[],rows:[],cmt:[],empty:[],total:null};
try{
if(DO_SEL){
// ---------- 1 Select Parts: tick parts + labour + misc, Save, Thatcham ----------
await open(SEL,'input[type=checkbox][name=CP]');
let st=await state();
if(!st.n){why.push('no CP checkboxes on dsp_selection (logged out / wrong case?)');throw new Error('nosel');}
console.log('ticked',await tick());
let n0=navs;selSaved=true;   // set before the click: an error during it may follow a Save that landed
const sv=await clk('^Save$');console.log('save',sv);if(!sv){selSaved=false;why.push('no Save button on Select Parts');throw new Error('nosave');}
// from here until Next is confirmed, any failure is a stop (no fallback Saves, PR 251)
const ta=await settle(n0,{quiet:3000,nonav:5500});console.log('thatcham',ta);if(await asShowing()){why.push('Thatcham Apply & Submit still showing after Save ('+ta+' presses)');throw new Error('selfail');}   // PR 251: no more Saves
if(process.env.APPLYALL_FORCE_FAIL==='sel'){why.push('APPLYALL_FORCE_FAIL=sel (after the Select Parts Save, for the gate run)');throw new Error('selfail');}
await open(SEL,'input[type=checkbox][name=CP]');st=await state();
// review round 16: the lost-Save rule on the first read-back, before the re-tick (a re-tick that lands would hide a lost Save)
{const on=(k,a)=>(a||[]).filter(v=>!st.gone.includes(k+' '+v)).length;
 if(st.n&&!['CP','CL','CLR','CM'].some(k=>(st.sel[k]||[]).length)&&(on('CP',T.CP)+on('N',T.N)+on('R',T.R)+on('CM',T.CM))){why.push('nothing ticked after Save, before any re-tick (Save did not land)');throw new Error('selfail');}}
if(st.n&&st.miss.some(m=>/^(CP|CM) /.test(m))){   // review round 17: no re-tick Save on a page with no part box   // only parts / misc are ticked again (labour Merimen takes off comes off again)
    // 2026-12-05 b14 review (Door Mirror planned, never ticked): read back, tick what is missing, save again with the old slow waits
  console.log('not ticked after save 1:',JSON.stringify(st.miss));
  // the retry ticks only the missing parts / misc: a second click on labour could swap the N/R column Merimen kept
  const mv=k=>st.miss.filter(m=>m.startsWith(k+' ')).map(m=>m.slice(k.length+1));await tick({CP:mv('CP'),N:[],R:[],CM:mv('CM')});n0=navs;if(!await clk('^Save$'))why.push('no Save button for the re-tick');await settle(n0,{quiet:6000,nonav:11000});if(await asShowing())why.push('Thatcham Apply & Submit still showing after the second Save');
  await open(SEL,'input[type=checkbox][name=CP]');st=await state();}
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
  await open(SEL,'input[type=checkbox][name=CP]');st=await state();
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
n0=navs;const nx=await clk('^Next');if(!nx)why.push('no Next button');
await settle(n0,{quiet:2000,nonav:9000});
const at=(page.url().match(/fuseaction=([a-z_]+)/)||[])[1];console.log('at',at);
if(nx&&at!=='dsp_details')why.push('Next did not reach the estimate details (at '+at+')');else if(nx)nextOk=true;
if(await asShowing())why.push('Thatcham Apply & Submit still showing after Next');
if(why.length)throw new Error('selfail');
}
if(DO_SEL&&!DO_DET){R.ok=!why.length;lap('done (sel)');}
if(DO_DET){
// ---------- 3 details: paint popup (own Save), then everything else in ONE Save ----------
await open(DET,'[name=PROWCNT]');
const paint=await (async()=>{const pre=await page.evaluate(()=>({f:typeof PWEdit==='function',c:((window.gPWM||{})[0]||{}).manCustom||''}));
  if(!pre.f)return 'noPWEdit';if(pre.c==='anything')return 'already';
  await page.evaluate(()=>PWEdit(0,0));await page.waitForSelector('#slePNTMAN',{state:'attached',timeout:8000}).catch(()=>{});await page.waitForTimeout(300);
  const s=await page.evaluate(()=>{const m=document.getElementById('slePNTMAN');if(!m)return 'noPopup';m.value='-1';m.dispatchEvent(new Event('change',{bubbles:true}));
    const c=document.getElementById('sleMANCUSTOM');c.style.display='';c.value='anything';c.dispatchEvent(new Event('change',{bubbles:true}));c.dispatchEvent(new Event('blur',{bubbles:true}));
    const k=document.getElementById('slePNTCONSUM');if(k&&k.checked)k.click();
    const sb=[...document.querySelectorAll('input[type=button]')].find(e=>e.value==='Submit'&&/PWSubmitConfirm/.test(e.getAttribute('onclick')||''));if(!sb)return 'noSubmit';sb.click();return 'submitted';});
  if(s!=='submitted')return s;
  await settle(navs,{quiet:1500,nonav:SLOW?6000:3500});
  const man=await page.evaluate(()=>(document.getElementById('pwm_man0')||{}).innerText||'?');
  await saveDetails();await open(DET,'[name=PROWCNT]');return 'man='+man;})();
console.log('paint',paint);lap('paint');
// manual rows (skip the ones already there)
// 2026-12-06 (WYP5152 test): a SAVED manual row is plain text (td PTDS<i>) + a part-number input PPN<i>, no PDS<i> input ->
// it was not seen and a second run added the row again. Manual row = PDS<i> input (not saved yet) or PPN<i> (saved).
const existing=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const d=document.getElementById('PDS'+i),td=document.getElementById('PTDS'+i);if(d&&d.value)o.push(d.value.trim().toLowerCase());else if(td&&document.querySelector('[name=PPN'+i+']'))o.push(((td.childNodes[0]||{}).textContent||'').replace(/\s+/g,' ').trim().toLowerCase());}return o;});
// playbook 07 "Same catalogue item needed twice": the manual copy takes the catalogue row's price
// (2026-12-06 WYP5152 test: the planner priced the Door Striker copy 8.80, the catalogue row is 384.20)
const catPrice=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const o={};for(let i=1;i<=n;i++){const td=document.getElementById('PTDS'+i),pt=document.querySelector('[name=PPT'+i+']');
  if(!td||!pt||document.querySelector('[name=PPN'+i+']'))continue;const k=((td.childNodes[0]||{}).textContent||'').replace(/\s*\[.*$/,'').replace(/\s+/g,' ').trim().toLowerCase();
  const v=parseFloat(String(pt.value).replace(/,/g,''));if(k&&v>0&&!(k in o))o[k]=String(pt.value).replace(/,/g,'');}return o;});
let added=0;
for(const [g,desc,price0,qty,cmt] of (T.manual||[])){if(existing.includes(String(desc).toLowerCase()))continue;
  const cp=T.codePrices?undefined:catPrice[String(desc).toLowerCase()],price=cp||price0;if(cp&&parseFloat(cp)!==parseFloat(price0))console.log('manual copy price',desc,price0,'->',cp);
  const r=await page.evaluate(({g,desc,price,qty,cmt})=>{const gp=document.getElementById('PADDGP');gp.setAttribute('KEY',g);gp.value=oest.PGrp[g];
    document.getElementById('PADDDS').value=desc;document.getElementById('PADDPT').value=price;
    try{PCloneRow(null,true);}catch(e){return 'ERR '+e.message;}
    const row=document.getElementById('PROWCNT').value;
    if(qty&&qty!=='1'){const q=document.getElementsByName('PBT'+row)[0];if(q){q.value=qty;if(typeof FormStoreUpdate==='function')FormStoreUpdate(q);q.dispatchEvent(new Event('change',{bubbles:true}));}}
    if(cmt){const c=document.getElementById('PCM'+row);if(c){c.value=cmt;if(c.onblur)c.onblur();}}
    return 'ok';},{g:String(g),desc,price:String(price==null?'':price),qty:String(qty||'1'),cmt:cmt||''});
  if(r!=='ok'){console.log(desc,r);why.push('manual row failed: '+desc+' '+r);}else added++;await page.waitForTimeout(200);
  for(let i=0;i<2;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(400);}}
console.log('added',added,'of',(T.manual||[]).length,'(existing',existing.length+')');
// conditions + misc prices + qty + comments (by ROW TYPE, not by page order) + deletes, all on the open page
const set=await page.evaluate(({COND,MISC,T})=>{eval(COND);eval(MISC);const o={pdc:0,misc:[],qty:[],cmt:[],del:[]};
  const n=+document.querySelector('[name=PROWCNT]').value;const norm=s=>(s||'').replace(/\s+/g,' ').trim();
  const man={};for(const m of (T.manual||[]).slice().sort((a,b)=>(parseInt(a[0])||0)-(parseInt(b[0])||0))){const k=String(m[1]).toLowerCase();(man[k]=man[k]||[]).push(m);}const mseen={};// WUH1984 (2026-12-11): two manual copies of one name (Door Striker 50 Rear LH + 90 Rear RH) -> a list in group order; the map kept only the last, both rows got "Rear RH"
  const C=T.cmt||{},Q=T.qty||{},D=(T.delete||[]).map(norm);
  const rows=[];for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');if(!pt)continue;const inp=document.getElementById('PDS'+i),td=document.getElementById('PTDS'+i);const e=td||inp;if(!e)continue;
    const isMan=(!td&&!!inp&&inp.tagName==='INPUT')||(!!td&&!!document.querySelector('[name=PPN'+i+']'));const full=norm(e.tagName==='INPUT'?e.value:e.textContent);const key=norm(e.tagName==='INPUT'?e.value:(e.childNodes[0]||{}).textContent);rows.push({i,isMan,full,key});}
  // 2026-12-06 (WYP5152 test: the planner guessed 'Door Rear Hinge#1' = Lower RH from the catalogue order; the page order is the other way round):
  // the row's OWN bracket decides Upper/Lower (door hinge) and Front/Rear (regulator motor); the plan's comment only gives the side.
  const fixc=(full,c)=>{c=String(c);if(/&/.test(c))return c;const sd=(c.match(/\b(LH|RH)\b/)||[])[1],br=(full.match(/\[([^\]]*)\]/)||[])[1]||'';if(!sd||!br)return c;
    // door hinge comments: finish.py's hinge rule / door_hinge_cmts only, as on the old chain (one rule for both paths)
    if(/Door Regulator Motor/i.test(full)){const m=br.match(new RegExp('\\b'+sd+'([FR])\\b'));if(m)return (m[1]==='F'?'Front ':'Rear ')+sd;}
    return c;};o.alt={};
  const catKeys=new Set(rows.filter(r=>!r.isMan).map(r=>r.key));const seen={};const qseen={};   // 2026-12-11 web WUH1984: qty keys 'Bumper Clips#1' / '#2' (n-th row of that name, page order) were never matched, both clips rows stayed at 1
  
  // delrow's rule (§3): a wanted name with an exact row deletes only that row; the bracket-free name counts only when no row has it exactly
  const exactW=new Set(D.filter(w=>rows.some(r=>r.full===w)));
  for(const r of rows){const i=r.i;
    if(D.includes(r.full)||(D.includes(r.key)&&!exactW.has(r.key))){try{PQty(String(i),0);o.del.push(r.full);}catch(e){o.del.push('ERR '+r.full);}continue;}
    const p=document.querySelector('[name=PDC'+i+']');if(p&&!p.readOnly&&r.full){p.value=cond(r.full);p.dispatchEvent(new Event('input',{bubbles:true}));p.dispatchEvent(new Event('change',{bubbles:true}));o.pdc++;}
    qseen[r.key]=(qseen[r.key]||0)+1;for(const k in Q){const mq=k.match(/^(.*)#(\d+)$/);const qb=mq?mq[1]:k;/* review r5: exact name first; the prefix only when no row has that exact name */if((rows.some(x=>x.key===qb)?r.key===qb:r.key.startsWith(qb))&&(!mq||+mq[2]===qseen[r.key])){const q=document.querySelector('[name=PBT'+i+']');if(q&&String(q.value)!==String(Q[k])){q.readOnly=false;q.value=Q[k];q.dispatchEvent(new Event('input',{bubbles:true}));q.dispatchEvent(new Event('change',{bubbles:true}));if(q.onchange)q.onchange();}if(q)o.qty.push(r.key+'='+Q[k]);}}
    // comment: catalogue row -> plan cmt[name]; manual row -> its own manual[4], else cmt[name]. A planner's explicit 'Name#n' key still counts rows in page order.
    seen[r.key]=(seen[r.key]||0)+1;let c;const ml=man[r.key.toLowerCase()]||[];let m=ml[0];if(r.isMan&&ml.length){const lk=r.key.toLowerCase();mseen[lk]=(mseen[lk]||0)+1;m=ml[Math.min(mseen[lk],ml.length)-1];}
    if((r.key+'#'+seen[r.key]) in C)c=C[r.key+'#'+seen[r.key]];
    else if(r.isMan)c=(m&&m[4])?m[4]:((r.key in C)&&!(m&&catKeys.has(r.key)&&Object.keys(C).some(k=>k.startsWith(r.key+'#')))?C[r.key]:undefined);
    else if(r.key in C)c=C[r.key];
    if(c!==undefined&&c!==null){const c2=fixc(r.full,c);if(c2!==String(c)){const ck=((r.key+'#'+seen[r.key]) in C)?r.key+'#'+seen[r.key]:r.key;o.alt[ck]=c2;}c=c2;}
    // Mac b19 2026-12-16 (BHX8151/CCJ5558: every manual copy came out blank): a new manual row already has its comment box (filled right after PCloneRow);
    // AddCmmt on a row that has one is not needed and may clear it -> use the existing box, AddCmmt only when there is none
    if(c!==undefined&&c!==null){let cm=document.getElementById('PCM'+i);if(!cm){try{cm=AddCmmt('P',String(i));}catch(e){}cm=cm||document.getElementById('PCM'+i);}
      if(cm){cm.value=c;if(typeof FormStoreUpdate==='function')FormStoreUpdate(cm);if(cm.onblur)cm.onblur();o.cmt.push(r.key+(r.isMan?' (manual)':''));}}}
  const rowName=el=>{const tr=el.closest('tr');if(!tr)return'';const tds=tr.querySelectorAll('td');for(let j=0;j<tds.length;j++){const t=(tds[j].innerText||'').trim();if(t&&!/^[<>=*]$/.test(t))return t;}return'';};
  const mn=+(document.querySelector('[name=MROWCNT]')||{}).value||0;let hasSolvent=false;
  for(let k=1;k<=mn;k++){const m0=document.querySelector('[name=MMI'+k+']');if(m0&&/paintwork material.*solvent/i.test(rowName(m0)))hasSolvent=true;}
  for(let k=1;k<=mn;k++){const m=document.querySelector('[name=MMI'+k+']');if(!m)continue;const nm=rowName(m);const isPW=/paintwork/i.test(nm);if(m.readOnly&&!isPW)continue;if(isPW&&!/solvent|water/i.test(nm)&&hasSolvent)continue;
    const p=misc(nm);if(p==null)continue;if(isPW)m.readOnly=false;m.value=p;m.dispatchEvent(new Event('input',{bubbles:true}));m.dispatchEvent(new Event('change',{bubbles:true}));o.misc.push(nm.slice(0,28)+'='+p);}
  return o;},{COND,MISC,T});
if(Object.keys(set.alt||{}).length)console.log('comment from the row bracket',JSON.stringify(set.alt));
console.log('set PDC='+set.pdc,'MISC='+set.misc.length,'qty',JSON.stringify(set.qty),'cmt',JSON.stringify(set.cmt),'deleted',JSON.stringify(set.del));
await saveDetails();lap('details saved');
// ---------- 4 read back once: rows, comments, empty conditions ----------
await open(DET,'[name=PROWCNT]');
const rd=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const rows=[],empty=[],man=[],keys=[];
  for(let i=1;i<=n;i++){const pt=document.querySelector('[name=PPT'+i+']');const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);const pdc=document.querySelector('[name=PDC'+i+']');
    if(pt){const tr=pt.closest('tr');let d=e?(e.tagName==='INPUT'?e.value:e.textContent):tr.cells[1].textContent;rows.push([d.replace(/\s+/g,' ').trim().slice(0,45),(document.querySelector('[name=PBT'+i+']')||{}).value,pt.value,(pdc||{}).value]);
      // the row's name WITHOUT its bracket, the same text the fill above counts 'Name#n' by (r.key)
      keys.push(((e?(e.tagName==='INPUT'?e.value:(e.childNodes[0]||{}).textContent):d)||'').replace(/\s+/g,' ').trim());}
    // after the save a manual row is text (td) + PPN<i> (2026-12-06: it was looked for as an input -> every case with a manual row read "manual row not saved" and fell to the old chain)
    if(e&&e.tagName==='INPUT'&&e.value)man.push(e.value.trim().toLowerCase());else if(e&&document.querySelector('[name=PPN'+i+']'))man.push(((e.childNodes[0]||{}).textContent||'').replace(/\s+/g,' ').trim().toLowerCase());
    if(pdc&&e){const d=(e.tagName==='INPUT'?e.value:((e.childNodes[0]||{}).textContent||'')).trim();if(!(pdc.value||'').trim())empty.push(d+(pdc.readOnly?' (readonly)':''));}}
  const cmt=[...document.querySelectorAll('input.clsCmmt')].map(c=>{const td=c.closest('td');return [(((td&&td.childNodes[0])||{}).textContent||'').trim(),c.value]});
  return {keys,rows,empty,cmt,man,paint:((window.gPWM||{})[0]||{}).manCustom||''};});
// Mac 2026-12-10 (b16: 10 of 11 cases went to the old chain with "empty conditions" on the manual rows added in this run; after this fix
// VQC4489 applied clean in 34 s): a new manual row gets its condition field only after the save, so the first pass could not fill it.
// Fill the empty ones now and save once more, instead of falling to the old chain (~2-3 min per case, and that chain doubled manual rows).
if(rd.empty.filter(x=>!/\(readonly\)$/.test(x)).length){
  const n2=await page.evaluate(({COND})=>{eval(COND);let k=0;const n=+document.querySelector('[name=PROWCNT]').value;
    for(let i=1;i<=n;i++){const pdc=document.querySelector('[name=PDC'+i+']');const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);
      if(!pdc||pdc.readOnly||!e||(pdc.value||'').trim())continue;const full=(e.tagName==='INPUT'?e.value:e.textContent).replace(/\s+/g,' ').trim();
      pdc.value=cond(full);pdc.dispatchEvent(new Event('input',{bubbles:true}));pdc.dispatchEvent(new Event('change',{bubbles:true}));k++;}return k;},{COND});
  console.log('second pass: conditions set on',n2,'new manual rows');
  if(n2){await saveDetails();await open(DET,'[name=PROWCNT]');
    rd.empty=await page.evaluate(()=>{const n=+document.querySelector('[name=PROWCNT]').value;const empty=[];for(let i=1;i<=n;i++){const pdc=document.querySelector('[name=PDC'+i+']');const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);
      if(pdc&&e){const d=(e.tagName==='INPUT'?e.value:((e.childNodes[0]||{}).textContent||'')).trim();if(!(pdc.value||'').trim())empty.push(d+(pdc.readOnly?' (readonly)':''));}}return empty;});
    lap('conditions 2nd pass');}}
R.rows=await page.evaluate('('+ROWS_FN+')()').catch(()=>[]);R.cmt=rd.cmt;R.empty=rd.empty;
if(!rd.rows.length)why.push('no rows after save');
// the rows finish.py / checkall.py reuse must be the page's rows: rows.mjs's function read nothing or a different count -> old chain
else if(!Array.isArray(R.rows)||R.rows.length!==rd.rows.length)why.push('rows read-back '+(Array.isArray(R.rows)?R.rows.length:'none')+' of '+rd.rows.length);
for(const m of (T.manual||[]))if(!rd.man.includes(String(m[1]).toLowerCase()))why.push('manual row not saved: '+m[1]);
if(rd.empty.filter(x=>!/\(readonly\)$/.test(x)).length)why.push('empty conditions: '+rd.empty.join(', '));
// a 'Name#n' key is the n-th row of that name (the same count as the fill above): compare THAT row, not a name with '#n' in it
for(const k in (T.qty||{})){const mq=k.match(/^(.*)#(\d+)$/);const base=mq?mq[1]:k;const kk=(rd.keys||[]);const exq=rd.rows.some((r,ix)=>(kk[ix]||r[0])===base);const hit=rd.rows.filter((r,ix)=>exq?(kk[ix]||r[0])===base:r[0].startsWith(base));
 if(!mq){if(hit.length&&!hit.some(r=>String(r[1])===String(T.qty[k])))why.push('qty not saved: '+k);continue;}
 const sn={};let found=false,ok=false;rd.rows.forEach((r,ix)=>{const key=(rd.keys||[])[ix]||r[0];sn[key]=(sn[key]||0)+1;if((exq?key===base:key.startsWith(base))&&sn[key]===+mq[2]){found=true;if(String(r[1])===String(T.qty[k]))ok=true;}});
 if(found&&!ok)why.push('qty not saved: '+k);}
// Mac b19 2026-12-16: a manual row's own comment (manual[4]) must be on the page too, once per copy (a warning only: never sends the case to the old chain)
{const want={};for(const m of (T.manual||[]))if(m[4]){const k=String(m[1]);(want[k]=want[k]||[]).push(String(m[4]));}
 for(const k in want){const got=rd.cmt.filter(c=>c[0]===k).map(c=>c[1]);for(const w of want[k])if(!got.includes(w)&&!got.includes((set.alt||{})[k]))console.log('MANUAL COMMENT MISSING '+k+' "'+w+'" (checkall COPY NO CMT; fix with setcmt #n)');}}
for(const k in (T.cmt||{})){const base=k.replace(/#\d+$/,'');if(rd.rows.some(r=>r[0].startsWith(base))&&!rd.cmt.some(c=>c[0]===base&&(c[1]===T.cmt[k]||c[1]===(set.alt||{})[k])))why.push('comment not saved: '+k);}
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
