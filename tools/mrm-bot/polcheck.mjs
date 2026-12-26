// READ-ONLY: how the create form checks a policy number. Prints the format it wants for this insurer. Nothing is sent.
// node polcheck.mjs <session file> <insCOID> [branch value]
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs';
const SESS=readFileSync(process.argv[2],'utf8').trim(), ID=process.argv[3];
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222')); const page=await b.contexts()[0].newPage();
page.on('dialog',async d=>{console.log('DIALOG',d.message().slice(0,300));await d.accept().catch(()=>{});}); setTimeout(()=>{console.log('TIMEOUT');process.exit(1);},40000);
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRclaim&fuseaction=dsp_clmreg&${SESS}`,{waitUntil:'domcontentloaded'}); await page.waitForTimeout(2500);
await page.evaluate(v=>{var s=document.querySelector('select[name=ddlbInsurer]');s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();},ID); await page.waitForTimeout(2500);
await page.evaluate(v=>{var s=document.querySelector('select[name=ddlbINSCOID]');s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();},process.argv[4]||ID); await page.waitForTimeout(2000);
await page.evaluate(()=>{var s=document.querySelector('select[name=ddlbCLAIMTYPE]');s.value='TP';s.dispatchEvent(new Event('change',{bubbles:true}));if(s.onchange)s.onchange();}); await page.waitForTimeout(2500);
console.log(await page.evaluate(()=>[...document.querySelectorAll('[CHKREFORMAT],[chkreformat]')].filter(e=>e.offsetParent).map(e=>e.name+' | '+e.getAttribute('CHKREFORMAT')+' | '+e.getAttribute('CHKRESAMPLE')+' | '+(e.getAttribute('CHKNAME')||'')).join('\n')));
console.log(await page.evaluate(()=>{const e=document.querySelector('[name=slePOLNO]');return e.outerHTML.slice(0,900);}));
await page.close(); process.exit(0);
