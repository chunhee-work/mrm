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
  // Save posts the whole report form, not the narratives alone. The page's own script fills the Manager and Adjuster lists (reportpar.mjs waits for
  // them too): sent before that, the report would lose both names. A list that is not on the page is not waited for
  const FORM=()=>['ddlbMGRNAME','ddlbADJNAME'].every(function(n){var s=document.querySelector('select[name='+n+']');return !s||s.options.length>1||!!s.value;});
  // The slots as they stand on the page. "ours" = ticked, our text (letters and digits only: Merimen may store it a little differently) and, for
  // 530 / 550, our title; the other slots keep their own title.
  const TITLE={530:'WITHOUT PREJUDICE',550:'TOTAL LOSS'}, sp=x=>(x||'').replace(/\s+/g,' ').trim(), key=x=>(x||'').toLowerCase().replace(/[^a-z0-9]+/g,'');
  const READ=(slots)=>slots.map(function(s){var q=function(x){return document.querySelector(x);},cb=q('input[name=cbxNarr][value="'+s+'"]'),p=q('[name=mlePara'+s+']'),t=q('[name=AWTitle'+s+']');return {s:s,on:!!cb&&cb.checked,text:p?p.value:'',title:t?t.value:null};});
  const read=async()=>(await page.evaluate(READ,slots)).map(r=>({...r,text:sp(r.text),title:r.title===null?null:sp(r.title)}));
  const titled=r=>!TITLE[r.s]||r.title===null||r.title===TITLE[r.s], like=r=>key(r.text)===key(N[r.s]), ours=r=>r.on&&like(r)&&titled(r);
  // all ours, and still 300 ms later (a box the page redraws would lose it)
  const holds=async(ms)=>{const t=Date.now();let n=0;while(Date.now()-t<ms){if((await read().catch(()=>[{}])).every(ours)){if(++n>1)return true;await page.waitForTimeout(300);}else{n=0;await page.waitForTimeout(150);}}return false;};
  try{
    await load();
    let chk='';
    // What stands there before our save: every slot ships with a template text ("... xxx ..."), and an earlier run may have left its own. After the
    // save a slot counts as saved ("T") when it holds our text, or a text that is new since then (Merimen may store it a little differently);
    // the old text again = the save did not stick (review 2026-12-22: "more than 5 characters" also passed the template). A text can be drawn after
    // its box: waited for 1 s; a slot that is still empty then has no text to compare with, so there only our own text counts
    const before={},t0=Date.now();
    for(;;){for(const r of await read())before[r.s]=r.text; if(slots.every(s=>before[s])||Date.now()-t0>1000)break; await page.waitForTimeout(150);}
    const saved=r=>like(r)||!!before[r.s]&&r.text.length>5&&r.text!==before[r.s];
    for(let attempt=0;attempt<2;attempt++){
      if(!(await pollUntil(page,FORM,{timeout:20000}))) throw new Error('the report form did not load (not saved)');
      // save once; save again only when the reload check below says it did not stick
      const FILL=(N)=>{var isTL=!N[540];Object.keys(N).forEach(function(slot){var cb=document.querySelector('input[name=cbxNarr][value="'+slot+'"]');if(cb&&!cb.checked)cb.click();var para=document.querySelector('[name=mlePara'+slot+']');if(para){para.value=N[slot];para.dispatchEvent(new Event('change',{bubbles:true}));}if(slot==='530'){var tt=document.querySelector('[name=AWTitle530]');if(tt){tt.value='WITHOUT PREJUDICE';tt.dispatchEvent(new Event('change',{bubbles:true}));}}if(slot==='550'){var t5=document.querySelector('[name=AWTitle550]');if(t5){t5.value='TOTAL LOSS';t5.dispatchEvent(new Event('change',{bubbles:true}));}}});};
      let same=false;
      for(let k=0;k<3&&!same;k++){await page.evaluate(FILL,N); same=await holds(1500);}
      if(!same) console.log(PLATE+': WAIT TIMEOUT narrative boxes do not hold the text (3 tries), saving as before');
      // answered = the page moves on to Select Parts (what Merimen does; it was waited 6 s for an OK that never came), or an OK box shows here. A slow
      // answer is waited for (30 s): the reload below must not cut the save off
      if(!(await saveDetails(page,{press:(p)=>p.evaluate(()=>{try{SaveReport(1);}catch(e){}}),quiet:500,okDone:1300,nonav:6000,max:30000}))) console.log(PLATE+': WAIT TIMEOUT no answer to Save in time, checked on the reload below');
      // reload check (kept): every text must be there again, ticked
      await load();
      await holds(2200); // texts may be drawn a moment after their boxes; after a save that did not stick this ends at 2.2 s
      const now=await read(), odd=now.filter(r=>saved(r)&&r.text!==sp(N[r.s])).map(r=>r.s), other=now.filter(r=>saved(r)&&!titled(r)).map(r=>r.s);
      chk=now.map(r=>r.s+':'+(r.on?'✓':'✗')+(saved(r)?'T':'0')).join(' ')+(odd.length?' (reads back changed: '+odd.join(', ')+')':'')+(other.length?' (not our title: '+other.join(', ')+')':'');
      if(now.every(r=>r.on&&saved(r)&&titled(r))) break;
    }
    await page.close(); return PLATE+' VERIFY: '+chk;
  }catch(e){await page.close().catch(()=>{});return PLATE+': ERR '+e.message.slice(0,45);}
}
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));
const ctx=b.contexts()[0];
const r=await Promise.all(PLATES.map(p=>one(ctx,p)));
r.forEach(x=>console.log(x));
await b.close();
