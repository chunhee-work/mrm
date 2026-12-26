// close error/extra tabs in the 9222 Chrome; keep the window + one Merimen tab. usage: node closetabs.mjs
import { chromium } from 'playwright-core';
const u70=u=>{try{const x=new URL(u);return x.host+x.pathname+(x.searchParams.get('fuseaction')?'?fuseaction='+x.searchParams.get('fuseaction'):'');}catch(e){return 'url';}};  // r30: never print a query string (CFID/CFTOKEN)
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];let ps=ctx.pages();let kept=null,login=null,closed=[];
// 2026-12-26: a blank tab of its own holds the window open. The Merimen tab that is kept can belong to a running script, which closes it -> no window -> logged out (Mac, WYP5152, twice).
const HOLD='about:blank#keep';const holds=ps.filter(p=>p.url()===HOLD);if(!holds.length){const h=await ctx.newPage();await h.goto(HOLD).catch(()=>{});}ps=ps.filter(p=>p!==holds[0]);
for(const p of ps){let t='',pw=false;try{t=await p.evaluate(()=>document.body?document.body.innerText.slice(0,300):'');pw=await p.evaluate(()=>!!document.querySelector('input[type=password]'));}catch(e){}
 if(pw&&/merimen\.com/.test(p.url())){login=login||p;continue;}   // review 2026-12-18: a login page is never closed (the worker may be typing the re-login into it) and is not the tab kept as logged in
 const err=/Unidentified Error|Session Timeout|User Not Logged/.test(t);const mer=/merimen\.com/.test(p.url());
 if(!err&&mer&&!kept){kept=p;continue;} {closed.push((err?'ERR ':'')+u70(p.url()));await p.close().catch(()=>{});}}
if(!kept&&login)kept=login;
if(!kept){const np=await b.contexts()[0].newPage();await np.goto('https://www.merimen.com.my/',{waitUntil:'domcontentloaded',timeout:60000}).catch(()=>{});kept=np;}  // user 2026-10-30: always leave a merimen.com.my page open (login needs it)
console.log('kept',kept?u70(kept.url()):'none','closed',closed.length,JSON.stringify(closed));await b.close();
