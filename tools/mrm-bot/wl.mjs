import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { listReady } from './waitready.mjs';
const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_maindtl&personal=1&stat=2&totalcase=500&setpage=0&${SESS}`,{waitUntil:'domcontentloaded',timeout:90000});await listReady(page,'tr a[href*="caseid="]',{still:1000});
// review r10: a logged-out page says so (mrm.safe logs in again), never an empty worklist that reads as "case not there"
if(await page.evaluate(()=>!!document.querySelector('input[type=password]')||/Not Logged|Session Timeout|Please login|User Not Logged/i.test(document.body.innerText)).catch(()=>false)){console.log('LOGGEDOUT: the worklist shows the Merimen login');await page.close();await b.close();process.exit(0);}
const r=await page.evaluate(()=>[...document.querySelectorAll('tr')].map(t=>{const a=t.querySelector('a[href*="caseid="]');if(!a)return null;const m=a.href.match(/caseid=(\d+)&(?:amp;)?extid=(\d+)/);const pl=(t.innerText.match(/\*([A-Z0-9]+)/)||[])[1];return m&&pl?pl+' '+m[1]+' '+m[2]:null}).filter(Boolean));
// 2026-12-22: no row at all = "EMPTY" only when this is the worklist (its title, the same test as chklogin_passive.mjs) and its own list, written in the
// page as c.G(<case id>, ...) calls, is empty: a firm with no open case. Anything else prints nothing, as before: nobody knows then (phase_a.py worklist())
if(!r.length&&await page.evaluate(()=>document.readyState==='complete'&&/Pending for Survey Report|Personal In-Tray/i.test(document.body.innerText)&&!/caseid=\d|\bc\.G\(\s*\d/.test(document.documentElement.innerHTML)).catch(()=>false))console.log('EMPTY: the worklist page shows no case');
else console.log([...new Set(r)].join('\n'));if(new Set(r).size>=500)console.error('wl TRUNCATED: 500 rows read, the worklist may hold more');// review r4: was 60 rows, a busy account has more open cases
await page.close();await b.close();
