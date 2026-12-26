// list empty required (pink) fields + police station on the Adjuster Report. usage: node pinkchk.mjs ids.txt
// 2026-12-09 user "do all 1-5" / "no limit": every case in its own tab at once (tabs opened 0.3 s apart), was one tab one case after another.
// 2026-12-09 (website review): tabs 0.5 s apart (the START_GAP rule); wait for the page's own content (max 12 s) instead of a fixed sleep; a
// (the reason never carries the URL: it holds the session) logged-out / login page prints LOGGEDOUT (mrm.py waits for the login) and never passes as a clean read; a failed read says why after '?'.
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const ids=readFileSync(process.argv[2],'utf8').trim().split('\n').map(l=>l.split(/\s+/));const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];
const res=await Promise.all(ids.map(async([p,c,e],i)=>{await new Promise(r=>setTimeout(r,500*i));const page=await ctx.newPage();page.on('dialog',d=>d.accept().catch(()=>{}));
 try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_estmain&caseid=${c}&extid=${e}&${SESS}`,{waitUntil:'domcontentloaded'});
 const st=await page.waitForFunction(()=>document.querySelector('[name=vaCDPOLICESTATION],[name=sleODO]')?'ok':(/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body?.innerText||'')?'out':false),null,{timeout:12000}).then(h=>h.jsonValue()).catch(()=>'timeout');
 if(st==='out')return p+' LOGGEDOUT';if(st!=='ok')return p+' ERROR page not loaded (12 s)';await page.waitForTimeout(800);
 const r=await page.evaluate(list=>{const pink=[...document.querySelectorAll('input,select,textarea')].filter(x=>getComputedStyle(x).backgroundColor==='rgb(242, 204, 204)'&&!(x.value||'').trim()&&x.offsetParent!==null).map(x=>x.name||x.id);
  const g=n=>{const x=document.querySelector('[name='+n+']');return x?(x.value||''):'-'};return {pink,station:g('vaCDPOLICESTATION'),ipd:g('slePOLICEDCODE'),ipdName:(document.querySelector('select[name=slePOLICEDCODE]')||{}).selectedOptions?.[0]?.text?.trim()||'',...(list?{ipdList:[...(document.querySelector('select[name=slePOLICEDCODE]')||{options:[]}).options].map(o=>[o.value,o.text.trim()])}:{}),loss:['ddlbLossDesc','mleLossDesc'].map(n=>{const e=document.querySelector('[name='+n+']');return e?(e.tagName==='SELECT'?(e.selectedOptions[0]?.text||'').trim():e.value):'-';}),...(list?{lossList:['ddlbLossDesc','mleLossDesc'].map(n=>[...((document.querySelector('select[name='+n+']')||{}).options||[])].map(o=>o.text.trim()))}:{}),odo:g('sleODO'),colour:(document.querySelector('[name=ddlbCOLORID]')||{}).selectedOptions?.[0]?.text||''};},process.env.IPD_LIST==='1');
 // LOSS_OPTS=1 (2026-12-26, CDS7190): every Damage Type / Collision Type with the causes it offers. Changes the open page only, never saves.
 if(process.env.LOSS_OPTS==='1'){r.lossOpts={};const opts=n=>page.evaluate(n=>[...((document.querySelector('select[name='+n+']')||{}).options||[])].map(o=>[o.value,o.text.trim()]).filter(o=>o[0]),n);
  const set=async(n,v)=>{await page.evaluate(({n,v})=>{const e=document.querySelector('select[name='+n+']');e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},{n,v});await page.waitForTimeout(900);};
  r.now=await page.evaluate(()=>['ddlbFault','ddlbDAMTYPE','ddlbCollType'].map(n=>(document.querySelector('select[name='+n+']')||{}).selectedOptions?.[0]?.text));
  for(const [v,t] of await opts('ddlbDAMTYPE')){await set('ddlbDAMTYPE',v);const cs=await opts('ddlbCollType');if(!cs.length)r.lossOpts[t]=(await opts('ddlbLossDesc')).map(o=>o[1]);
   for(const [cv,ct] of cs){await set('ddlbCollType',cv);r.lossOpts[t+' / '+ct]=(await opts('ddlbLossDesc')).map(o=>o[1]);}}}
 return p+' '+JSON.stringify(r);}catch(x){return p+' ERROR '+String(x.message||x).split('\n')[0].replace(/https?:\S+/g,'<url>');}finally{await page.close().catch(()=>{});}}));
for(const l of res)console.log(l);
await b.close();
