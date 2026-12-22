import { chromium } from 'playwright-core'; import { readFileSync, writeFileSync } from 'fs'; import { listReady } from './waitready.mjs';
const [,,CID,EXT,SESSF,OUT]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_selection&caseid=${CID}&extid=${EXT}&${SESS}`,{waitUntil:'domcontentloaded'});await listReady(page,'input[type=checkbox][name=CP]');
const r=await page.evaluate(()=>{const lab=c=>{let t='';let n=c.nextSibling;while(n&&!(n.tagName==='INPUT'||n.tagName==='BR')){t+=n.textContent||'';n=n.nextSibling;}if(!t.trim()){const s=c.closest('span,td');t=s?s.textContent:'';}return t.replace(/\s+/g,' ').trim();};
 return {cat:[...document.querySelectorAll('input[type=checkbox][name=CP]')].map(c=>[c.value,lab(c),c.checked]),labs:[...document.querySelectorAll('input[type=checkbox][name=CL]')].map(c=>[lab(c),c.checked]),misc:[...new Set([...document.querySelectorAll('input[type=checkbox][name=CM]')].map(c=>lab(c)).filter(Boolean))],veh:(document.body.innerText.match(/Vehicle Model:\s*(.{0,90})/)||[])[1]}});
// review r5: a page that did not load has no part tick box: never write an empty catalogue over a good one (the planner then
// planned with nothing and every part became "CP not in catalogue" or a manual row)
// review r7: a model with no catalogue has no CP box either but still has CL/CLR/CM boxes or Next/Save: that page IS loaded (every part a manual row)
if(!r.cat.length&&!(await page.evaluate(()=>!!document.querySelector('input[type=checkbox][name=CL],input[type=checkbox][name=CLR],input[type=checkbox][name=CM]')||[...document.querySelectorAll('td[onclick]')].some(e=>/Next|Save/.test(e.textContent))).catch(()=>false))){console.log((await page.evaluate(()=>!!document.querySelector('input[type=password]')).catch(()=>false))?'LOGGEDOUT':'NOTLOADED: Select Parts shows no catalogue');await page.close();await b.close();process.exit(0);}
writeFileSync(OUT,JSON.stringify(r));console.log(r.cat.length,r.labs.length,r.veh,r.cat.filter(x=>x[2]).length,'already');
await page.close();await b.close();
