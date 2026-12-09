// 2026-12-09 user "do all 1-5" / "no limit": every case in its own tab at once (tabs opened 0.3 s apart), was one tab one case after another.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const ids=readFileSync(process.argv[2],'utf8').trim().split('\n').map(l=>l.split(' '));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const out={};
await Promise.all(ids.map(async([p,c,e],i)=>{await new Promise(r=>setTimeout(r,300*i));const page=await ctx.newPage();page.on('dialog',async d=>{await d.dismiss().catch(()=>{});});
 try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${c}&extid=${e}&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(3000);
 const t=await page.evaluate(()=>document.body.innerText);const m=t.match(/Vehicle Model\s*:?\s*([^\n]+)/);out[p]=m?m[1].trim():(t.includes('Not Logged')?'LOGGEDOUT':'?');}
 catch(x){out[p]='?';}finally{await page.close().catch(()=>{});}}));
const o2={};for(const [p] of ids)o2[p]=out[p];
console.log(JSON.stringify(o2,null,1));await b.close();
