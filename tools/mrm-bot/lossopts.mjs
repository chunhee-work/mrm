// READ-ONLY (nothing is saved): every cause-of-loss choice this case's insurer offers. node lossopts.mjs <cid> <ext> <session file>
// NOW=1: only what the page holds.
// Prints NOW (what the page holds) and, per Damage Type, its Collision Types and Loss Descriptions.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [cid,ext,sf]=process.argv.slice(2); const SESS=readFileSync(sf,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const page=await b.contexts()[0].newPage(); page.on('dialog',async d=>{await d.accept().catch(()=>{});});
const L=n=>page.evaluate(n=>{const s=document.querySelector('select[name='+n+']');return s?{at:(s.options[s.selectedIndex]||{}).text,o:[...s.options].filter(x=>x.value!=='').map(x=>x.text.trim())}:{};},n);
const pick=(n,i)=>page.evaluate(({n,i})=>{const s=document.querySelector('select[name='+n+']');const o=[...s.options].filter(x=>x.value!=='')[i];if(!o)return;s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();},{n,i});
try{
 await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_estmain&caseid=${cid}&extid=${ext}&${SESS}`,{waitUntil:'domcontentloaded'}); await page.waitForTimeout(2500);
 const now=await L('ddlbLossDesc');
 console.log('NOW',JSON.stringify({dam:(await L('ddlbDAMTYPE')).at,coll:(await L('ddlbCollType')).at,loss:now.at,...(process.env.NOW?{text:await page.evaluate(()=>{const e=document.querySelector('[name=mleLossDesc]');return e?(e.tagName==='SELECT'?(e.options[e.selectedIndex]||{}).text:e.value):null;})}:{lossList:now.o})}));
 const D=process.env.NOW?[]:(await L('ddlbDAMTYPE')).o||[];
 for(let i=0;i<D.length;i++){await pick('ddlbDAMTYPE',i);await page.waitForTimeout(1200);console.log('DAMAGE',D[i],'| coll',JSON.stringify((await L('ddlbCollType')).o),'| loss',JSON.stringify((await L('ddlbLossDesc')).o));}
}finally{await page.close();}
process.exit(0);
