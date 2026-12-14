// 2026-12-14 (user "pls work on this, and figure out how to do it", WUH8189 created with the wrong model):
// change the Vehicle Model of an EXISTING case. Page = the claim's "Edit Reg" (MTRclaim dsp_clmreg &caseid &extid &tpins=0), the
// same form as the create; the model is ddlbModel (ddlbMan must already be the right make). Save = "Next (Save & Return) >>"
// (SubmitEntry()).
//   node setmodel.mjs <cid> <ext> <model option value> [save]
// Without "save": fills nothing, prints the current values and whether the option exists (dry run).
// With "save": snapshots every other select/text field, sets ONLY ddlbModel (+change event), checks nothing else moved, submits,
// accepts Merimen's alerts, then reopens the page and prints the model it now holds. Never touches anything else.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,VAL,MODE]=process.argv; const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const URL=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRclaim&fuseaction=dsp_clmreg&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const ctx=b.contexts()[0];
const page=await ctx.newPage(); const alerts=[]; page.on('dialog',async d=>{alerts.push(d.message().slice(0,160));await d.accept().catch(()=>{});});
const snap=()=>page.evaluate(()=>Object.fromEntries([...document.querySelectorAll('select,input[type=text],textarea')].filter(e=>e.name).map(e=>[e.name,e.value])));
const model=()=>page.evaluate(()=>{const s=document.querySelector('select[name=ddlbModel]');return s?{v:s.value,t:(s.options[s.selectedIndex]?.text||'').trim()}:null;});
try {
  await page.goto(URL,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('select[name=ddlbModel]')&&document.querySelector('select[name=ddlbModel]').options.length>1||/Not Logged|Session Timeout|User Not Logged/i.test(document.body?.innerText||''),null,{timeout:20000}).catch(()=>{});
  if(/Not Logged|Session Timeout|User Not Logged/i.test(await page.evaluate(()=>document.body.innerText))){console.log('LOGGEDOUT');process.exit(0);}
  const before=await model(); const has=await page.evaluate(v=>{const s=document.querySelector('select[name=ddlbModel]');const o=[...s.options].find(o=>o.value===v);return o?o.text.trim():null;},VAL);
  console.log('NOW', JSON.stringify(before), '| TARGET', VAL, has?JSON.stringify(has):'NOT IN THE LIST');
  if(MODE!=='save'||!has){console.log('RESULT', MODE==='save'?'not saved (option missing)':'dry run, nothing changed');}
  else if(before.v===VAL){console.log('RESULT already set');}
  else {
    const s0=await snap();
    await page.evaluate(v=>{const s=document.querySelector('select[name=ddlbModel]');s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}));},VAL);
    await page.waitForTimeout(800);
    const s1=await snap(); const moved=Object.keys(s0).filter(k=>k!=='ddlbModel'&&s0[k]!==s1[k]);
    if(moved.length){console.log('RESULT not saved: other fields changed with the model',JSON.stringify(moved.map(k=>[k,s0[k],s1[k]])));}
    else {
      await Promise.all([page.waitForNavigation({waitUntil:'domcontentloaded',timeout:60000}).catch(()=>{}), page.evaluate(()=>SubmitEntry())]);
      await page.waitForTimeout(3000);
      const t=await page.evaluate(()=>document.body.innerText.slice(0,400).replace(/\s+/g,' '));
      await page.goto(URL,{waitUntil:'domcontentloaded'});
      await page.waitForFunction(()=>document.querySelector('select[name=ddlbModel]')&&document.querySelector('select[name=ddlbModel]').options.length>1,null,{timeout:20000}).catch(()=>{});
      const after=await model();
      console.log('ALERTS', JSON.stringify(alerts)); console.log('AFTER SUBMIT PAGE', t.slice(0,200));
      console.log('RESULT', after&&after.v===VAL?'ok '+after.t:'NOT CHANGED '+JSON.stringify(after));
    }
  }
} catch(e){ console.log('RESULT error', String(e.message).split('\n')[0].replace(/https?:\S+/g,'<url>')); }
finally { await page.close().catch(()=>{}); await b.close(); }
