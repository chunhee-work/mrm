// print misc rows (name = price) from dsp_details. usage: node miscread.mjs <cid> <ext>
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const [,,CID,EXT]=process.argv;const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
if(!(await page.evaluate(()=>!!document.querySelector('[name=PROWCNT],[name=MROWCNT]')).catch(()=>false))){console.log((await page.evaluate(()=>!!document.querySelector('input[type=password]')).catch(()=>false))?'LOGGEDOUT':'NOTLOADED');await page.close();await b.close();process.exit(0);}// review r4: not loaded is not "no misc rows"
console.log(JSON.stringify(await page.evaluate(()=>{function rowName(el){var tr=el.closest('tr');if(!tr)return'';var tds=tr.querySelectorAll('td');for(var j=0;j<tds.length;j++){var t=(tds[j].innerText||'').trim();if(t&&!/^[<>=*]$/.test(t))return t;}return'';}
 const n=+(document.querySelector('[name=MROWCNT]')||{}).value||0;const o=[];for(let k=1;k<=n;k++){const m=document.querySelector('[name=MMI'+k+']');if(m)o.push([rowName(m).slice(0,60),m.value]);}return o;})));await page.close();await b.close();
