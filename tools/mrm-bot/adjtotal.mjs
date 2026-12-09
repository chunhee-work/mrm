// Adj Rpt grand total from the Claim Subfolder page (the RM figure the 6k rule uses). usage: node adjtotal.mjs ids.txt
// 2026-12-09 user "do all 1-5" / "no limit": every case in its own tab at once (tabs opened 0.3 s apart), was one tab one case after another.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const ids=readFileSync(process.argv[2],'utf8').trim().split('\n').map(l=>l.split(/\s+/));const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const res=await Promise.all(ids.map(async([p,c,e],i)=>{await new Promise(r=>setTimeout(r,300*i));const page=await ctx.newPage();page.on('dialog',d=>d.accept().catch(()=>{}));
 try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRroot&fuseaction=dsp_clmheader&caseid=${c}&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(3500);
 const t=await page.evaluate(()=>document.body.innerText);const m=[...t.matchAll(/RM\s?([\d,]+\.\d\d)/g)].map(x=>x[1]);return [p,m.length?m[0]:(t.includes('Not Logged')?'LOGGEDOUT':'?'),JSON.stringify(m.slice(0,3))].join(' ');}
 catch(x){return p+' ?';}finally{await page.close().catch(()=>{});}}));
for(const l of res)console.log(l);
await b.close();
