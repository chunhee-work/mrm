import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
import { pollUntil, saveDetails } from './waitready.mjs';
const PLATES=process.argv[2].split(',');
const SESS=readFileSync(process.argv[3],'utf8').trim();
const R=JSON.parse(readFileSync(process.argv[4],'utf8'));
const portionMap={'rear':'rear','front':'front','right-side':'right side','left-side':'left side','rear-left':'rear left','front-right':'front right','rear-right':'rear right','front-left':'front left'};
function narrs(D){const portion=portionMap[D.impact]||'side';const m=(D.betterment||'').match(/([\d.]+)\s*yr\(s\)\s*-\s*(\d+)%/);const age=m?m[1]:'?',pct=m?m[2]:'0';var P='The accident occurred due to the subject vehicle was said to have knocked by a third party '+(D.tpKind||'m/car')+' reg. no. '+D.afplate+' on the '+portion+' portion.';var C='Our visual inspection of the subject vehicle upon sighting the police report No: '+D.police+' revealed that the damage noted is consistent with the reported accident.';var N={500:P,510:C,520:'We have recommended the parts pricing based on franchise parts prices where in a discount of 10% have been applied.',530:'This report is strictly on a Without Prejudice basis.',540:'In view that the age of the subject vehicle is '+age+' years, we have applied '+pct+'% betterment on all franchise parts recommended.'};if(D.TL==='Yes'||D.TL===true)N[550]='In view of the extent of damage sustained, the subject vehicle is deemed BEYOND ECONOMICAL REPAIR and we recommend this claim be settled on a TOTAL LOSS basis.';return N;}
async function one(ctx,PLATE){
  const D=R[PLATE];
  // owner 2026-11-29 (DCD4004): no betterment read from Merimen -> never save the "? yr(s), 0%" text; this case stops for a look
  if(!/([\d.]+)\s*yr\(s\)\s*-\s*(\d+)%/.test(D.betterment||'')) return PLATE+': STOP no betterment read from Merimen (narratives not saved)';
  const N=narrs(D); const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRadjuster&fuseaction=dsp_estmain&caseid=${D.cid}&extid=${D.extid}&${SESS}`;
  const page=await ctx.newPage(); page.on('dialog',async d=>{await d.accept().catch(()=>{});});
  const slots=Object.keys(N);
  // runs IN the page: open the Narratives tab and wait until every slot's tick box and text box is drawn (the page draws them after its own
  // script is ready; a slot not drawn yet used to be skipped silently = a half-filled save). A tab clicked before the page is ready does
  // nothing, so it is clicked again every 1.5 s while no slot is there. Ceiling 10 s (was 4 s + 2.2 s fixed).
  const OPEN=(slots)=>{var have=slots.filter(function(s){return document.querySelector('[name=mlePara'+s+']')&&document.querySelector('input[name=cbxNarr][value="'+s+'"]');});
    if(have.length===slots.length)return true;
    if(!have.length&&(!window.__nc||Date.now()-window.__nc>1500)){window.__nc=Date.now();var t=[...document.querySelectorAll('[onclick*="mseClick"]')].find(e=>/Narratives/.test(e.innerText||''));if(t)t.click();}
    return false;};
  async function load(){
    await page.goto(url,{waitUntil:'domcontentloaded'});
    if(!(await pollUntil(page,OPEN,{timeout:10000,arg:slots,settle:300}))) console.log(PLATE+': WAIT TIMEOUT narrative boxes not all drawn (10 s), going on as before');
  }
  // what FILL set is still there (a box the page redraws would lose it); pollUntil reads twice, 300 ms apart. Every slot has a title box with
  // Merimen's own title; FILL sets only those of 530 and 550, so only those are compared (b20: the others never matched = 3 tries, 5 s, every case)
  const SAME=(N)=>Object.keys(N).every(function(slot){var cb=document.querySelector('input[name=cbxNarr][value="'+slot+'"]');var para=document.querySelector('[name=mlePara'+slot+']');var tt=document.querySelector('[name=AWTitle'+slot+']');
    var want={530:'WITHOUT PREJUDICE',550:'TOTAL LOSS'}[slot];
    return !!cb&&cb.checked&&!!para&&para.value===N[slot]&&(!tt||!want||tt.value===want);});
  // the same test as the VERIFY line: ticked + more than 5 characters
  const FILLED=(slots)=>slots.every(function(slot){var cb=document.querySelector('input[name=cbxNarr][value="'+slot+'"]');var para=document.querySelector('[name=mlePara'+slot+']');return !!cb&&cb.checked&&!!para&&para.value.trim().length>5;});
  try{
    await load();
    let chk='';
    for(let attempt=0;attempt<2;attempt++){
      // save once; save again only when the reload check below says it did not stick
      const FILL=(N)=>{var isTL=!N[540];Object.keys(N).forEach(function(slot){var cb=document.querySelector('input[name=cbxNarr][value="'+slot+'"]');if(cb&&!cb.checked)cb.click();var para=document.querySelector('[name=mlePara'+slot+']');if(para){para.value=N[slot];para.dispatchEvent(new Event('change',{bubbles:true}));}if(slot==='530'){var tt=document.querySelector('[name=AWTitle530]');if(tt){tt.value='WITHOUT PREJUDICE';tt.dispatchEvent(new Event('change',{bubbles:true}));}}if(slot==='550'){var t5=document.querySelector('[name=AWTitle550]');if(t5){t5.value='TOTAL LOSS';t5.dispatchEvent(new Event('change',{bubbles:true}));}}});};
      let same=false;
      for(let k=0;k<3&&!same;k++){await page.evaluate(FILL,N); same=await pollUntil(page,SAME,{timeout:1500,arg:N,settle:300});}
      if(!same) console.log(PLATE+': WAIT TIMEOUT narrative boxes do not hold the text (3 tries), saving as before');
      // answered = the page moves on to Select Parts (what Merimen does; it was waited 6 s for an OK that never came), or an OK box shows here. A slow
      // answer is waited for (30 s): the reload below must not cut the save off
      if(!(await saveDetails(page,{press:(p)=>p.evaluate(()=>{try{SaveReport(1);}catch(e){}}),quiet:500,okDone:1300,nonav:6000,max:30000}))) console.log(PLATE+': WAIT TIMEOUT no answer to Save in time, checked on the reload below');
      // reload check (kept): every text must be there again, ticked
      await load();
      await pollUntil(page,FILLED,{timeout:2200,arg:slots,settle:300}); // texts may be drawn a moment after their boxes; after a save that did not stick this ends at 2.2 s
      chk=await page.evaluate((slots)=>{return slots.map(function(slot){var cb=document.querySelector('input[name=cbxNarr][value="'+slot+'"]');var para=document.querySelector('[name=mlePara'+slot+']');return slot+':'+(cb&&cb.checked?'✓':'✗')+(para&&para.value.trim().length>5?'T':'0');}).join(' ');},slots);
      if(slots.every(s=>chk.indexOf(s+':✓T')>=0)) break;
    }
    await page.close(); return PLATE+' VERIFY: '+chk;
  }catch(e){await page.close().catch(()=>{});return PLATE+': ERR '+e.message.slice(0,45);}
}
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
const ctx=b.contexts()[0];
const r=await Promise.all(PLATES.map(p=>one(ctx,p)));
r.forEach(x=>console.log(x));
await b.close();
