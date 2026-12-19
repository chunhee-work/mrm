import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'fs';
const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const MAKES=process.argv[2].split(',');
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
const page=await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// review r6
page.on('dialog',async d=>{await d.accept().catch(()=>{});});
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRclaim&fuseaction=dsp_clmreg&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(3000);
const out={};
const SV=(n,v)=>page.evaluate(({n,v})=>{var s=document.querySelector('select[name='+n+']');if(!s)return 0;s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},{n,v});
await SV('ddlbInsurer','46');await page.waitForTimeout(2500);
await page.evaluate(()=>{var s=document.querySelector('select[name=ddlbINSCOID]');if(s){var o=[...s.options].find(x=>/HQ|Head/i.test(x.text));if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();}}});await page.waitForTimeout(2500);
await page.evaluate(()=>{var s=document.querySelector('select[name=ddlbCLAIMTYPE]');if(s){var o=[...s.options].find(x=>/^TP/i.test(x.text.trim()));if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();}}});await page.waitForTimeout(3000);
// review r24: the make list can fill late too: wait up to 20 s for a real option; a list with none is a load failure (noMan), never NOOPTION
for(let w=0;w<40;w++){if(await page.evaluate(()=>{var s=document.querySelector('select[name=ddlbMan]');return !!s&&[...s.options].some(o=>o.value);}))break;await page.waitForTimeout(500);}
for(const mk of MAKES){
  const ok=await page.evaluate((mk)=>{var s=document.querySelector('select[name=ddlbMan]');if(!s||![...s.options].some(o=>o.value))return 'noMan';var o=[...s.options].find(x=>x.text.trim().toUpperCase()===mk);if(!o)return 'noOpt';s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();return 1;},mk);
  // review r21: the model list loads by AJAX and can take longer than a fixed 3 s; poll up to 20 s for a real option (non-empty value).
  // A list that never loads (or a logged-out page) is left out of the merge, so a later case asks for it again instead of keeping [] or a lone placeholder.
  let got=[];for(let w=0;w<40&&ok===1;w++){await page.waitForTimeout(500);got=await page.evaluate(()=>{var s=document.querySelector('select[name=ddlbModel]');return s?[...s.options].map(o=>({v:o.value,t:o.text.trim(),c:o.className})):[];});if(got.some(o=>o.v))break;}
  if(got.some(o=>o.v)){out[mk]=got;console.log(mk,ok,got.length);}
  else if(ok==='noOpt')console.log('NOOPTION',mk);   // review r22/r23: the make is not in Merimen's list (a person picks); no make list at all (noMan) is a load failure
  else{const lo=await page.evaluate(()=>!!document.querySelector('input[type=password]')||/not logged in|session (has )?expired|please log ?in/i.test(document.body?document.body.innerText:''));console.log(lo?'LOGGEDOUT':'NOTLOADED',mk,ok);}
}
out.__ins3=await page.evaluate(()=>{var s=document.querySelector('select[name=ddlb3INSCOID]');return s?[...s.options].map(o=>o.value+'='+o.text.trim()):[];});{const fs=await import('fs');const {execFileSync}=await import('child_process');const T=`model_opts_sinar.json.${process.pid}.new`;writeFileSync(T,JSON.stringify(out));
 // read + merge + write under a kernel lock (flock, let go when the process ends: no stale lock), like apply_plan.py's _merge_ext
 try{execFileSync('python3',['-c',"import fcntl,json,os,sys\nn=sys.argv[1]\nwith open('model_opts_sinar.json.lock','a') as l:\n fcntl.flock(l,fcntl.LOCK_EX)\n try: old=json.load(open('model_opts_sinar.json'))\n except Exception: old={}\n if not isinstance(old,dict): old={}\n old.update({k:v for k,v in json.load(open(n)).items() if (any(isinstance(o,dict) and o.get('v') for o in v) if k!='__ins3' else v) or k not in old})\n t=n+'.tmp'\n with open(t,'w') as f: json.dump(old,f)\n os.replace(t,'model_opts_sinar.json')\n",T],{stdio:'inherit'});}catch(e){console.log('MODEL LIST NOT SAVED:',String(e.message||e).split('\n')[0]);process.exitCode=1;}finally{try{fs.unlinkSync(T);}catch(_){}}}   // 2026-12-05: read+merge+write under flock (two cases' dumps at once each kept only their own make); an unreadable old file starts again, an empty list (make not found) never replaces a full one   // 2026-12-02: swapped in whole (another case's script may read it now)   // 2026-11-04: MERGE with the makes already dumped (a SUZUKI-only dump wiped PERODUA etc.)
await page.close();await b.close();
