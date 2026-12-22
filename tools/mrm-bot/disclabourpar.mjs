import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
import { pollUntil, saveDetails } from './waitready.mjs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const R=JSON.parse(readFileSync(process.argv[4],'utf8'));
const WANT={PARTDISCPC:'10',SPCDISCPC:'0',LRPRATE:'30',LMTRATE:'30',LPNRATE:'30',LPARATE:'30'};
// runs IN the page: true when all six boxes are there AND filled AND hold what they held at the previous call (the page's own script has
// finished writing the stored values). pollUntil calls it again 300 ms after the first true, so "the same over two reads" is checked there too.
// empty = true (before typing): boxes that stay empty are fine too, once the page is complete and nothing changed for 0.7 s + those 300 ms. A new
// case has nothing stored, so its boxes are never filled (b20: the 3.8 s ceiling in every case). Not on a page with part rows: Save posts the
// whole form, and the same script fills their prices, so there the ceiling stays.
const STEADY=({names,empty})=>{var s=names.map(function(n){var e=document.querySelector('[name='+n+']');return e?e.value:null;});var key=JSON.stringify(s),same=window.__rateKey===key;window.__rateKey=key;
  if(!same||document.readyState!=='complete')window.__rateAt=Date.now();
  return same&&s.indexOf(null)<0&&(s.indexOf('')<0||(empty&&!document.querySelector('[name^=PPT]')&&Date.now()-window.__rateAt>=700));};
async function one(ctx,PLATE){
  const D=R[PLATE];
  const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${D.cid}&extid=${D.extid}&tpins=0&${SESS}`;
  const page=await ctx.newPage();
  page.on('dialog',async d=>{await d.accept().catch(()=>{});});
  try{
    // same dsp_details page as estfill/addparts: the RC showed fields present before the page's own script filled them, so a rate typed
    // before that can be overwritten before Save (review 2026-12-05). Wait until the boxes stay the same; ceiling = the old fixed
    // wait before typing (3.8 s), 6 s before the readback (was 2.8 s fixed), which must find them filled. Two final checks below catch a late overwrite the wait did not see.
    const NAMES=Object.keys(WANT);
    async function loadSteady(ms,empty){
      await page.goto(url,{waitUntil:'domcontentloaded'});
      if(!(await pollUntil(page,STEADY,{timeout:ms,arg:{names:NAMES,empty},settle:300}))) console.log(PLATE+': WAIT TIMEOUT boxes not filled and steady ('+ms/1000+' s), going on as before');
    }
    async function fillReal(name,val){try{const loc=page.locator(`[name=${name}]`).first();await loc.click({timeout:2500});await loc.fill(val,{timeout:2500});return true;}catch(e){return false;}}
    const wrong=()=>page.evaluate((W)=>Object.keys(W).filter(function(n){var e=document.querySelector('[name='+n+']');return !e||!(parseFloat(e.value)===parseFloat(W[n]));}),WANT); // numbers, so a page that shows 10 as 10.00 is not 'wrong'
    let v='?',kept=false;
    await loadSteady(3800,true);
    for(let attempt=0;attempt<2&&!kept;attempt++){
      if(attempt>0) console.log(PLATE+': rates not kept, saved once more');
      await fillReal('PARTDISCPC','10'); await fillReal('SPCDISCPC','0');
      await page.getByText('Labour',{exact:true}).first().click({force:true}).catch(()=>{});
      await pollUntil(page,()=>!!document.querySelector('[name=LRPRATE]')&&document.querySelector('[name=LRPRATE]').offsetParent!==null,{timeout:1500});
      for(const n of ['LRPRATE','LMTRATE','LPNRATE','LPARATE']) await fillReal(n,'30');
      // right before Save: every box must hold what was asked (a late overwrite is typed again, at most 2 times, then Save goes anyway
      // and the readback below reports it)
      for(let k=0;k<2;k++){await page.waitForTimeout(300); const bad=await wrong(); if(!bad.length)break; for(const n of bad) await fillReal(n,WANT[n]);}
      // answered = the page that comes back (it was waited 4.5 s for an OK that never came), or an OK box on this one
      if(!(await saveDetails(page,{quiet:500,okDone:1300,nonav:4500,max:30000}))) console.log(PLATE+': WAIT TIMEOUT no answer to Save in time, checked on the reload below');
      await loadSteady(6000,false); // read back only after the page script settled; the boxes were just saved so they must fill: a longer ceiling costs nothing in a good save, and a slow page is not taken for a lost one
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
