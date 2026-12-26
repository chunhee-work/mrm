import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
import { pollUntil } from './waitready.mjs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const ALL=JSON.parse(readFileSync(process.argv[4],'utf8'));
const DO=process.argv[5]==='save';
const TODAY=new Date().toLocaleDateString('en-GB',{timeZone:'Asia/Kuala_Lumpur'});
const DEFPHONE='0123456789'; // user rule 2026-08-17: never NOPHONE — use a valid MY mobile placeholder
function fmtIC(s){s=(''+(s||'')).replace(/[^0-9]/g,'');return s.length==12?s.slice(0,6)+'-'+s.slice(6,8)+'-'+s.slice(8):(s||'-');}
function ph(p){p=(''+(p||'')).replace(/[^0-9]/g,'');if(!p)return['',''];return[p.slice(0,3),p.slice(3)];}
async function reportOne(ctx,PLATE){
 const D=ALL[PLATE]; if(!D) return PLATE+': no report built (build_report.py said STOP)'; const page=await ctx.newPage();
 const dialogs=[]; page.on('dialog',async d=>{dialogs.push(d.message().slice(0,90));await d.accept().catch(()=>{});});
 const T=(n,v)=>page.evaluate(({n,v})=>{var e=document.querySelector('[name='+n+']');if(!e)return 0;e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 1;},{n,v});
 const SV=(n,rx)=>page.evaluate(({n,rx})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var lc=String(rx).toLowerCase(),o=[...s.options].find(x=>x.text.trim().toLowerCase()===lc)/* review r18: the exact text first ("Pulau Pinang (Island)") */||[...s.options].find(x=>{try{return new RegExp(rx,'i').test(x.text.trim());}catch(e){return false;}})||[...s.options].find(x=>new RegExp(String(rx).replace(/[()[\]{}.*+?^$\\]/g,'\\$&'),'i').test(x.text.trim()));if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,rx});
