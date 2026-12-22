import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
import { pollUntil, clickOks } from './waitready.mjs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const R=JSON.parse(readFileSync(process.argv[4],'utf8'));
const WANT={PARTDISCPC:'10',SPCDISCPC:'0',LRPRATE:'30',LMTRATE:'30',LPNRATE:'30',LPARATE:'30'};
// runs IN the page: true when all six boxes are there AND filled AND hold what they held at the previous call (the page's own script has
// finished writing the stored values). pollUntil calls it again 300 ms after the first true, so "the same over two reads" is checked there too.
const FILLED_STABLE=(names)=>{var s=names.map(function(n){var e=document.querySelector('[name='+n+']');return e?e.value:null;});var key=JSON.stringify(s);var same=window.__rateKey===key;window.__rateKey=key;return same&&s.every(function(v){return v!==null&&v!=='';});};
async function one(ctx,PLATE){
  const D=R[PLATE];
  const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${D.cid}&extid=${D.extid}&tpins=0&${SESS}`;
  const page=await ctx.newPage();
  page.on('dialog',async d=>{await d.accept().catch(()=>{});});
  try{
    // same dsp_details page as estfill/addparts: the RC showed fields present before the page's own script filled them, so a rate typed
    // before that can be overwritten before Save (review 2026-12-05). Wait until the boxes are filled and stay the same; ceiling = the old fixed
    // wait before typing (3.8 s; a new case's boxes can be empty), 6 s before the readback (was 2.8 s fixed). Two final checks below catch a late overwrite the wait did not see.
    const NAMES=Object.keys(WANT);
    async function loadFilled(ms){
      await page.goto(url,{waitUntil:'domcontentloaded'});
      if(!(await pollUntil(page,FILLED_STABLE,{timeout:ms,arg:NAMES,settle:300}))) console.log(PLATE+': WAIT TIMEOUT boxes not filled and steady ('+ms/1000+' s), going on as before');
    }
    async function fillReal(name,val){try{const loc=page.locator(`[name=${name}]`).first();await loc.click({timeout:2500});await loc.fill(val,{timeout:2500});return true;}catch(e){return false;}}
    const wrong=()=>page.evaluate((W)=>Object.keys(W).filter(function(n){var e=document.querySelector('[name='+n+']');return !e||!(parseFloat(e.value)===parseFloat(W[n]));}),WANT); // numbers, so a page that shows 10 as 10.00 is not 'wrong'
    let v='?',kept=false;
    await loadFilled(3800);
    for(let attempt=0;attempt<2&&!kept;attempt++){
      if(attempt>0) console.log(PLATE+': rates not kept, saved once more');
      await fillReal('PARTDISCPC','10'); await fillReal('SPCDISCPC','0');
      await page.getByText('Labour',{exact:true}).first().click({force:true}).catch(()=>{});
      await pollUntil(page,()=>!!document.querySelector('[name=LRPRATE]')&&document.querySelector('[name=LRPRATE]').offsetParent!==null,{timeout:1500});
      for(const n of ['LRPRATE','LMTRATE','LPNRATE','LPARATE']) await fillReal(n,'30');
      // right before Save: every box must hold what was asked (a late overwrite is typed again, at most 2 times, then Save goes anyway
      // and the readback below reports it)
      for(let k=0;k<2;k++){await page.waitForTimeout(300); const bad=await wrong(); if(!bad.length)break; for(const n of bad) await fillReal(n,WANT[n]);}
      await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});
      await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});
      if(!(await pollUntil(page,()=>!![...document.querySelectorAll('input,button')].find(e=>((e.value||e.innerText||'').trim()==='OK')&&e.offsetParent!==null),{timeout:4500}))) console.log(PLATE+': WAIT TIMEOUT no OK after Save (4.5 s), checked on the reload below');
      await clickOks(page,{max:3,gap:1000}); // a second confirm dialog may follow the first (waitready.mjs)
      await page.waitForLoadState('networkidle',{timeout:1500}).catch(()=>{}); // the save round-trip may still be in flight after the OK dialog is gone
      await loadFilled(6000); // read back only after the page script settled; the boxes were just saved so they must fill: a longer ceiling costs nothing in a good save, and a slow page is not taken for a lost one
      v=await page.evaluate(()=>{function g(n){var e=document.querySelector('[name='+n+']');return e?e.value:'?';}return 'PD='+g('PARTDISCPC')+' SP='+g('SPCDISCPC')+' L='+g('LRPRATE')+'/'+g('LMTRATE')+'/'+g('LPNRATE')+'/'+g('LPARATE');});
      kept=!(await wrong()).length; // the readback, numerically: only a value that really differs costs the one repair save
    }
    const bt=await page.evaluate(()=>{var m=(document.body.innerText.match(/Std Betterment\s*\[([^\]]+)\]/i)||[])[1];return m||'?';});
    await page.close();
    return PLATE+': '+v+' | Betterment='+bt;
  }catch(e){await page.close().catch(()=>{});return PLATE+': ERR '+e.message.slice(0,45);}
}
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
const ctx=b.contexts()[0];
const r=await Promise.all(PLATES.map(p=>one(ctx,p)));
r.forEach(x=>console.log(x));
await b.close();
