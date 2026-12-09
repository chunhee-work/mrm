// Adj Rpt grand total from the Claim Subfolder page (the RM figure the 6k rule uses). usage: node adjtotal.mjs ids.txt
// 2026-12-09 user "do all 1-5" / "no limit": every case in its own tab at once (tabs opened 0.3 s apart), was one tab one case after another.
// 2026-12-09 (website review): tabs 0.5 s apart (the START_GAP rule); wait for the page's own content (max 12 s) instead of a fixed sleep; a
// (the reason never carries the URL: it holds the session) logged-out / login page prints LOGGEDOUT (mrm.py waits for the login) and never passes as a clean read; a failed read says why after '?'.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const ids=readFileSync(process.argv[2],'utf8').trim().split('\n').map(l=>l.split(/\s+/));const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const res=await Promise.all(ids.map(async([p,c,e],i)=>{await new Promise(r=>setTimeout(r,500*i));const page=await ctx.newPage();page.on('dialog',d=>d.accept().catch(()=>{}));
 try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRroot&fuseaction=dsp_clmheader&caseid=${c}&${SESS}`,{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>/RM\s?[\d,]+\.\d\d/.test(document.body?.innerText||'')||/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body?.innerText||''),null,{timeout:12000}).catch(()=>{});
 const t=await page.evaluate(()=>document.body.innerText);const m=[...t.matchAll(/RM\s?([\d,]+\.\d\d)/g)].map(x=>x[1]);return [p,m.length?m[0]:(/Not Logged|Session Timeout|Please login|User Not Logged/i.test(t)?'LOGGEDOUT':'? (no RM total on the page)'),JSON.stringify(m.slice(0,3))].join(' ');}
 catch(x){return p+' ? ('+String(x.message||x).split('\n')[0].replace(/https?:\S+/g,'<url>')+')';}finally{await page.close().catch(()=>{});}}));
for(const l of res)console.log(l);
await b.close();
