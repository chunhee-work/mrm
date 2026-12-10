// read-only (2026-12-09, website PR #282 question): the Adjuster Report's ddlbLABTYPE option texts + the selected one, per case.
// usage: node labtypeopts.mjs ids.txt   (PLATE cid ext per line)
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const ids=readFileSync(process.argv[2],'utf8').trim().split('\n').map(l=>l.split(/\s+/));const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
for(const [p,c,e] of ids){const page=await ctx.newPage();page.on('dialog',d=>d.accept().catch(()=>{}));
 try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_estmain&caseid=${c}&extid=${e}&${SESS}`,{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>document.querySelector('select[name=ddlbLABTYPE]')||/Not Logged|Session Timeout|Please login/i.test(document.body?.innerText||''),null,{timeout:12000}).catch(()=>{});
 const r=await page.evaluate(()=>{const s=document.querySelector('select[name=ddlbLABTYPE]');if(!s)return null;return {sel:s.selectedOptions[0]?.text||'',n:s.options.length,opts:[...s.options].map(o=>o.text.trim()).slice(0,60)};});
 console.log(p,JSON.stringify(r));}catch(x){console.log(p,'ERROR',String(x.message||x).split('\n')[0].replace(/https?:\/\/\S+/g,'<url>'));}finally{await page.close().catch(()=>{});}}
await b.close();
