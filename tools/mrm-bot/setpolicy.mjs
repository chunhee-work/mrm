// 2027-01-01 (TBE8338): change the at-fault POLICY NUMBER of an existing case, on the claim's "Edit Reg" page (same way as setmodel.mjs).
//   node setpolicy.mjs <cid> <ext> <policy no.> [save]
// Without "save": dry run. With "save": sets ONLY slePOLNO, stops when any other field moved, submits, reads the page again.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT,VAL,MODE]=process.argv; const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const URL=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRclaim&fuseaction=dsp_clmreg&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const ctx=b.contexts()[0];
const page=await ctx.newPage(); const alerts=[]; page.on('dialog',async d=>{alerts.push(d.message().slice(0,160));await d.accept().catch(()=>{});});
const snap=()=>page.evaluate(()=>Object.fromEntries([...document.querySelectorAll('select,input[type=text],textarea')].filter(e=>e.name).map(e=>[e.name,e.value])));
const model=()=>page.evaluate(()=>{const e=document.querySelector('[name=slePOLNO]');return e?{v:e.value,t:e.disabled||e.readOnly?'LOCKED':''}:null;});
try {
  await page.goto(URL,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('select[name=ddlbModel]')&&document.querySelector('select[name=ddlbModel]').options.length>1||/Not Logged|Session Timeout|User Not Logged/i.test(document.body?.innerText||''),null,{timeout:20000}).catch(()=>{});
  if(/Not Logged|Session Timeout|User Not Logged/i.test(await page.evaluate(()=>document.body.innerText))){console.log('LOGGEDOUT');process.exit(0);}
  const before=await model(); const has=before&&before.t!=='LOCKED'?VAL:null;
  console.log('NOW', JSON.stringify(before), '| TARGET', VAL, has?JSON.stringify(has):'FIELD LOCKED OR NOT THERE');
  if(MODE!=='save'||!has){console.log('RESULT', MODE==='save'?'not saved (field locked)':'dry run, nothing changed');}
  else if(before.v===VAL){console.log('RESULT already set');}
  else {
    const s0=await snap();
    await page.evaluate(v=>{const e=document.querySelector('[name=slePOLNO]');e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));e.dispatchEvent(new Event('blur'));},VAL);
    await page.waitForTimeout(800);
    const s1=await snap(); const moved=Object.keys(s0).filter(k=>k!=='slePOLNO'&&s0[k]!==s1[k]);
    if(moved.length){console.log('RESULT not saved: other fields changed with the policy number',JSON.stringify(moved.map(k=>[k,s0[k],s1[k]])));}
    else {
      await page.evaluate(()=>{setTimeout(()=>SubmitEntry(),0);});
      // the insurer's own answer ("Policy not found!", points) comes as a window on the page: OK at once (playbook 02), up to 40 s until the form is left
      for(let k=0;k<40&&/dsp_clmreg/.test(page.url());k++){await page.waitForTimeout(1000);
        for(const f of page.frames()){const o=await f.evaluate(()=>{const b=[...document.querySelectorAll('button,a,input[type=button]')].find(x=>x.offsetParent&&/^\s*OK\s*$/i.test(x.innerText||x.value||''));if(b){const m=(document.body.innerText.match(/Error Description\s*:?\s*[^\n]*/)||[''])[0];b.click();return m||'OK';}return null;}).catch(()=>null);if(o)console.log('WINDOW',o);}}
      await page.waitForTimeout(1500);
      const t=await page.evaluate(()=>document.body.innerText.slice(0,400).replace(/\s+/g,' '));
      const stay=await page.evaluate(()=>{const e=document.querySelector('[name=slePOLNO]');return e?{value:e.value,focus:document.activeElement?.name||'',msg:[...document.querySelectorAll('.error,[class*=err],[class*=Err],[id*=err]')].map(x=>x.innerText||'').join(' ').slice(0,300)}:null;});console.log('STILL ON THE FORM',JSON.stringify(stay),page.url().match(/fuseaction=\w+/)?.[0]);await page.screenshot({path:'state/setpolicy.png'});
      await page.goto(URL,{waitUntil:'domcontentloaded'});
      await page.waitForFunction(()=>document.querySelector('select[name=ddlbModel]')&&document.querySelector('select[name=ddlbModel]').options.length>1,null,{timeout:20000}).catch(()=>{});
      const after=await model();
      console.log('ALERTS', JSON.stringify(alerts)); console.log('AFTER SUBMIT PAGE', t.slice(0,200));
      console.log('RESULT', after&&after.v===VAL?'ok '+after.v:'NOT CHANGED '+JSON.stringify(after));
    }
  }
} catch(e){ console.log('RESULT error', String(e.message).split('\n')[0].replace(/https?:\S+/g,'<url>')); }
finally { await page.close().catch(()=>{}); await b.close(); }