// Manager / Adjuster by name (playbook 02: exact text, first match; the plain name, not the alternate spelling). 1 = set, 0 = no such name.
// A name typed on the website is plain text, never a pattern. The Mac (no MRM_WORKER) falls back to the old loose match.
 const SVname=(n,name)=>page.evaluate(({n,name,loose})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var norm=x=>(''+x).replace(/\s+/g,' ').trim().toLowerCase();var bare=x=>norm(x).replace(/^(\([^)]*\)\s*)+/,'');var os=[...s.options].filter(x=>x.value!=='');var o=os.find(x=>norm(x.text)===norm(name))||(norm(name)===bare(name)?os.find(x=>bare(x.text)===bare(name)):null);if(!o&&loose){try{o=os.find(x=>new RegExp(name,'i').test(x.text.trim()));}catch(e){}}if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,name,loose:process.env.MRM_WORKER!=='1'});
 const SVexact=(n,val)=>page.evaluate(({n,val})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var o=[...s.options].find(x=>x.text.trim().toLowerCase()===val.toLowerCase());if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,val});
 const SVhour=(n,hh)=>page.evaluate(({n,hh})=>{var s=document.querySelector('select[name='+n+']');if(!s){var t=document.querySelector('input[name='+n+']');if(!t)return 0;t.value=(hh.length>2?hh:hh+':00');t.dispatchEvent(new Event('change',{bubbles:true}));if(t.onblur)t.onblur();return 'txt';}var o=[...s.options].find(x=>new RegExp('^'+hh+':').test(x.text.trim()));if(!o)return 0;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,hh});
 const SVany=(n)=>page.evaluate((n)=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var o=[...s.options].find(x=>x.value&&x.value!=='');if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;}return 0;},n);
 // a list with exactly ONE real option (the car model fixes it, owner 2026-12-09): take it, whatever the text says
 const SVonly=(n)=>page.evaluate((n)=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var os=[...s.options].filter(x=>x.value&&x.value!=='');if(os.length!==1)return 0;s.value=os[0].value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},n);
 const radio=(n,val)=>page.evaluate(({n,val})=>{var rs=[...document.querySelectorAll('input[name='+n+']')];function ta(x){var t='',s=x.nextSibling;while(s&&t.trim().length<4){t+=(s.textContent||s.nodeValue||'');s=s.nextSibling;}return(t||x.parentElement.innerText||'').trim();}var w=val.toLowerCase();var r=rs.find(x=>ta(x).toLowerCase().indexOf(w)===0)||rs.find(x=>ta(x).toLowerCase().indexOf(w)>=0)||rs.find(x=>x.value.toLowerCase()===(w==='no'?'0':'1'));if(r){r.checked=true;r.click();r.dispatchEvent(new Event('change',{bubbles:true}));if(r.onclick)r.onclick();return 1;}return 0;},{n,val});
 const setPref=(n,pp)=>page.evaluate(({n,pp})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;var bare=pp.replace(/^0/,'');var alt='60'+bare;var o=[...s.options].find(x=>{var t=(x.text||'').trim().replace(/-$/,'');return t===pp||t===alt;});if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));return 1;}return 0;},{n,pp});
 // passport ID SELECT setter (value 3 = Passport No/FIN)
 const passID=(fld)=>page.evaluate((fld)=>{var s=document.querySelector('select[name='+fld+'sel]');if(s){s.value='3';s.dispatchEvent(new Event('change',{bubbles:true}));}},fld);
 const FM={sleIDOB:D.insured.dob,sleDDOB:D.insDriver.dob,sleCLMDOB:D.claimant.dob,sleCMDDOB:D.clmDriver.dob,
   sleIPostCode:D.insured.postcode,sleDPostCode:D.insDriver.postcode||D.insured.postcode,sleCLMPostCode:D.claimant.postcode,sleAPcode:D.lossPostcode,sleCMDPostCode:D.claimant.postcode,
   sleITIN:'NA',sleCLMTIN:'NA',sleISSTRegNo:'NA',sleCLMSSTRegNo:'NA',sleIEMAIL:'NOEMAIL@GMAIL.COM',sleDEMAIL:'NOEMAIL@GMAIL.COM',sleCLMEMAIL:'NOEMAIL@GMAIL.COM',sleCMDEMAIL:'NOEMAIL@GMAIL.COM',
   sleIAddr1:D.insured.addr,sleDAddr1:D.insDriver.addr,sleCLMAddr1:D.claimant.addr,sleCMDAddr1:D.claimant.addr,
   sleODO:D.veh.odo,sleVehCC:D.veh.cc,sleVHMANYEAR:D.veh.manYear,sleENGNO:D.veh.eng,sleJPJNO:D.veh.jpjLogbook,sleJPJREG:D.veh.jpjReg,LIABLEPC:'100.00',
   sleCDDRVEXP:D.insDriver.exp,sleCMDDRVEXP:D.clmDriver.exp,sleNUM_REPDAYS:'25'};
 const fillRedBoxes=()=>page.evaluate((FM)=>{var filled=[],unknown=[];function isRed(e){var bg=getComputedStyle(e).backgroundColor||'';var m=bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);if(!m)return false;var r=+m[1],g=+m[2],b=+m[3];return r>200&&(r-g>15||r-b>15)&&g<235;}
   document.querySelectorAll('input[type=text],input:not([type]),textarea,select').forEach(function(e){if(e.offsetParent===null)return;var v=(e.value||'').trim();if(v)return;if(!isRed(e))return;if(e.tagName==='SELECT'){var o=[...e.options].find(x=>x.value&&x.value!=='');if(o){e.value=o.value;e.dispatchEvent(new Event('change',{bubbles:true}));if(e.onchange)e.onchange();filled.push(e.name+'=sel?');/* review r18: every guessed dropdown is told, not a fixed list */}return;}if(FM[e.name]!=null&&FM[e.name]!==''){e.value=FM[e.name];e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));filled.push(e.name);}else{unknown.push(e.name);}});return {filled,unknown};},FM);
 // Dependent pick (collision type, loss description, city): the page fills such a list some time after its parent changed, and a pick made
 // before that finds no option (SV returns 0 and nobody looked: b19, ddlbLossDesc, first save refused). Wait until the list has the option,
 // pick it, check the pick holds (a list refilled after the pick resets it), up to 3 tries of 4 s. An absent select returns at once.
 const PICKS=[]; // [select, wanted text] of every pick that held; looked at once more right before Save (a report filled before: the old city list stays until the refill, which drops the pick)
 const SVwait=async(n,rx)=>{
  if(rx==null||rx==='')return SV(n,rx);
  for(let k=0;k<3;k++){
   const has=await pollUntil(page,({n,rx})=>{var s=document.querySelector('select[name='+n+']');return !s||[...s.options].some(x=>x.value!==''&&new RegExp(rx,'i').test(x.text.trim()));},{timeout:4000,arg:{n,rx},settle:100});
   if(!has){console.log(PLATE+': WAIT TIMEOUT '+n+' has no option '+rx+' (4 s), going on as before');return 0;}
   if(!(await SV(n,rx)))return 0;
   if(await pollUntil(page,({n,rx})=>{var s=document.querySelector('select[name='+n+']');var o=s&&s.options[s.selectedIndex];return !!o&&o.value!==''&&new RegExp(rx,'i').test(o.text.trim());},{timeout:600,arg:{n,rx},settle:150})){if(!PICKS.some(p=>p.n===n))PICKS.push({n,rx});return 1;}
  }
  console.log(PLATE+': WAIT TIMEOUT '+n+' pick did not hold ('+rx+'), going on as before');return 0;
 };
 try{
  await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_estmain&caseid=${D.cid}&extid=${D.extid}&${SESS}`,{waitUntil:'domcontentloaded'});
  // ready = the page's own script has filled the Manager / Adjuster lists (it clears typed boxes when it runs). Ceiling 6 s (was 4.5 s fixed).
  if(!(await pollUntil(page,()=>{var m=document.querySelector('select[name=ddlbMGRNAME]'),a=document.querySelector('select[name=ddlbADJNAME]');return document.readyState==='complete'&&!!m&&m.options.length>1&&!!a&&a.options.length>1;},{timeout:6000,settle:300}))) console.log(PLATE+': WAIT TIMEOUT Manager / Adjuster lists not filled (6 s), going on as before');
  await T('sleFILENO',D.adjFile);await T('sleASGMT',TODAY);await T('sleINSPECT',TODAY);await T('sleNUM_REPDAYS','25');await T('mleINSPECTAT',D.inspectAt);await T('sleRESERVE',D.reserve);
  const NM='mgr='+await SVname('ddlbMGRNAME',(process.env.MGR||'VINCENT KANG'))+' adj='+await SVname('ddlbADJNAME',(process.env.ADJ||'Terrence Chia'));
  await T('slePoliceRef',D.police);await T('slePOLICERPTDT',D.policeDate);await SVhour('slePOLICERPTTM',D.policeTimeBand);
  await T('vaCDPOLICESTATION',D.policeStation);const noIpd=!(D.ipdCode&&await SVexact('slePOLICEDCODE',D.ipdCode))?'\n'+PLATE+' REPORT FIELD GUESSED: slePOLICEDCODE (left empty: no PIAM IPD code known for station '+D.policeStation+', pick it with Browse in Merimen)':''; // 2026-12-26: was the first option = BRU01 Brunei on every case
  await SV('ddlbFault','Third Party');await SVwait('ddlbDAMTYPE',D.damType||'Collision');
  // each insurer has its own words (2026-12-26, lossopts.mjs lists them): Etiqa "Head to Rear Collision" for "Collision- Head to Rear" (TBR2682; BPL9459, CBL3758, QCL288
  // were saved with the first line of the list, "Accdt @ Traffic Light Junction"), Generali "Lorry" for "Commercial Vehicle" (TAV9292 was saved as Private Vehicle)
  const collRx=/^commercial/i.test(D.collType||'')?'^commercial|^lorry$':(D.collType||'Private'),tail=(/^collision ?- ?(.+?)( collision)?$/i.exec(D.lossDescCat||'')||[])[1];
  const lossRx=tail?D.lossDescCat+'|^'+tail+' collision$':D.lossDescCat;
  if(!await SVwait('ddlbCollType',collRx)&&await page.evaluate(()=>!!document.querySelector('select[name=ddlbCollType]')))console.log(PLATE+': CHECK BY HAND: collision type, this insurer has no "'+(D.collType||'Private')+'"');
  const lossOK=await SVwait('ddlbLossDesc',lossRx);
  // Takaful Malaysia (CDS7190, 2026-12-26): "THIRD PARTY CLAIM COLLISION" offers only "TPPD - Chain Collision", a normal crash is "THIRD PARTY PROPERTY DAMAGE" /
  // "Motor Collision". The pink-field filler took the only option, so a two-car crash was saved as a chain collision.
  if(!lossOK&&D.lossDescCat){const chain=/chain/i.test(D.lossDescCat);const tppd=await page.evaluate(()=>[...((document.querySelector('select[name=ddlbDAMTYPE]')||{}).options||[])].some(o=>/third party property damage/i.test(o.text)));
   if(tppd&&!chain){PICKS.length=0;await SVwait('ddlbDAMTYPE','third party property damage');await SVwait('ddlbCollType',collRx);}
   const got=await SVwait('ddlbLossDesc',chain?'chain collision':'^motor collision$');console.log(PLATE+(got?': cause of loss = '+(chain?'Chain Collision':'THIRD PARTY PROPERTY DAMAGE / Motor Collision')+' (this insurer has no "'+D.lossDescCat+'")':': CHECK BY HAND: cause of loss, this insurer has no "'+D.lossDescCat+'"'));}
  await page.evaluate(()=>{var e=document.querySelector('[name=mleLossDesc]');if(e)e.value='';var a=document.querySelector('[name=AddLD]');if(a)a.click();});await pollUntil(page,()=>!!((document.querySelector('[name=mleLossDesc]')||{}).value),{timeout:1000,settle:100}); // AddLD copies the chosen text in a moment; none = the fallback text below

  const ld=await page.evaluate(()=>(document.querySelector('[name=mleLossDesc]')||{}).value);if(!ld){var lp=/rear/i.test(D.impact||D.lossDescCat)?'REAR':/front|(^|[^a-z])on([^a-z]|$)/i.test(D.impact||D.lossDescCat)?'ON':'SIDE';await T('mleLossDesc','COLLISION- HEAD TO '+lp+' (INSURED HIT TP)');}
  // mleLossDesc as a SELECT with no pick yet: the same cause as ddlbLossDesc
  await page.evaluate(()=>{var s=document.querySelector('[name=mleLossDesc]'),d=document.querySelector('select[name=ddlbLossDesc]');if(!s||s.tagName!=='SELECT'||s.value||!d||!d.value)return;var t=d.options[d.selectedIndex].text.trim();var o=[...s.options].find(x=>x.text.trim()===t);if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));}});
  // Takaful template: mleLossDesc is a SELECT of cause phrases ("our vehicle/driver" = at-fault) — pick D.lossSelect
  // no lossSelect in the data: a rear crash = "Rear collision by our vehicle"; any other crash needs a person (the pink filler takes the first phrase: "Against traffic flow")
  if(!D.lossSelect&&await page.evaluate(()=>{var s=document.querySelector('[name=mleLossDesc]');return !!s&&s.tagName==='SELECT'&&!s.value;})){if(/rear/i.test(D.lossDescCat||''))D.lossSelect='rear collision by our';else console.log(PLATE+': CHECK BY HAND: Description of Accident is a list on this insurer, set lossSelect (playbook 04)');}
  if(D.lossSelect)await page.evaluate((v)=>{var s=document.querySelector('[name=mleLossDesc]');if(s&&s.tagName==='SELECT'){var o=[...s.options].find(x=>new RegExp(v,'i').test(x.text));if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();}}},D.lossSelect);
  await T('sleAccPlace',D.accPlace);await SV('ddlbLocClaim','City Road');
  // INSURED
  if(D.isCompanyInsured){/* company insured: keep Company + Co Reg No carried from create */}else{await T('sleInm',D.insured.name);}if(D.isCompanyInsured){}else if(D.insured.idType==='Passport'){await T('sleIID1',D.insured.nric);await passID('sleIID1');}else{await T('sleIID1',fmtIC(D.insured.nric));}
  if(D.insured.dob)await T('sleIDOB',D.insured.dob);if(D.insured.gender)await SVexact('sleIGender',D.insured.gender);
  await T('sleIAddr1',D.insured.addr);await SV('ddlbIMARITAL','Unknown');await T('sleIOCC','OTHERS');await SV('ddlbIOCC','Others|Unemployed');
  await T('sleITIN','NA');await T('sleISSTRegNo','NA');await radio('sleISSTRegOpt','No');await T('sleIEMAIL','NOEMAIL@GMAIL.COM');
  var ip=D.insured.phone;if(!ip||ip==='-'||ip==='NOPHONE')ip=DEFPHONE;{var iph=ph(ip);if(iph[1]){await setPref('sleIPhone1pref',iph[0]);await T('sleIPhone1',iph[1]);}}
  // INSURED DRIVER
  await T('sleDnm',D.insDriver.name);if(D.insDriver.idType==='Passport'){await T('sleDID1',D.insDriver.nric);await passID('sleDID1');}else{await T('sleDID1',fmtIC(D.insDriver.nric));}
  if(D.insDriver.dob)await T('sleDDOB',D.insDriver.dob);if(D.insDriver.gender)await SVexact('sleDGender',D.insDriver.gender);
  await T('sleDAddr1',D.insDriver.addr);await SV('ddlbDMARITAL','Unknown');await T('sleDOCC','OTHERS');await SV('ddlbDOCC','Others|Unemployed');
  await T('sleCDDRVEXP',D.insDriver.exp);await SV('ddlbDProvisional','No');await SV('sleDRelation','Others');await T('sleDEMAIL','NOEMAIL@GMAIL.COM');
  var dp=D.insDriver.phone;if(!dp||dp==='-'||dp==='NOPHONE')dp=DEFPHONE;{var dph=ph(dp);if(dph[1]){await setPref('sleDPhone1pref',dph[0]);await T('sleDPhone1',dph[1]);}}
  // CLAIMANT
  if(!D.claimant.isCompany){await T('sleCLMnm',D.claimant.name);await T('sleCLMID1',fmtIC(D.claimant.nric));}
  else{
    // 1) switch claimant name-type radio to Company (value 1) -> re-renders ID options to include Co Reg No
    await page.evaluate(function(){var r=document.querySelector('input[name=sleCLMnmsel][value="1"]');if(r){r.checked=true;if(r.click)r.click();r.dispatchEvent(new Event('change',{bubbles:true}));}});
    await pollUntil(page,()=>{var s=document.querySelector('select[name=sleCLMID1sel]');return !s||[...s.options].some(function(o){return o.value==='1'||/co\.?\s*reg|company|business|roc|ssm/i.test(o.text);});},{timeout:3000,settle:100}); // the ID list is redrawn for a company
    // 2) name + ID-type = Co Reg No (value 1) + raw company reg
    await T('sleCLMnm',D.claimant.name);
    await page.evaluate(function(){var s=document.querySelector('select[name=sleCLMID1sel]');if(s){var co=[...s.options].find(function(o){return o.value==='1'||/co\.?\s*reg|company|business|roc|ssm/i.test(o.text)});if(co){s.value=co.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();}}});
    await T('sleCLMID1',D.claimant.nric);
  }
  if(D.claimant.dob)await T('sleCLMDOB',D.claimant.dob);if(D.claimant.gender)await SVexact('sleCLMGender',D.claimant.gender);
  await T('sleCLMAddr1',D.claimant.addr);await SV('ddlbCLMMARITAL','Unknown');await T('sleCLMOCC','OTHERS');await SV('ddlbCLMOCC','Others|Unemployed');
  await T('sleCLMTIN','NA');await T('sleCLMSSTRegNo','NA');await radio('sleCLMSSTRegOpt','No');await T('sleCLMEMAIL','NOEMAIL@GMAIL.COM');
  var cph=ph(D.claimant.phone&&D.claimant.phone!=='NOPHONE'?D.claimant.phone:DEFPHONE);if(cph[1]){await setPref('sleCLMPhone1pref',cph[0]);await T('sleCLMPhone1',cph[1]);}
  // CLAIMANT DRIVER
  await T('sleCMDnm',D.clmDriver.name);if(D.clmDriver.idType==='Passport'){await T('sleCMDID1',D.clmDriver.nric);await page.evaluate(()=>{var s=document.querySelector('select[name=sleCMDID1sel]');if(s){s.value='3';s.dispatchEvent(new Event('change',{bubbles:true}));}});}else{await T('sleCMDID1',fmtIC(D.clmDriver.nric));}if(D.clmDriver.dob)await T('sleCMDDOB',D.clmDriver.dob);if(D.clmDriver.gender)await SVexact('sleCMDGender',D.clmDriver.gender);await SV('ddlbCMDMARITAL','Unknown');await T('sleCMDDRVEXP',D.clmDriver.exp);await T('sleCMDEMAIL','NOEMAIL@GMAIL.COM');await T('sleCMDAddr1',D.claimant.addr);await T('sleCMDOCC','OTHERS');await SV('ddlbCMDOCC','Others|Unemployed');
  var mph=ph(D.claimant.phone&&D.claimant.phone!=='NOPHONE'?D.claimant.phone:DEFPHONE);if(mph[1]){await setPref('sleCMDPhone1pref',mph[0]);await T('sleCMDPhone1',mph[1]);}
  // VEHICLE
  await T('sleENGNO',D.veh.eng);await T('sleJPJNO',D.veh.jpjLogbook);await T('sleJPJREG',D.veh.jpjReg);await T('sleVHMANYEAR',D.veh.manYear);await T('sleVehCC',D.veh.cc);
  await SV('ddlbAssemType','Locally Assembled');await SV('ddlbVehClass',D.veh.vehClass||'Private');await SV('sleFUELTYPE',D.veh.fuel||'Petrol');
  await SV('ddlbCOLORID','^'+D.veh.colour+'$');await T('sleODO',D.veh.odo);await SV('ddlbODOUNITS','km|Kilo');
  // CONDITION
  await SV('ddlbGENCON','Good');await SV('ddlbDRIVEABLE','Yes');await SV('ddlbConDamage','Moderate');await SV('ddlbPREDAMAGE','^No');
  for(const f of ['sleSTEERCON','sleFOOTCON','sleHANDCON','sleFSUSP','sleRSUSP'])await T(f,'Serviceable');await T('slePAINTCON','Good');
  for(const f of ['ddlbFLTTYPEID','ddlbFRTTYPEID','ddlbRLTTYPEID','ddlbRRTTYPEID'])await SV(f,'Michelin');
  await T('sleFTYRESIZE','175/65 R17');await T('sleRTYRESIZE','175/65 R17');for(const f of ['sleFLTREAD','sleFRTREAD','sleRLTREAD','sleRRTREAD'])await T(f,'6.00');await T('sleSPTREAD','8.00');
  await SV('cbxTL',(D.TL==='Yes'||D.TL===true)?'^Yes':'^No');(await SV('ddlbLABTYPE',D.veh.body.replace(/[()]/g,'.')))||await SVonly('ddlbLABTYPE');await SV('ddlbPATYPEID','Solid');await T('LIABLEPC','100.00');
  // all five states first, then the cities: the city lists load side by side instead of one after the other
  await SV('ddlbIState',D.insured.state);await SV('ddlbDState',D.insDriver.state||D.insured.state);await SV('ddlbCLMState',D.claimant.state);await SV('ddlbCMDState',D.claimant.state);await SV('ddlbLossState',D.lossState);const tState=Date.now();
  await SVwait('ddlbICity',D.insured.city);await SVwait('ddlbDCity',D.insDriver.city||D.insured.city);await SVwait('ddlbCLMCity',D.claimant.city);await SVwait('ddlbCMDCity',D.claimant.city);await SVwait('ddlbLOSSCITY',D.lossCity);
  await T('sleIPostCode',D.insured.postcode);await T('sleDPostCode',D.insDriver.postcode||D.insured.postcode);await T('sleCLMPostCode',D.claimant.postcode);await T('sleCMDPostCode',D.claimant.postcode);await T('sleAPcode',D.lossPostcode);
  // Some templates (e.g. Takaful Malaysia) require Driver License No + Address 2 for all parties — fill "-" (user 2026-08-17)
  for(const f of ['sleILicenseNo','sleDLicenseNo','sleCLMLicenseNo','sleCMDLicenseNo'])await T(f,'-');
  for(const f of ['sleIAddr2','sleDAddr2','sleCLMAddr2','sleCMDAddr2'])await T(f,'-');
  if(!DO){await page.close();return PLATE+': filled (dry)\n'+PLATE+': names '+NM+noIpd;}
  let fa='',rounds=[];
  const CORE={sleFILENO:D.adjFile,sleRESERVE:D.reserve,slePoliceRef:D.police,mleINSPECTAT:D.inspectAt};if(!D.isCompanyInsured)CORE.sleInm=D.insured.name;
  // GST Registered? = No for both Insured and TP/Claimant (user rule 2026-08-10)
  await radio('rdInsuredGstReg','No');await radio('rdTPGstReg','No');
  // minimal claimant-driver form (no phone field, e.g. chain-collision cases): tick COPYCLAIMANT so CMD inherits claimant contact
  await page.evaluate(()=>{if(!document.querySelector('[name=sleCMDPhone1]')){var c=document.querySelector('[name=COPYCLAIMANT],#COPYCLAIMANT');if(c&&!c.checked){c.checked=true;if(c.click)c.click();c.dispatchEvent(new Event('change',{bubbles:true}));}}});await page.waitForTimeout(500);
  // Takaful-Malaysia (72) template: mobile number inputs have inline onchange that populates a hidden hidsleXPhone1 field; dispatchEvent doesn't fire the inline handler → set the hidden field directly (no-op on templates without it)
  await page.evaluate(()=>{['sleIPhone1','sleDPhone1','sleCLMPhone1','sleCMDPhone1'].forEach(function(n){var e=document.querySelector('[name='+n+']');if(e&&(e.value||'').trim()){var h=document.getElementById('hid'+n)||document.querySelector('[name=hid'+n+']');if(h){h.value=e.value;h.dispatchEvent(new Event('change',{bubbles:true}));}try{if(typeof e.onchange==='function')e.onchange();}catch(x){}}});});await page.waitForTimeout(400);
  // user rule 2026-09-16: any missing/empty RED required text box -> fill "-" (e.g. company-claimant sleCLMLicenseNo, SALPERC that engine's explicit list didn't cover)
  await page.evaluate(()=>{document.querySelectorAll('input[type=text][chkrequired],textarea[chkrequired]').forEach(function(e){if(e.offsetParent!==null&&!((e.value||'').trim())){e.value='-';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}});});await page.waitForTimeout(300);
  const guessed=new Set();
  // the boxes typed first must still hold their text (a page script that clears boxes late must not make Save post them empty): retype what is not, at most 2 times
  for(let k=0;k<2;k++){const bad=await page.evaluate((C)=>Object.keys(C).filter(function(n){var e=document.querySelector('[name='+n+']');return e&&C[n]!=null&&C[n]!==''&&e.value!==String(C[n]);}),CORE);if(!bad.length)break;for(const n of bad)await T(n,CORE[n]);}
  // same for the picks of the dependent lists, not earlier than 1.5 s after the last state change (the lists refill within that time; the fields in between usually take longer)
  {const left=1500-(Date.now()-tState);if(left>0)await page.waitForTimeout(left);}
  for(let k=0;k<2;k++){const lost=await page.evaluate((P)=>P.filter(function(p){var s=document.querySelector('select[name='+p.n+']');var o=s&&s.options[s.selectedIndex];return s&&!(o&&o.value!==''&&new RegExp(p.rx,'i').test(o.text.trim()));}),PICKS);if(!lost.length)break;for(const p of lost)await SVwait(p.n,p.rx);}
  for(let attempt=0;attempt<7;attempt++){
    await page.evaluate(()=>{try{SaveReport(1);}catch(e){}});
    // answered = the page moved on, or a message with OK is showing. Ceiling 6 s (was 3.2 s fixed)
    if(!(await pollUntil(page,()=>/fuseaction=dsp_(selection|details)/i.test(location.href)||!![...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null),{timeout:6000,settle:200}))) console.log(PLATE+': WAIT TIMEOUT no answer to Save (6 s), going on as before');
    fa=(page.url().match(/fuseaction=([a-z_]+)/i)||[])[1];
    if(fa==='dsp_selection'||fa==='dsp_details')break;
    const msg=await page.evaluate(()=>{var ok=[...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null);if(ok){var box=ok.closest('div,table,form')||ok.parentElement;return (box.innerText||'').replace(/\s+/g,' ').trim().slice(0,140);}return '';});
    await page.evaluate(()=>{var t=[...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null);if(t)t.click();});
    await pollUntil(page,()=>![...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null),{timeout:1200,settle:0});
    const rb=await fillRedBoxes();
    rb.filled.filter(x=>/=sel\?$/.test(x)).forEach(x=>guessed.add(x.replace(/=sel\?$/,'')));   // review r17: a labour type / city / state picked as the first option is told
    rounds.push('['+attempt+'] '+(msg||'?')+' -> '+JSON.stringify(rb.filled)+(rb.unknown.length?' UNK:'+JSON.stringify(rb.unknown):''));
    if(!rb.filled.length&&!rb.unknown.length)break;
  }
  if(fa!=='dsp_selection'&&fa!=='dsp_details'){await page.screenshot({path:process.env.HOME+'/mrm-bot/rep_'+PLATE+'.png',fullPage:true}).catch(()=>{});var vis=await page.evaluate(()=>{var o=[];[...document.querySelectorAll('*')].forEach(e=>{var t=(e.childNodes[0]&&e.childNodes[0].nodeValue||'').trim();if(t&&/should|required|must|invalid|specified|cannot|please|format/i.test(t)&&e.offsetParent!==null&&t.length<130)o.push(t);});return [...new Set(o)].slice(0,8);});var phd=await page.evaluate(()=>{var o={};[...document.querySelectorAll("input,select")].forEach(e=>{if(/Phone/i.test(e.name||"")&&e.offsetParent!==null){o[e.name]=(e.value||"(EMPTY)");}});return o;});rounds.push('PHONES:'+JSON.stringify(phd));rounds.push('VIS:'+JSON.stringify(vis));}
  if(fa==='dsp_selection'||fa==='dsp_details'||process.env.MRM_WORKER==='1')await page.close().catch(()=>{});   // review r6: under the worker nobody looks at a failed tab (the screenshot is kept)
  return PLATE+': '+fa+(fa==='dsp_selection'||fa==='dsp_details'?' ✅':' ⛔')+(rounds.length?'\n   '+rounds.join('\n   '):'')+(dialogs.length?'\n   DIALOGS:'+JSON.stringify(dialogs.slice(0,4)):'')+'\n'+PLATE+': names '+NM+(guessed.has('slePOLICEDCODE')?'':noIpd)+(guessed.size?'\n'+PLATE+' REPORT FIELD GUESSED: '+[...guessed].join(', ')+' (left empty, Merimen required it: the first option was picked, check in Merimen)':'');
 }catch(e){await page.close().catch(()=>{});return PLATE+': ERR '+e.message.slice(0,60);}
}
const b=await chromium.connectOverCDP(process.env.CDP||'http://127.0.0.1:9222');
const ctx=b.contexts()[0];
const res=await Promise.all(PLATES.map(p=>reportOne(ctx,p)));
res.forEach(r=>console.log(r));
await b.close();
