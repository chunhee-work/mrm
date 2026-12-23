// usage: node fillempty.mjs <cid> <extid> <sess>  — set Damage Condition only on EMPTY part rows (by row name), save
import { chromium } from 'playwright-core';
import { readFileSync } from 'fs'; import { detailsReady, readyToSave, saveDetails } from './waitready.mjs';
const [,,CID,EXT,SESSF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();
const src=readFileSync(new URL('./estfill.mjs',import.meta.url),'utf8');const cs=src.indexOf('function cond(');let i=cs,dep=0;for(;i<src.length;i++){if(src[i]==='{')dep++;if(src[i]==='}'){dep--;if(dep===0)break;}}
const COND=src.slice(cs,i+1);
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
await page.goto(url,{waitUntil:'domcontentloaded'});await readyToSave(page);
const r=await page.evaluate((COND)=>{eval(COND);const n=+document.querySelector('[name=PROWCNT]').value;const o=[];for(let i=1;i<=n;i++){const p=document.querySelector('[name=PDC'+i+']');if(!p||p.readOnly||p.value)continue;const e=document.getElementById('PDS'+i)||document.getElementById('PTDS'+i);const c1=p.closest('tr')&&p.closest('tr').cells[1];const d=(e?(e.tagName==='INPUT'?e.value:e.textContent):(c1?c1.textContent:'')).replace(/\s+/g,' ').trim();if(!d)continue;p.value=cond(d);p.dispatchEvent(new Event('change',{bubbles:true}));o.push(d+'='+p.value);}return o;},COND);
console.log('filled',r.join(' | '));
if(r.length){await saveDetails(page);}
await page.goto(url,{waitUntil:'domcontentloaded'}).catch(()=>{});await detailsReady(page);
console.log('empty left',await page.evaluate(()=>{const pc=document.querySelector('[name=PROWCNT]');if(!pc)return 'NOTLOADED';const n=+pc.value;let e=0;for(let i=1;i<=n;i++){const p=document.querySelector('[name=PDC'+i+']');if(p&&!p.readOnly&&!p.value)e++;}return e;}));
await page.close();await b.close();
