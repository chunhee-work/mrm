import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
import { pollUntil } from './waitready.mjs';
const [,,CID,EXT,SESSF,TF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const T=JSON.parse(readFileSync(TF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(5000);
const r=await page.evaluate((T)=>{const lab=c=>{let t='';let n=c.nextSibling;while(n&&!(n.tagName==='INPUT'||n.tagName==='BR')){t+=n.textContent||'';n=n.nextSibling;}if(!t.trim()){const s=c.closest('span,td');t=s?s.textContent:'';}return t.replace(/\s+/g,' ').trim();};
 let p=0,n=0,r=0,seen={};document.querySelectorAll('input[type=checkbox][name=CP]').forEach(c=>{if(T.CP.includes(c.value)&&!seen[c.value]){seen[c.value]=1;if(!c.checked)c.click();p++;}});
 document.querySelectorAll('input[type=checkbox][name=CL]').forEach(c=>{if(T.N.includes(lab(c))&&!c.checked){c.click();n++;}});
 document.querySelectorAll('input[type=checkbox][name=CLR]').forEach(c=>{if(T.R.includes(lab(c))&&!c.checked){c.click();r++;}});
 let m=0;document.querySelectorAll('input[type=checkbox][name=CM]').forEach(c=>{if((T.CM||[]).includes(lab(c))&&!c.checked){c.click();m++;}});return p+'|'+n+'|'+r+'|'+m;},T);
console.log('ticked',r);
const clk=async rx=>page.evaluate((rx)=>{const t=[...document.querySelectorAll('td[onclick]')].filter(e=>/MClk/.test(e.getAttribute('onclick'))).find(e=>new RegExp(rx).test((e.value||e.textContent||'').trim()));if(t){t.click();return 1}return 0},rx);
const ok=async()=>{for(let i=0;i<3;i++){const o=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!o)break;await page.waitForTimeout(1200);}};
console.log('save',await clk('^Save$'));await page.waitForTimeout(3500);
// review round 8 (2026-12-05): like gonext.mjs, the pressed Apply & Submit is marked and never pressed again while its save runs
// (up to 30 s until THAT button is gone or hidden on a loaded page, or a new page loaded); another one is the next press
for(let i=0;i<3;i++){const u=page.url();
  const a=await page.evaluate((i)=>{const t=[...document.querySelectorAll('input,button,a,td,span')].find(e=>/^Apply & Submit$/.test((e.value||e.textContent||'').trim())&&e.offsetParent!==null&&!e.hasAttribute('data-mrm-pressed'));if(t){t.setAttribute('data-mrm-pressed',String(i));t.click();return 1}return 0},i).catch(()=>0);
  console.log('thatcham',a);if(!a)break;const t0=Date.now();
  const done=await pollUntil(page,(x)=>{if(document.readyState!=='complete')return false;if(location.href!==x.u)return true;const el=document.querySelector(`[data-mrm-pressed="${x.i}"]`);return !el||el.offsetParent===null;},{timeout:30000,settle:300,arg:{u,i}});
  let fin=done;
  // a dialog hidden on click while its form posts: up to 2 s for the main frame to start a new page, then up to 30 s to load
  if(fin&&page.url()===u){const nav=await page.waitForEvent('framenavigated',{predicate:f=>f===page.mainFrame(),timeout:2000}).then(()=>1).catch(()=>0);
    if(nav)fin=await pollUntil(page,()=>document.readyState==='complete',{timeout:30000,settle:300});}
  if(!fin){console.log('WAIT TIMEOUT Apply & Submit after Save did not finish in 30 s (apply_plan.py stops the plate)');break;}
  await page.waitForTimeout(Math.max(0,6000-(Date.now()-t0)));}
await ok();
// kept on purpose: this tab is closed next, and a Save still in flight must not be cut off (no RC shows when it has landed)
console.log('next',0);await page.waitForTimeout(8000);await ok();
console.log('at',(page.url().match(/fuseaction=([a-z_]+)/)||[])[1]);
await page.close();await b.close();
