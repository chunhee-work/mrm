// PASSIVE login check (user 2026-11-06: "you kicked my login out, all the time"). Never opens a page, never navigates,
// never uses a saved session file: it uses the session of the window's OWN Merimen tab (from that tab's URL) and asks the
// worklist with fetch() inside that tab. Prints OK / LOGGEDOUT / NOTLOADED / NOTAB.   CDP=<window>
import { chromium } from 'playwright-core';
const b=await chromium.connectOverCDP(process.env.CDP||'http://127.0.0.1:9222');
// review r5: the tab with the NEWEST login (lastlogon in its address), as mrm.newest_session: after a re-login the old
// logged-out tab can still be first in the list, and its answer would be LOGGEDOUT right after a good login
const lk=u=>{try{const m=decodeURIComponent((new URL(u).searchParams.get('lastlogon')||'').replace(/\+/g,' ')).match(/^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s+(\d{1,2}):(\d{2})/);return m?+m[3]*1e8+ +m[2]*1e6+ +m[1]*1e4+ +m[4]*100+ +m[5]:0;}catch{return 0;}};
const t=b.contexts()[0].pages().filter(p=>/merimen\.com\.my/.test(p.url())&&/CFID=/.test(p.url())).reduce((a,p)=>(!a||lk(p.url())>lk(a.url())?p:a),null);
if(!t){console.log('NOTAB');await b.close();process.exit(0);}
const q=new URL(t.url()).searchParams;const s=['CFID','CFTOKEN','USID','RID'].filter(k=>q.get(k)).map(k=>k+'='+q.get(k)).join('&');
const h=await t.evaluate(async u=>{try{const r=await fetch(u,{credentials:'include',signal:AbortSignal.timeout(20000)});return await r.text()}catch(e){return ''}},'/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_maindtl&personal=1&stat=2&totalcase=5&setpage=0&'+s);
// review r7: only a page that is the worklist is OK and only a login / time-out page is LOGGEDOUT; a failed fetch, an error page or
// any other answer is NOTLOADED, so mrm.logged_in reads it again with chklogin.mjs instead of starting a re-login
const ok=/caseid=\d+|Pending for Survey Report|Personal In-Tray/i.test(h)&&!/type=["']?password/i.test(h);
console.log(ok?'OK':/type=["']?password|Not Logged|Please login|Session Timeout/i.test(h)?'LOGGEDOUT':'NOTLOADED');await b.close();
