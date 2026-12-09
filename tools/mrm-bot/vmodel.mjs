// 2026-12-09 (website review): tabs 0.5 s apart (the START_GAP rule); wait for the page's own content (max 12 s) instead of a fixed sleep; a
// (the reason never carries the URL: it holds the session) logged-out / login page prints LOGGEDOUT (mrm.py waits for the login) and never passes as a clean read; a failed read says why after '?'.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const ids=readFileSync(process.argv[2],'utf8').trim().split('\n').map(l=>l.split(' '));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const out={};
await Promise.all(ids.map(async([p,c,e],i)=>{await new Promise(r=>setTimeout(r,500*i));const page=await ctx.newPage();page.on('dialog',async d=>{await d.dismiss().catch(()=>{});});
 try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${c}&extid=${e}&${SESS}`,{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>/Vehicle Model/.test(document.body?.innerText||'')||/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body?.innerText||''),null,{timeout:12000}).catch(()=>{});
 const t=await page.evaluate(()=>document.body.innerText);const m=t.match(/Vehicle Model\s*:?\s*([^\n]+)/);out[p]=m?m[1].trim():(/Not Logged|Session Timeout|Please login|User Not Logged/i.test(t)?'LOGGEDOUT':'?');if(!m)console.error(p,'vmodel: no Vehicle Model on the page');}
 catch(x){out[p]='?';console.error(p,'vmodel:',String(x.message||x).split('\n')[0].replace(/https?:\S+/g,'<url>'));}finally{await page.close().catch(()=>{});}}));
const o2={};for(const [p] of ids)o2[p]=out[p];
console.log(JSON.stringify(o2,null,1));await b.close();
